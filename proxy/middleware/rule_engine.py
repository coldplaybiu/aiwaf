# 文件路径: proxy/middleware/rule_engine.py
import asyncio
import contextlib
import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote_plus

import asyncpg
import redis.asyncio as redis

from config import settings
from middleware import BaseMiddleware
from models import RequestContext, ResponseContext

logger = logging.getLogger(__name__)


@dataclass
class CompiledRule:
    id: int
    rule_code: str
    name: str
    description: str
    detection_target: list[str]
    match_type: str
    pattern: str
    action: str
    severity: str
    priority: int
    tags: list[str]
    enabled: bool
    is_builtin: bool
    compiled_regex: re.Pattern | None = None


class RuleEngineMiddleware(BaseMiddleware):
    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self.db_pool = db_pool
        self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
        self.cache_key = "proxy:rules:enabled"
        self.rules: list[CompiledRule] = []
        self.rule_cache_loaded = False
        self.hit_queue: asyncio.Queue[tuple[int, str]] = asyncio.Queue(maxsize=10000)
        self.flush_task: asyncio.Task | None = None
        self._flush_interval = 3
        self._settings_cache: dict[str, str] = {}
        self._settings_updated_at: float = 0
        self._auto_ban_policies: list[dict] = []
        self._auto_ban_policies_ts: float = 0

    async def startup(self) -> None:
        await self.reload_rules()
        self.flush_task = asyncio.create_task(self._flush_hits_loop())

    async def shutdown(self) -> None:
        if self.flush_task:
            self.flush_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.flush_task
        await self.redis_client.close()

    async def reload_rules(self, force: bool = False) -> None:
        rows = None
        cached = None if force else await self.redis_client.get(self.cache_key)
        if cached:
            try:
                rows = json.loads(cached)
            except Exception:
                rows = None

        if rows is None:
            async with self.db_pool.acquire() as conn:
                db_rows = await conn.fetch(
                    """
                    SELECT id, COALESCE(rule_code, CONCAT('R', id::text)) AS rule_code, name,
                           COALESCE(description, '') AS description,
                           COALESCE(detection_target_json, '["all"]'::jsonb) AS detection_target_json,
                           COALESCE(match_type, 'regex') AS match_type,
                           pattern, action, severity, priority,
                           COALESCE(tags_json, '[]'::jsonb) AS tags_json,
                           enabled, COALESCE(is_builtin, false) AS is_builtin
                    FROM rules
                    WHERE enabled = true
                    ORDER BY priority ASC, id ASC
                    """
                )
            rows = [dict(row) for row in db_rows]
            await self.redis_client.setex(self.cache_key, 60, json.dumps(rows, ensure_ascii=False))

        compiled: list[CompiledRule] = []
        for row in rows:
            match_type = row["match_type"]
            pattern = row["pattern"]
            compiled_regex = None
            if match_type == "regex":
                try:
                    compiled_regex = re.compile(pattern, re.IGNORECASE)
                except re.error:
                    logger.warning("规则 %s 正则表达式无效，已跳过: %s", row.get("rule_code"), pattern)
                    continue

            dt_raw = row["detection_target_json"]
            detection_target = json.loads(dt_raw) if isinstance(dt_raw, str) else (dt_raw or ["all"])
            tags_raw = row["tags_json"]
            tags = json.loads(tags_raw) if isinstance(tags_raw, str) else (tags_raw or [])

            compiled.append(
                CompiledRule(
                    id=row["id"],
                    rule_code=row["rule_code"],
                    name=row["name"],
                    description=row["description"],
                    detection_target=detection_target,
                    match_type=match_type,
                    pattern=pattern,
                    action=row["action"],
                    severity=row["severity"],
                    priority=row["priority"],
                    tags=tags,
                    enabled=row["enabled"],
                    is_builtin=row["is_builtin"],
                    compiled_regex=compiled_regex,
                )
            )

        self.rules = compiled
        self.rule_cache_loaded = True

    async def _get_system_settings(self) -> dict[str, str]:
        now = asyncio.get_event_loop().time()
        if self._settings_cache and now - self._settings_updated_at < 30:
            return self._settings_cache

        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("SELECT setting_key, setting_value FROM system_settings")

        self._settings_cache = {row["setting_key"]: row["setting_value"] for row in rows}
        self._settings_updated_at = now
        return self._settings_cache

    async def _load_auto_ban_policies(self) -> list[dict]:
        now = asyncio.get_event_loop().time()
        if self._auto_ban_policies and now - self._auto_ban_policies_ts < 30:
            return self._auto_ban_policies

        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, name, attack_types, threshold, time_window,
                       ban_duration, enabled, priority
                FROM auto_ban_policies
                WHERE enabled = true
                ORDER BY priority ASC, id ASC
                """
            )
        self._auto_ban_policies = [dict(r) for r in rows]
        self._auto_ban_policies_ts = now
        return self._auto_ban_policies

    async def _handle_auto_ban(self, request: RequestContext, rule: CompiledRule) -> None:
        policies = await self._load_auto_ban_policies()

        if not policies:
            # 无自定义策略时回退到旧的 system_settings 逻辑
            await self._handle_auto_ban_legacy(request, rule)
            return

        rule_tags_lower = [t.lower() for t in (rule.tags or [])]
        rule_name_lower = rule.name.lower()

        for policy in policies:
            policy_types = policy["attack_types"] or []
            # 如果策略指定了攻击类型，检查是否匹配
            if policy_types:
                matched = False
                for pt in policy_types:
                    pt_lower = pt.lower()
                    if pt_lower in rule_name_lower or any(pt_lower in t for t in rule_tags_lower):
                        matched = True
                        break
                if not matched:
                    continue

            policy_id = policy["id"]
            threshold = policy["threshold"]
            time_window = policy["time_window"]
            duration = policy["ban_duration"]

            counter_key = f"auto_ban:{policy_id}:{request.client_ip}"
            total = await self.redis_client.incr(counter_key)
            if total == 1:
                await self.redis_client.expire(counter_key, time_window)

            if total < threshold:
                continue

            # 达到阈值 — 封禁
            ban_key = f"temp_ban:{request.client_ip}"
            if duration > 0:
                await self.redis_client.setex(ban_key, duration, "1")
                expires_at = datetime.now(timezone.utc) + timedelta(seconds=duration)
            else:
                await self.redis_client.set(ban_key, "1")
                expires_at = None

            try:
                async with self.db_pool.acquire() as conn:
                    await conn.execute(
                        """
                        INSERT INTO ip_blacklist (ip_cidr, reason, expires_at, source, auto_reason, auto_rule_id)
                        VALUES ($1::inet, $2, $3, 'auto', $4, $5)
                        ON CONFLICT (ip_cidr) DO NOTHING
                        """,
                        request.client_ip,
                        f"自动封禁策略[{policy['name']}]触发",
                        expires_at,
                        f"策略[{policy['name']}] 规则命中: {rule.rule_code} {rule.name}",
                        rule.id,
                    )
            except Exception:
                logger.exception("自动封禁写入ip_blacklist失败, ip=%s, policy=%s", request.client_ip, policy["name"])
            # 封禁已触发，删除计数器，下次解封后重新计数
            await self.redis_client.delete(counter_key)
            # 通知IP过滤中间件立即刷新黑名单缓存
            await self.redis_client.publish("proxy:config:reload", "blacklist")
            break

    async def _handle_auto_ban_legacy(self, request: RequestContext, rule: CompiledRule) -> None:
        """旧版基于 system_settings 的单一全局自动封禁逻辑"""
        settings_map = await self._get_system_settings()
        auto_enabled = settings_map.get("auto_ban_enabled", "true").lower() == "true"
        if not auto_enabled:
            return

        threshold = int(settings_map.get("auto_ban_threshold", "10"))
        duration = int(settings_map.get("auto_ban_duration_seconds", "1800"))

        counter_key = f"auto_ban_counter:{request.client_ip}"
        total = await self.redis_client.incr(counter_key)
        if total == 1:
            await self.redis_client.expire(counter_key, 300)

        if total < threshold:
            return

        await self.redis_client.setex(f"temp_ban:{request.client_ip}", duration, "1")

        expires_at = datetime.now(timezone.utc) + timedelta(seconds=duration) if duration > 0 else None
        try:
            async with self.db_pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO ip_blacklist (ip_cidr, reason, expires_at, source, auto_reason, auto_rule_id)
                    VALUES ($1::inet, $2, $3, 'auto', $4, $5)
                    ON CONFLICT (ip_cidr) DO NOTHING
                    """,
                    request.client_ip,
                    "自动封禁：短时间内多次触发拦截",
                    expires_at,
                    f"规则命中触发自动封禁: {rule.rule_code} {rule.name}",
                    rule.id,
                )
        except Exception:
            logger.exception("自动封禁(legacy)写入ip_blacklist失败, ip=%s", request.client_ip)
        # 封禁已触发，删除计数器，下次解封后重新计数
        await self.redis_client.delete(counter_key)
        # 通知IP过滤中间件立即刷新黑名单缓存
        await self.redis_client.publish("proxy:config:reload", "blacklist")

    def _extract_targets(self, request: RequestContext, targets: list[str]) -> list[str]:
        values: list[str] = []
        if "all" in targets:
            targets = ["url_path", "url_params", "headers", "body", "cookie"]

        if "url_path" in targets:
            values.append(request.path)
        if "url_params" in targets:
            raw_qs = request.query_string
            if raw_qs:
                values.append(raw_qs)
                decoded_qs = unquote_plus(raw_qs)
                if decoded_qs != raw_qs:
                    values.append(decoded_qs)
        if "headers" in targets:
            header_text = "\n".join(f"{k}: {v}" for k, v in request.headers.items())
            values.append(header_text)
        if "body" in targets:
            raw_body = request.body.decode("utf-8", errors="ignore")
            if raw_body:
                values.append(raw_body)
                decoded_body = unquote_plus(raw_body)
                if decoded_body != raw_body:
                    values.append(decoded_body)
        if "cookie" in targets:
            values.append(request.headers.get("Cookie", ""))

        return [v for v in values if v]

    def _match(self, rule: CompiledRule, content: str) -> str | None:
        if rule.match_type == "regex":
            m = rule.compiled_regex.search(content) if rule.compiled_regex else None
            return m.group(0) if m else None
        if rule.match_type == "contains":
            return rule.pattern if rule.pattern.lower() in content.lower() else None
        if rule.match_type == "equals":
            return content if content.lower() == rule.pattern.lower() else None
        if rule.match_type == "starts_with":
            return rule.pattern if content.lower().startswith(rule.pattern.lower()) else None
        return None

    async def process_request(self, request: RequestContext) -> ResponseContext | None:
        if request.action == "allow":
            request.rule_result = "clean"
            return None

        if not self.rule_cache_loaded:
            await self.reload_rules()

        if request.site.protection_mode == "learning":
            request.rule_result = "clean"
            request.action = "allow"
            return None

        has_block = False
        has_log = False
        low_hits = 0

        for rule in self.rules:
            candidate_values = self._extract_targets(request, rule.detection_target)
            matched_content = None
            for value in candidate_values:
                matched_content = self._match(rule, value)
                if matched_content is not None:
                    break

            if matched_content is None:
                continue

            request.matched_rules.append(
                {
                    "rule_id": rule.id,
                    "rule_code": rule.rule_code,
                    "rule_name": rule.name,
                    "matched_content": matched_content,
                    "action": rule.action,
                    "severity": rule.severity,
                }
            )
            try:
                self.hit_queue.put_nowait((rule.id, matched_content))
            except asyncio.QueueFull:
                pass

            if rule.severity in {"low", "info"}:
                low_hits += 1

            action = "log" if request.site.protection_mode == "monitor" else rule.action
            if action == "allow":
                request.action = "allow"
                request.rule_result = "clean"
                return None

            if action == "log":
                has_log = True
                request.action = "log"
                continue

            if action == "captcha":
                request.action = "captcha"
                has_log = True
                continue

            if action == "block":
                has_block = True
                request.action = "block"
                request.attack_type = ",".join(rule.tags) if rule.tags else rule.name
                request.rule_result = "malicious"
                await self._handle_auto_ban(request, rule)
                return ResponseContext(
                    status=403,
                    headers={"Content-Type": "application/json; charset=utf-8"},
                    body=json.dumps(
                        {
                            "code": 40301,
                            "message": "请求被规则引擎拦截",
                            "data": {"request_id": request.request_id, "matched_rule": rule.rule_code},
                        },
                        ensure_ascii=False,
                    ).encode("utf-8"),
                )

        if has_block:
            request.rule_result = "malicious"
        elif has_log or low_hits >= 2:
            request.rule_result = "suspicious"
        else:
            request.rule_result = "clean"

        return None

    async def process_response(self, request: RequestContext, response: ResponseContext) -> ResponseContext:
        return response

    async def _flush_hits_loop(self) -> None:
        while True:
            await asyncio.sleep(self._flush_interval)
            await self._flush_hits_once()

    async def _flush_hits_once(self) -> None:
        if self.hit_queue.empty():
            return

        counter: dict[int, int] = {}
        while not self.hit_queue.empty():
            rule_id, _ = await self.hit_queue.get()
            counter[rule_id] = counter.get(rule_id, 0) + 1

        if not counter:
            return

        async with self.db_pool.acquire() as conn:
            for rule_id, hit_count in counter.items():
                await conn.execute(
                    """
                    UPDATE rules
                    SET hit_count = COALESCE(hit_count, 0) + $2,
                        last_hit_at = NOW()
                    WHERE id = $1
                    """,
                    rule_id,
                    hit_count,
                )
