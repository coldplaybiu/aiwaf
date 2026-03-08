import re

import asyncpg

from middleware import BaseMiddleware
from models import RequestContext, ResponseContext


class URLWhitelistMiddleware(BaseMiddleware):
    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self.db_pool = db_pool
        self.url_whitelist: list[dict] = []

    async def startup(self) -> None:
        await self.reload_cache()

    async def shutdown(self) -> None:
        return

    async def reload_cache(self) -> None:
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, path_pattern,
                       COALESCE(match_type, 'exact') AS match_type,
                       site_id,
                       COALESCE(enabled, true) AS enabled
                FROM url_whitelist
                WHERE COALESCE(enabled, true) = true
                """
            )

        result: list[dict] = []
        for row in rows:
            pattern = row["path_pattern"]
            match_type = row["match_type"]
            item = {
                "id": row["id"],
                "path_pattern": pattern,
                "match_type": match_type,
                "site_id": row["site_id"],
            }
            if match_type == "regex":
                try:
                    item["compiled"] = re.compile(pattern)
                except re.error:
                    continue
            result.append(item)

        self.url_whitelist = result

    def _match_url_whitelist(self, request: RequestContext) -> bool:
        for item in self.url_whitelist:
            site_id = item.get("site_id")
            if site_id and site_id != request.site.id:
                continue

            pattern = item["path_pattern"]
            match_type = item["match_type"]
            if match_type == "exact" and request.path == pattern:
                return True
            if match_type == "prefix" and request.path.startswith(pattern):
                return True
            if match_type == "regex" and item.get("compiled") and item["compiled"].search(request.path):
                return True
        return False

    async def process_request(self, request: RequestContext) -> ResponseContext | None:
        if self._match_url_whitelist(request):
            request.action = "allow"
            request.rule_result = "clean"
            request.ai_result = {"skipped": True, "reason": "url_whitelist"}
        return None

    async def process_response(self, request: RequestContext, response: ResponseContext) -> ResponseContext:
        return response
