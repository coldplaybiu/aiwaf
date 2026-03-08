# 文件路径: proxy/middleware/ip_filter.py
import asyncio
import contextlib
import ipaddress
import json
from datetime import datetime, timezone

import asyncpg
import redis.asyncio as redis

from config import settings
from geo.geoip import GeoIPLookup
from middleware import BaseMiddleware
from models import RequestContext, ResponseContext


class IPFilterMiddleware(BaseMiddleware):
    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self.db_pool = db_pool
        self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
        self.whitelist_networks: list[ipaddress._BaseNetwork] = []
        self.blacklist_networks: list[ipaddress._BaseNetwork] = []
        self.geo_rules: list[dict] = []
        self._refresh_task: asyncio.Task | None = None
        self._refresh_seconds = 60
        self.geo_lookup = GeoIPLookup(settings.geoip_db_path, settings.ip2region_db_path)

    async def startup(self) -> None:
        await self.reload_cache()
        self._refresh_task = asyncio.create_task(self._refresh_loop())

    async def shutdown(self) -> None:
        if self._refresh_task is not None:
            self._refresh_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._refresh_task
        await self.redis_client.close()

    async def _refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(self._refresh_seconds)
            await self.reload_cache()

    async def reload_cache(self) -> None:
        await self._load_ip_lists()
        await self._load_geo_rules()

    async def _load_ip_lists(self) -> None:
        now = datetime.now(timezone.utc)
        async with self.db_pool.acquire() as conn:
            whitelist_rows = await conn.fetch("SELECT ip_cidr FROM ip_whitelist")
            blacklist_rows = await conn.fetch(
                """
                SELECT ip_cidr, expires_at
                FROM ip_blacklist
                WHERE expires_at IS NULL OR expires_at > NOW()
                """
            )

        wl: list[ipaddress._BaseNetwork] = []
        for row in whitelist_rows:
            ip_cidr = row["ip_cidr"]
            if not ip_cidr:
                continue
            wl.append(ipaddress.ip_network(ip_cidr, strict=False))

        bl: list[ipaddress._BaseNetwork] = []
        for row in blacklist_rows:
            expires_at = row["expires_at"]
            if expires_at is not None and expires_at.replace(tzinfo=timezone.utc) <= now:
                continue
            ip_cidr = row["ip_cidr"]
            if not ip_cidr:
                continue
            bl.append(ipaddress.ip_network(ip_cidr, strict=False))

        self.whitelist_networks = wl
        self.blacklist_networks = bl


    async def _load_geo_rules(self) -> None:
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, country_code, country_name, action, site_id,
                       COALESCE(enabled, true) AS enabled,
                       remark
                FROM geo_rules
                WHERE COALESCE(enabled, true) = true
                """
            )

        self.geo_rules = [
            {
                "id": row["id"],
                "country_code": str(row["country_code"] or "").upper(),
                "country_name": row["country_name"] or str(row["country_code"] or ""),
                "action": row["action"],
                "site_id": row["site_id"],
                "enabled": row["enabled"],
                "remark": row["remark"],
            }
            for row in rows
        ]

    def _matched_geo_rules(self, request: RequestContext, country_code: str) -> list[dict]:
        matched: list[dict] = []
        for item in self.geo_rules:
            if item["country_code"] != country_code:
                continue
            site_id = item.get("site_id")
            if site_id is not None and site_id != request.site.id:
                continue
            matched.append(item)
        return matched

    def _has_allow_scope(self, request: RequestContext) -> bool:
        for item in self.geo_rules:
            if item.get("action") != "allow":
                continue
            site_id = item.get("site_id")
            if site_id is None or site_id == request.site.id:
                return True
        return False

    def _ip_in_networks(self, client_ip: str, networks: list[ipaddress._BaseNetwork]) -> bool:
        try:
            ip_obj = ipaddress.ip_address(client_ip)
        except ValueError:
            return False
        return any(ip_obj in net for net in networks)

    async def process_request(self, request: RequestContext) -> ResponseContext | None:
        client_ip = request.client_ip

        # 1. 白名单命中直接放行并跳过后续检测
        if self._ip_in_networks(client_ip, self.whitelist_networks):
            request.action = "allow"
            request.rule_result = "clean"
            request.ai_result = {"skipped": True, "reason": "ip_whitelist"}
            return None

        # 2. 黑名单命中直接拦截
        if self._ip_in_networks(client_ip, self.blacklist_networks):
            request.action = "block"
            request.block_reason = "ip_blacklist"
            return ResponseContext(
                status=403,
                headers={"Content-Type": "application/json; charset=utf-8"},
                body=json.dumps(
                    {"code": 40302, "message": "IP已在黑名单中", "data": {"ip": client_ip}}, ensure_ascii=False
                ).encode("utf-8"),
            )

        # 3. Redis临时封禁
        if await self.redis_client.exists(f"temp_ban:{client_ip}"):
            request.action = "block"
            request.block_reason = "ip_temp_ban"
            return ResponseContext(
                status=403,
                headers={"Content-Type": "application/json; charset=utf-8"},
                body=json.dumps(
                    {"code": 40303, "message": "IP处于临时封禁状态", "data": {"ip": client_ip}}, ensure_ascii=False
                ).encode("utf-8"),
            )

        # 4. 地理位置封禁检查（在黑白名单之后）
        geo_info = self.geo_lookup.lookup(client_ip)
        if geo_info is not None:
            request.source_country = geo_info.country_code
            request.source_country_name = geo_info.country_name
            request.source_province = geo_info.province
            matched_rules = self._matched_geo_rules(request, geo_info.country_code)

            if matched_rules:
                has_allow = any(item["action"] == "allow" for item in matched_rules)
                has_block = any(item["action"] == "block" for item in matched_rules)
                has_log = any(item["action"] == "log" for item in matched_rules)

                if has_allow:
                    return None

                if has_block:
                    request.action = "block"
                    request.attack_type = "geo_block"
                    return ResponseContext(
                        status=403,
                        headers={"Content-Type": "application/json; charset=utf-8"},
                        body=json.dumps(
                            {
                                "code": 40304,
                                "message": "当前地区访问受限",
                                "data": {
                                    "ip": client_ip,
                                    "country_code": geo_info.country_code,
                                    "country_name": geo_info.country_name,
                                },
                            },
                            ensure_ascii=False,
                        ).encode("utf-8"),
                    )

                if has_log and request.action == "pending":
                    request.action = "log"
                    request.attack_type = "geo_log"

            if self._has_allow_scope(request):
                request.action = "block"
                request.attack_type = "geo_allowlist_miss"
                return ResponseContext(
                    status=403,
                    headers={"Content-Type": "application/json; charset=utf-8"},
                    body=json.dumps(
                        {
                            "code": 40305,
                            "message": "当前地区不在允许列表",
                            "data": {
                                "ip": client_ip,
                                "country_code": geo_info.country_code,
                                "country_name": geo_info.country_name,
                            },
                        },
                        ensure_ascii=False,
                    ).encode("utf-8"),
                )

        return None

    async def process_response(self, request: RequestContext, response: ResponseContext) -> ResponseContext:
        return response
