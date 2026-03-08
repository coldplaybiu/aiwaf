# 文件路径: proxy/utils/logger.py
import asyncio
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

import asyncpg


def setup_proxy_logger() -> logging.Logger:
    logger = logging.getLogger("ai_waf_proxy")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s] [%(request_id)s] %(message)s")

    class RequestIdFilter(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            if not hasattr(record, "request_id"):
                record.request_id = "-"
            return True

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    console.addFilter(RequestIdFilter())

    log_dir = Path(__file__).resolve().parents[1] / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(log_dir / "proxy.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8")
    file_handler.setFormatter(fmt)
    file_handler.addFilter(RequestIdFilter())

    logger.addHandler(console)
    logger.addHandler(file_handler)
    return logger


class AsyncDBLogWriter:
    def __init__(self, db_pool: asyncpg.Pool, flush_interval: int = 5, batch_size: int = 200) -> None:
        self.db_pool = db_pool
        self.flush_interval = flush_interval
        self.batch_size = batch_size
        self.attack_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=10000)
        self.access_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=50000)
        self._task: asyncio.Task | None = None
        self.logger = setup_proxy_logger()
        self._access_log_enabled_cache = True
        self._settings_last_check = 0.0

    async def startup(self) -> None:
        self._task = asyncio.create_task(self._flush_loop())

    async def shutdown(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.flush_once(force=True)

    async def enqueue_attack(self, payload: dict) -> None:
        try:
            self.attack_queue.put_nowait(payload)
        except asyncio.QueueFull:
            self.logger.warning("攻击日志队列已满，丢弃一条记录")

    async def enqueue_access(self, payload: dict) -> None:
        if await self._is_access_log_enabled():
            try:
                self.access_queue.put_nowait(payload)
            except asyncio.QueueFull:
                pass  # 访问日志可静默丢弃

    async def _is_access_log_enabled(self) -> bool:
        now = asyncio.get_running_loop().time()
        if now - self._settings_last_check < 5:
            return self._access_log_enabled_cache

        self._settings_last_check = now
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow("SELECT setting_value FROM system_settings WHERE setting_key='access_log_enabled'")
        if row is None:
            self._access_log_enabled_cache = True
        else:
            self._access_log_enabled_cache = str(row["setting_value"]).lower() == "true"
        return self._access_log_enabled_cache

    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(self.flush_interval)
            try:
                await self.flush_once()
            except Exception:
                self.logger.exception("日志刷写异常")

    async def flush_once(self, force: bool = False) -> None:
        attack_batch: list[dict] = []
        access_batch: list[dict] = []

        while not self.attack_queue.empty() and (force or len(attack_batch) < self.batch_size):
            attack_batch.append(await self.attack_queue.get())

        while not self.access_queue.empty() and (force or len(access_batch) < self.batch_size):
            access_batch.append(await self.access_queue.get())

        if not attack_batch and not access_batch:
            return

        try:
            async with self.db_pool.acquire() as conn:
                if attack_batch:
                    await conn.executemany(
                        """
                        INSERT INTO attack_logs (
                            request_id, site_id, source_ip, source_country, source_country_name, country_code, source_province, method, host, path, query_string,
                            headers, request_body, matched_rule_id, ai_model, ai_score, attack_type,
                            action, reason, detection_method, ai_prompt, ai_raw_response,
                            ai_cache_hit, ai_response_ms, status_code, latency_ms, created_at
                        ) VALUES (
                            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11,
                            $12::jsonb, $13, $14, $15, $16, $17,
                            $18, $19, $20, $21, $22,
                            $23, $24, $25, $26, NOW()
                        )
                        """,
                        [
                            (
                                item["request_id"],
                                item.get("site_id"),
                                item.get("source_ip"),
                                item.get("source_country"),
                                item.get("source_country_name"),
                                item.get("source_country"),
                                item.get("source_province"),
                                item.get("method"),
                                item.get("host"),
                                item.get("path"),
                                item.get("query_string"),
                                json.dumps(item.get("headers", {}), ensure_ascii=False),
                                item.get("request_body"),
                                item.get("matched_rule_id"),
                                item.get("ai_model"),
                                item.get("ai_score"),
                                item.get("attack_type"),
                                item.get("action"),
                                item.get("reason"),
                                item.get("detection_method"),
                                item.get("ai_prompt"),
                                item.get("ai_raw_response"),
                                item.get("ai_cache_hit"),
                                item.get("ai_response_ms"),
                                item.get("status_code"),
                                item.get("latency_ms"),
                            )
                            for item in attack_batch
                        ],
                    )

                if access_batch:
                    await conn.executemany(
                        """
                        INSERT INTO access_logs (
                            request_id, site_id, source_ip, source_country, source_country_name, source_province, method, host, path,
                            query_string, headers, request_body,
                            status_code, bytes_sent, upstream_time_ms, total_time_ms, user_agent, created_at
                        ) VALUES (
                            $1, $2, $3, $4, $5, $6, $7, $8, $9,
                            $10, $11, $12,
                            $13, $14, $15, $16, $17, NOW()
                        )
                        """,
                        [
                            (
                                item["request_id"],
                                item.get("site_id"),
                                item.get("source_ip"),
                                item.get("source_country"),
                                item.get("source_country_name"),
                                item.get("source_province"),
                                item.get("method"),
                                item.get("host"),
                                item.get("path"),
                                item.get("query_string"),
                                json.dumps(item["headers"], ensure_ascii=False) if item.get("headers") else None,
                                item.get("request_body"),
                                item.get("status_code"),
                                item.get("bytes_sent"),
                                item.get("upstream_time_ms"),
                                item.get("total_time_ms"),
                                item.get("user_agent"),
                            )
                            for item in access_batch
                        ],
                    )
        except Exception:
            self.logger.exception("日志批量写入DB失败，attack=%d access=%d 条记录丢失", len(attack_batch), len(access_batch))


def mask_sensitive_headers(headers: dict) -> dict:
    masked = {}
    for key, value in headers.items():
        key_lower = key.lower()
        if key_lower == "authorization":
            if str(value).lower().startswith("bearer"):
                masked[key] = "Bearer ***"
            else:
                masked[key] = "***"
        elif key_lower == "cookie":
            masked[key] = "[MASKED]"
        else:
            masked[key] = value
    return masked
