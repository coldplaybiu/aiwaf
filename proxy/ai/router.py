# 文件路径: proxy/ai/router.py
import asyncio
import json
import logging
from collections import defaultdict, deque
from time import perf_counter

import asyncpg
import redis.asyncio as redis

from ai.cache import AIResultCache
from ai.decision_maker import AIDecisionMaker
from ai.models.base import AIAnalysisResult, AIModelConfig, AIModelRequestError, AIModelTimeoutError
from ai.models.ollama_adapter import OllamaAdapter
from ai.models.openai_adapter import OpenAIAdapter
from models import RequestContext

logger = logging.getLogger("ai_waf_proxy.ai.router")


class AllModelsUnavailable(RuntimeError):
    """所有模型不可用"""


class AIRouter:
    """智能路由调度器"""

    _CONFIG_CACHE_TTL = 10  # 配置缓存秒数

    def __init__(self, db_pool: asyncpg.Pool, redis_client: redis.Redis):
        self.db_pool = db_pool
        self.redis_client = redis_client
        self.cache = AIResultCache(redis_client)
        self.decision_maker = AIDecisionMaker()

        self.adapters: dict[int, object] = {}
        self.adapter_signatures: dict[int, tuple] = {}
        self.semaphores: dict[int, asyncio.Semaphore] = {}
        self.queue_lengths: dict[int, int] = defaultdict(int)
        self.response_windows: dict[int, deque] = defaultdict(lambda: deque(maxlen=100))
        self.qps_windows: dict[int, deque] = defaultdict(lambda: deque(maxlen=200))
        self._lock = asyncio.Lock()
        self._lb_counter: int = 0  # round-robin tiebreaker for load-balance mode
        self._config_cache: dict | None = None
        self._config_cache_ts: float = 0.0

    async def close(self) -> None:
        for adapter in self.adapters.values():
            await adapter.aclose()

    _DEFAULT_CONFIG: dict = {
        "analysis_mode": "assist",
        "model_work_mode": "single",
        "decision_strategy": "highest_confidence",
        "confidence_threshold": 0.7,
        "cache_enabled": True,
        "cache_ttl": 300,
        "health_check_interval": 1800,
    }

    async def _load_ai_config(self) -> dict:
        now = perf_counter()
        if self._config_cache is not None and (now - self._config_cache_ts) < self._CONFIG_CACHE_TTL:
            return self._config_cache

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT
                    COALESCE(analysis_mode, 'assist') AS analysis_mode,
                    COALESCE(model_work_mode, 'single') AS model_work_mode,
                    COALESCE(decision_strategy, 'highest_confidence') AS decision_strategy,
                    COALESCE(confidence_threshold, 0.7) AS confidence_threshold,
                    COALESCE(cache_enabled, true) AS cache_enabled,
                    COALESCE(cache_ttl, 300) AS cache_ttl,
                    COALESCE(health_check_interval, 1800) AS health_check_interval
                FROM ai_config
                WHERE id = 1
                """
            )

        if row is None:
            cfg = dict(self._DEFAULT_CONFIG)
        else:
            cfg = dict(row)
            mode_alias = {"fallback": "failover"}
            strategy_alias = {"confidence": "highest_confidence", "strict": "vote"}
            cfg["model_work_mode"] = mode_alias.get(cfg["model_work_mode"], cfg["model_work_mode"])
            cfg["decision_strategy"] = strategy_alias.get(cfg["decision_strategy"], cfg["decision_strategy"])

        self._config_cache = cfg
        self._config_cache_ts = now
        return cfg

    async def get_health_interval(self) -> int:
        config = await self._load_ai_config()
        return int(config.get("health_check_interval", 1800) or 1800)

    async def should_analyze(self, request: RequestContext) -> bool:
        config = await self._load_ai_config()
        mode = config.get("analysis_mode", "assist")
        if mode == "off":
            return False
        if mode == "assist":
            return request.rule_result == "suspicious"
        return True

    async def get_confidence_threshold(self) -> float:
        config = await self._load_ai_config()
        return float(config.get("confidence_threshold", 0.7) or 0.7)

    async def get_enabled_models(self) -> list[dict]:
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, name, type, model_name, api_base_url, api_key_encrypted,
                       COALESCE(temperature, 0.1) AS temperature,
                       COALESCE(max_tokens, 1024) AS max_tokens,
                       COALESCE(top_p, 0.9) AS top_p,
                       COALESCE(timeout_seconds, 30) AS timeout_seconds,
                       COALESCE(max_concurrency, 5) AS max_concurrency,
                       COALESCE(qps_limit, 10) AS qps_limit,
                       COALESCE(priority, 100) AS priority,
                       system_prompt,
                       enabled
                FROM ai_models
                WHERE enabled = true
                ORDER BY priority ASC, id ASC
                """
            )
        return [dict(row) for row in rows]

    async def _build_model_config(self, row: dict) -> AIModelConfig:
        api_key = None
        encrypted = row.get("api_key_encrypted")
        if encrypted:
            from utils.crypto import decrypt_text

            try:
                api_key = decrypt_text(encrypted)
            except Exception:
                api_key = None

        return AIModelConfig(
            id=int(row["id"]),
            name=str(row["name"]),
            type=str(row["type"]),
            model_name=str(row["model_name"]),
            api_base_url=str(row["api_base_url"]),
            api_key=api_key,
            temperature=float(row["temperature"]),
            max_tokens=int(row["max_tokens"]),
            top_p=float(row["top_p"]),
            timeout_seconds=int(row["timeout_seconds"]),
            max_concurrency=int(row["max_concurrency"]),
            system_prompt=row.get("system_prompt"),
        )

    async def _get_adapter(self, row: dict):
        model_id = int(row["id"])
        cfg = await self._build_model_config(row)
        signature = (
            cfg.type,
            cfg.model_name,
            cfg.api_base_url,
            cfg.api_key or "",
            cfg.timeout_seconds,
            cfg.max_concurrency,
            cfg.temperature,
            cfg.max_tokens,
            cfg.top_p,
        )

        async with self._lock:
            current_sig = self.adapter_signatures.get(model_id)
            if current_sig == signature and model_id in self.adapters:
                return self.adapters[model_id]

            old = self.adapters.get(model_id)
            if old is not None:
                await old.aclose()

            adapter = OllamaAdapter(cfg) if cfg.type == "local" else OpenAIAdapter(cfg)
            self.adapters[model_id] = adapter
            self.adapter_signatures[model_id] = signature
            self.semaphores[model_id] = asyncio.Semaphore(cfg.max_concurrency)
            return adapter

    async def _apply_qps_limit(self, model_id: int, qps_limit: int) -> None:
        if qps_limit <= 0:
            return

        now = asyncio.get_event_loop().time()
        window = self.qps_windows[model_id]
        while window and now - window[0] >= 1.0:
            window.popleft()

        if len(window) >= qps_limit:
            wait = 1.0 - (now - window[0])
            if wait > 0:
                await asyncio.sleep(wait)

        window.append(asyncio.get_event_loop().time())

    async def _call_single_model(self, row: dict, prompt: str, system_prompt: str) -> AIAnalysisResult:
        model_id = int(row["id"])
        model_name = str(row["model_name"])
        priority = int(row["priority"])

        adapter = await self._get_adapter(row)
        semaphore = self.semaphores[model_id]
        timeout = max(1, int(row["timeout_seconds"]))

        self.queue_lengths[model_id] += 1
        await self.redis_client.hset(f"ai_model_status:{model_id}", mapping={"queue_length": self.queue_lengths[model_id]})

        try:
            async with semaphore:
                await self._apply_qps_limit(model_id, int(row.get("qps_limit", 10)))
                started = perf_counter()
                raw_response = await asyncio.wait_for(
                    adapter.analyze(prompt=prompt, system_prompt=system_prompt),
                    timeout=timeout,
                )
                elapsed_ms = int((perf_counter() - started) * 1000)
                self.response_windows[model_id].append(elapsed_ms)

                from ai.result_parser import AIResultParser

                parser = AIResultParser()
                parsed = parser.parse(
                    raw_response=raw_response,
                    model_config=await self._build_model_config(row),
                    response_time_ms=elapsed_ms,
                    prompt_sent=prompt,
                    cache_hit=False,
                )

                await self.redis_client.hset(
                    f"ai_model_status:{model_id}",
                    mapping={
                        "status": "online",
                        "avg_response_ms": self.get_avg_response_ms(model_id),
                        "error_count": 0,
                    },
                )
                await self.redis_client.set(f"ai:model:status:{model_id}", "online", ex=120)
                return parsed
        except (AIModelTimeoutError, TimeoutError, asyncio.TimeoutError) as exc:
            await self.incr_error_count(model_id)
            logger.error("模型调用超时 model=%s id=%s error=%s", model_name, model_id, exc)
            raise
        except (AIModelRequestError, Exception) as exc:
            await self.incr_error_count(model_id)
            logger.error("模型调用失败 model=%s id=%s error=%s", model_name, model_id, exc)
            raise
        finally:
            self.queue_lengths[model_id] = max(0, self.queue_lengths[model_id] - 1)
            await self.redis_client.hset(f"ai_model_status:{model_id}", mapping={"queue_length": self.queue_lengths[model_id]})

    async def _available_models(self, models: list[dict]) -> list[dict]:
        available: list[dict] = []
        for row in models:
            status = await self.redis_client.hget(f"ai_model_status:{int(row['id'])}", "status")
            if status in {"offline"}:
                continue
            available.append(row)
        return available

    def _pick_least_loaded(self, models: list[dict]) -> list[dict]:
        """按队列深度排序，队列相同时 round-robin 轮转，返回排好序的模型列表"""
        self._lb_counter += 1
        n = len(models)
        # 为每个模型计算排序键: (queue_depth, round_robin_offset)
        ranked = sorted(
            models,
            key=lambda m: (
                self.queue_lengths.get(int(m["id"]), 0),
                (int(m["id"]) + self._lb_counter) % n,
            ),
        )
        return ranked

    async def analyze(self, request: RequestContext, prompt: str, default_system_prompt: str) -> AIAnalysisResult:
        cfg = await self._load_ai_config()
        cache_enabled = bool(cfg.get("cache_enabled", True))
        cache_ttl = int(cfg.get("cache_ttl", 300) or 300)

        body_text = request.body.decode("utf-8", errors="ignore")
        cache_key = self.cache.generate_cache_key(request.method, request.url, body_text)
        if cache_enabled:
            cached = await self.cache.get(cache_key)
            if cached is not None:
                cached.cache_hit = True
                return cached

        models = await self.get_enabled_models()
        models = await self._available_models(models)
        if not models:
            raise AllModelsUnavailable("没有可用模型")

        work_mode = cfg.get("model_work_mode", "single")
        decision_strategy = cfg.get("decision_strategy", "highest_confidence")
        threshold = float(cfg.get("confidence_threshold", 0.7) or 0.7)

        if work_mode == "single":
            row = models[0]
            system_prompt = row.get("system_prompt") or default_system_prompt
            result = await self._call_single_model(row, prompt, system_prompt)
        elif work_mode == "failover":
            result = None
            for row in models:
                try:
                    system_prompt = row.get("system_prompt") or default_system_prompt
                    result = await self._call_single_model(row, prompt, system_prompt)
                    break
                except Exception:
                    continue
            if result is None:
                raise AllModelsUnavailable("主备模型均不可用")
        elif work_mode == "load_balance":
            # 多路分流: 按最小队列深度选模型, 失败则尝试下一个
            ranked = self._pick_least_loaded(models)
            result = None
            for row in ranked:
                try:
                    system_prompt = row.get("system_prompt") or default_system_prompt
                    result = await self._call_single_model(row, prompt, system_prompt)
                    break
                except Exception:
                    logger.warning("多路分流模型失败 model_id=%s, 尝试下一个", row["id"])
                    continue
            if result is None:
                raise AllModelsUnavailable("多路分流模型均不可用")
        elif work_mode == "multi":
            priorities = {int(item["id"]): int(item["priority"]) for item in models}
            max_timeout = max(int(item.get("timeout_seconds", 30)) for item in models) + 5
            tasks = [
                self._call_single_model(item, prompt, item.get("system_prompt") or default_system_prompt)
                for item in models
            ]
            done = await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=max_timeout)
            results = [item for item in done if isinstance(item, AIAnalysisResult)]
            if not results:
                raise AllModelsUnavailable("多模型调用全部失败")
            result = self.decision_maker.decide(results, decision_strategy, threshold, priorities)
        else:
            row = models[0]
            system_prompt = row.get("system_prompt") or default_system_prompt
            result = await self._call_single_model(row, prompt, system_prompt)

        if cache_enabled:
            await self.cache.set(cache_key, result, cache_ttl)
        return result

    async def get_error_count(self, model_id: int) -> int:
        value = await self.redis_client.hget(f"ai_model_status:{model_id}", "error_count")
        return int(value or 0)

    async def incr_error_count(self, model_id: int) -> int:
        value = await self.redis_client.hincrby(f"ai_model_status:{model_id}", "error_count", 1)
        if int(value) >= 3:
            await self.redis_client.hset(f"ai_model_status:{model_id}", mapping={"status": "offline"})
            await self.redis_client.set(f"ai:model:status:{model_id}", "offline", ex=120)
        return int(value)

    def get_avg_response_ms(self, model_id: int) -> int:
        window = self.response_windows.get(model_id)
        if not window:
            return 0
        return int(sum(window) / len(window))

    async def health_check_model(self, row: dict) -> bool:
        model_id = int(row["id"])
        try:
            adapter = await self._get_adapter(row)
            ok = await adapter.health_check()
            if ok:
                await self.redis_client.hset(f"ai_model_status:{model_id}", mapping={"error_count": 0})
                await self.redis_client.set(f"ai:model:status:{model_id}", "online", ex=120)
            else:
                await self.incr_error_count(model_id)
            return ok
        except Exception as exc:
            logger.error("模型健康检查异常 model_id=%s error=%s", model_id, exc)
            await self.incr_error_count(model_id)
            return False
