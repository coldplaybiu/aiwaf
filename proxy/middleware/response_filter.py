# 文件路径: proxy/middleware/response_filter.py
import asyncio
import html
import json
import re
from dataclasses import dataclass
from datetime import datetime

import asyncpg
import redis.asyncio as redis

from config import settings
from middleware import BaseMiddleware
from models import RequestContext, ResponseContext
from utils.logger import setup_proxy_logger


@dataclass
class CompiledResponseRule:
    id: int
    name: str
    data_type: str
    pattern: str
    action: str
    mask_char: str
    priority: int
    compiled: re.Pattern


class ResponseFilterMiddleware(BaseMiddleware):
    TEXT_CONTENT_TYPES = {
        "text/html",
        "text/plain",
        "application/json",
        "application/javascript",
        "application/xml",
        "text/xml",
        "text/css",
    }

    def __init__(self, db_pool: asyncpg.Pool):
        self.db_pool = db_pool
        self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
        self.rules: list[CompiledResponseRule] = []
        self.max_size_bytes = 1024 * 1024
        self.hide_server_header = True
        self.logger = setup_proxy_logger()

    async def startup(self) -> None:
        await self.reload_rules()

    async def shutdown(self) -> None:
        await self.redis_client.close()

    async def reload_rules(self) -> None:
        async with self.db_pool.acquire() as conn:
            rule_rows = await conn.fetch(
                """
                SELECT id, name,
                       COALESCE(data_type, 'custom') AS data_type,
                       pattern,
                       COALESCE(action, 'mask') AS action,
                       COALESCE(mask_char, '***') AS mask_char,
                       COALESCE(priority, 100) AS priority
                FROM response_detection_rules
                WHERE enabled = true
                ORDER BY priority ASC, id ASC
                """
            )
            setting_rows = await conn.fetch(
                """
                SELECT setting_key, setting_value
                FROM system_settings
                WHERE setting_key IN ('response_detect_max_size', 'hide_server_header', 'response_5xx_alert_threshold')
                """
            )

        compiled_rules: list[CompiledResponseRule] = []
        for row in rule_rows:
            try:
                compiled = re.compile(str(row["pattern"]), re.IGNORECASE)
            except re.error:
                continue

            compiled_rules.append(
                CompiledResponseRule(
                    id=int(row["id"]),
                    name=str(row["name"]),
                    data_type=str(row["data_type"]),
                    pattern=str(row["pattern"]),
                    action=str(row["action"]),
                    mask_char=str(row["mask_char"] or "***"),
                    priority=int(row["priority"]),
                    compiled=compiled,
                )
            )

        settings_map = {row["setting_key"]: row["setting_value"] for row in setting_rows}
        max_size = int(settings_map.get("response_detect_max_size", str(1024 * 1024)))
        self.max_size_bytes = max(1024, max_size)
        self.hide_server_header = str(settings_map.get("hide_server_header", "true")).lower() == "true"
        self.rules = compiled_rules

    @staticmethod
    def _is_text_content(content_type: str) -> bool:
        lowered = content_type.lower()
        return any(item in lowered for item in ResponseFilterMiddleware.TEXT_CONTENT_TYPES)

    @staticmethod
    def _strip_server_headers(headers: dict) -> dict:
        sanitized = dict(headers)
        for key in ["Server", "X-Powered-By", "X-AspNet-Version", "X-AspNetMvc-Version"]:
            sanitized.pop(key, None)
            sanitized.pop(key.lower(), None)
        return sanitized

    async def _safe_search(self, pattern: re.Pattern, text: str, timeout: float = 0.02):
        try:
            return await asyncio.wait_for(asyncio.to_thread(pattern.search, text), timeout=timeout)
        except Exception:
            return None

    async def _safe_sub(self, pattern: re.Pattern, repl: str, text: str, timeout: float = 0.05) -> str:
        try:
            return await asyncio.wait_for(asyncio.to_thread(pattern.sub, repl, text), timeout=timeout)
        except Exception:
            return text

    async def _count_5xx(self, site_id: int, status_code: int) -> None:
        if status_code < 500 or status_code >= 600:
            return

        now = datetime.now()
        hour_key = now.strftime("%Y%m%d%H")
        await self.redis_client.incr(f"stats:5xx:{site_id}:{hour_key}")
        await self.redis_client.expire(f"stats:5xx:{site_id}:{hour_key}", 7200)

        window_key = f"stats:5xx_window:{site_id}"
        count = await self.redis_client.incr(window_key)
        await self.redis_client.expire(window_key, 300)

        threshold = int(await self.redis_client.get("stats:5xx:threshold") or 20)
        if count >= threshold:
            self.logger.warning("后端5xx异常增高 site_id=%s count_5m=%s", site_id, count)

    async def process_request(self, request: RequestContext) -> ResponseContext | None:
        return None

    async def process_response(self, request: RequestContext, response: ResponseContext) -> ResponseContext:
        await self._count_5xx(site_id=request.site.id, status_code=response.status)

        headers = dict(response.headers)
        if self.hide_server_header:
            headers = self._strip_server_headers(headers)

        content_type = str(headers.get("Content-Type") or headers.get("content-type") or "")
        cookies = response.set_cookies
        if not self._is_text_content(content_type):
            return ResponseContext(status=response.status, headers=headers, body=response.body, set_cookies=cookies)

        if len(response.body or b"") > self.max_size_bytes:
            return ResponseContext(status=response.status, headers=headers, body=response.body, set_cookies=cookies)

        if not self.rules:
            return ResponseContext(status=response.status, headers=headers, body=response.body, set_cookies=cookies)

        text_body = (response.body or b"").decode("utf-8", errors="ignore")
        if not text_body:
            return ResponseContext(status=response.status, headers=headers, body=response.body, set_cookies=cookies)

        mutated_body = text_body
        matched_rule = None

        for rule in self.rules:
            match = await self._safe_search(rule.compiled, mutated_body)
            if not match:
                continue

            matched_rule = rule
            if rule.action == "block":
                block_html = f"""
<!doctype html>
<html lang=\"zh-CN\">
<head><meta charset=\"UTF-8\" /><meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" /><title>响应已拦截</title>
<style>body{{margin:0;display:flex;justify-content:center;align-items:center;min-height:100vh;background:#0f172a;color:#fff;font-family:Arial,"Microsoft YaHei"}}.card{{background:#1e293b;padding:28px;border-radius:12px;max-width:560px}}p{{line-height:1.8;color:#cbd5e1}}</style>
</head>
<body><div class=\"card\"><h2>响应内容被安全策略拦截</h2><p>命中规则：{html.escape(rule.name)}</p></div></body>
</html>
""".strip()
                body_bytes = block_html.encode("utf-8")
                headers["Content-Type"] = "text/html; charset=utf-8"
                headers["Content-Length"] = str(len(body_bytes))
                return ResponseContext(status=403, headers=headers, body=body_bytes, set_cookies=cookies)

            if rule.action == "mask":
                mutated_body = await self._safe_sub(rule.compiled, rule.mask_char or "***", mutated_body)
                continue

            if rule.action == "log":
                self.logger.warning(
                    "响应体命中检测规则 rule=%s site_id=%s request_id=%s",
                    rule.name,
                    request.site.id,
                    request.request_id,
                )

        if matched_rule is None:
            return ResponseContext(status=response.status, headers=headers, body=response.body, set_cookies=cookies)

        body_bytes = mutated_body.encode("utf-8")
        headers["Content-Length"] = str(len(body_bytes))
        return ResponseContext(status=response.status, headers=headers, body=body_bytes, set_cookies=cookies)
