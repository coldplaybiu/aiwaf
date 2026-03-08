# 文件路径: proxy/middleware/rate_limiter.py
import asyncio
import hashlib
import ipaddress
import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from urllib.parse import urlparse

import asyncpg
import redis.asyncio as redis

from config import settings
from middleware import BaseMiddleware
from models import RequestContext, ResponseContext

_logger = logging.getLogger(__name__)


@dataclass
class RateLimitRule:
    id: int
    name: str
    path_pattern: str
    http_methods: list[str]
    time_window: int
    max_requests: int
    action: str
    delay_seconds: int
    ban_duration: int
    site_id: int | None
    enabled: bool
    match_type: str
    compiled_regex: re.Pattern | None = None


@dataclass
class RateLimitResult:
    limited: bool
    rule: RateLimitRule | None = None


class RateLimitMiddleware(BaseMiddleware):
    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self.db_pool = db_pool
        self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
        self.rules: list[RateLimitRule] = []
        self.whitelist_networks: list[ipaddress._BaseNetwork] = []

    async def startup(self) -> None:
        await self.reload_rules()

    async def shutdown(self) -> None:
        await self.redis_client.close()

    async def reload_rules(self) -> None:
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, name,
                       COALESCE(path_pattern, '*') AS path_pattern,
                       COALESCE(http_methods, '[]'::jsonb) AS http_methods,
                       COALESCE(time_window, 60) AS time_window,
                       COALESCE(max_requests, 100) AS max_requests,
                       COALESCE(action, 'block') AS action,
                       COALESCE(delay_seconds, 3) AS delay_seconds,
                       COALESCE(ban_duration, 1800) AS ban_duration,
                       site_id,
                       COALESCE(enabled, true) AS enabled
                FROM rate_limit_rules
                WHERE COALESCE(enabled, true) = true
                ORDER BY id ASC
                """
            )
            whitelist_rows = await conn.fetch("SELECT ip_cidr FROM ip_whitelist")

        parsed_rules: list[RateLimitRule] = []
        for row in rows:
            pattern = str(row["path_pattern"] or "*")
            raw_methods = row["http_methods"] or []
            if isinstance(raw_methods, str):
                try:
                    raw_methods = json.loads(raw_methods)
                except (json.JSONDecodeError, TypeError):
                    raw_methods = []
            methods = [str(item).upper() for item in raw_methods]
            if not methods or "ALL" in methods:
                methods = ["ALL"]

            # 如果用户输入了完整 URL，则提取路径部分
            if pattern not in ("*",) and not pattern.startswith("re:") and "://" in pattern:
                parsed_url = urlparse(pattern)
                pattern = parsed_url.path or "/"

            if pattern == "*":
                match_type = "wildcard"
                compiled = None
            elif "*" in pattern:
                match_type = "wildcard"
                regex = "^" + re.escape(pattern).replace("\\*", ".*") + "$"
                compiled = re.compile(regex)
            elif pattern.startswith("re:"):
                match_type = "regex"
                try:
                    compiled = re.compile(pattern[3:])
                except re.error:
                    _logger.warning("限流规则 %s 正则无效，已跳过: %s", row.get("id"), pattern)
                    continue
            else:
                match_type = "exact"
                compiled = None

            parsed_rules.append(
                RateLimitRule(
                    id=int(row["id"]),
                    name=str(row["name"]),
                    path_pattern=pattern,
                    http_methods=methods,
                    time_window=int(row["time_window"]),
                    max_requests=int(row["max_requests"]),
                    action=str(row["action"]),
                    delay_seconds=int(row["delay_seconds"]),
                    ban_duration=int(row["ban_duration"]),
                    site_id=row["site_id"],
                    enabled=bool(row["enabled"]),
                    match_type=match_type,
                    compiled_regex=compiled,
                )
            )

        self.rules = sorted(parsed_rules, key=self._rule_priority_key)

        networks: list[ipaddress._BaseNetwork] = []
        for row in whitelist_rows:
            try:
                networks.append(ipaddress.ip_network(row["ip_cidr"], strict=False))
            except ValueError:
                continue
        self.whitelist_networks = networks

    def _rule_priority_key(self, rule: RateLimitRule) -> tuple[int, int]:
        if rule.match_type == "exact":
            return (0, -len(rule.path_pattern))
        if rule.match_type == "regex":
            return (1, -len(rule.path_pattern))
        return (2, -len(rule.path_pattern))

    def _is_whitelisted(self, client_ip: str) -> bool:
        try:
            ip_obj = ipaddress.ip_address(client_ip)
        except ValueError:
            return False
        return any(ip_obj in network for network in self.whitelist_networks)

    def _match_rule(self, rule: RateLimitRule, path: str, method: str, site_id: int) -> bool:
        if rule.site_id is not None and int(rule.site_id) != int(site_id):
            return False

        if "ALL" not in rule.http_methods and method.upper() not in rule.http_methods:
            return False

        if rule.match_type == "exact":
            return path == rule.path_pattern
        if rule.match_type in {"wildcard", "regex"} and rule.compiled_regex is not None:
            return bool(rule.compiled_regex.search(path))
        return rule.path_pattern == "*"

    def _matched_rules(self, path: str, method: str, site_id: int) -> list[RateLimitRule]:
        return [rule for rule in self.rules if self._match_rule(rule, path, method, site_id)]

    async def check_rate_limit(self, ip: str, path: str, method: str, site_id: int) -> RateLimitResult:
        now_ms = int(time.time() * 1000)
        matched = self._matched_rules(path, method, site_id)

        for rule in matched:
            path_hash = hashlib.sha256(rule.path_pattern.encode("utf-8")).hexdigest()[:16]
            key = f"rate_limit:{site_id}:{ip}:{path_hash}"
            window_ms = rule.time_window * 1000

            pipe = self.redis_client.pipeline()
            pipe.zremrangebyscore(key, 0, now_ms - window_ms)
            pipe.zcard(key)
            _, count = await pipe.execute()

            if int(count or 0) >= rule.max_requests:
                return RateLimitResult(limited=True, rule=rule)

            member = f"{now_ms}:{uuid.uuid4()}"
            pipe = self.redis_client.pipeline()
            pipe.zadd(key, {member: now_ms})
            pipe.expire(key, rule.time_window + 1)
            await pipe.execute()

        return RateLimitResult(limited=False)

    async def process_request(self, request: RequestContext) -> ResponseContext | None:
        if request.action == "allow":
            return None

        if self._is_whitelisted(request.client_ip):
            return None

        result = await self.check_rate_limit(
            ip=request.client_ip,
            path=request.path,
            method=request.method,
            site_id=request.site.id,
        )

        if not result.limited or result.rule is None:
            return None

        rule = result.rule
        request.attack_type = "rate_limit"
        request.rule_result = "malicious"
        request.action = "block" if rule.action in {"block", "temp_ban"} else "log"

        if rule.action == "delay":
            await asyncio.sleep(max(0, rule.delay_seconds))
            return None

        if rule.action == "captcha":
            request.action = "captcha"
            request.ai_result = {"skipped": True, "reason": "rate_limit_captcha"}
            return None

        if rule.action == "temp_ban":
            await self.redis_client.setex(f"temp_ban:{request.client_ip}", max(1, rule.ban_duration), "1")
            # 同步写入数据库黑名单
            try:
                async with self.db_pool.acquire() as conn:
                    await conn.execute(
                        """
                        INSERT INTO ip_blacklist (ip_cidr, reason, source, expires_at, created_at)
                        VALUES ($1, $2, $3, NOW() + make_interval(secs := $4), NOW())
                        ON CONFLICT (ip_cidr) DO UPDATE SET
                            reason = EXCLUDED.reason,
                            expires_at = EXCLUDED.expires_at
                        """,
                        request.client_ip,
                        f"频率限制临时封禁：{rule.name}",
                        "rate_limit",
                        rule.ban_duration,
                    )
            except Exception as exc:
                _logger.warning("临时封禁写入数据库失败 ip=%s error=%s", request.client_ip, exc)

        payload = {
            "code": 40320,
            "message": "请求过于频繁，已触发频率限制",
            "data": {
                "rule_id": rule.id,
                "rule_name": rule.name,
                "action": rule.action,
                "time_window": rule.time_window,
                "max_requests": rule.max_requests,
            },
        }
        return ResponseContext(
            status=429,
            headers={"Content-Type": "application/json; charset=utf-8"},
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        )

    async def process_response(self, request: RequestContext, response: ResponseContext) -> ResponseContext:
        return response
