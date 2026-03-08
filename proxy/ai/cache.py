# 文件路径: proxy/ai/cache.py
import hashlib
import json
import re
from urllib.parse import parse_qs, urlparse

import redis.asyncio as redis

from ai.models.base import AIAnalysisResult


class AIResultCache:
    """AI结果缓存"""

    def __init__(self, redis_client: redis.Redis):
        self.redis_client = redis_client

    @staticmethod
    def _extract_body_feature(body: str) -> str:
        if not body:
            return ""

        text = body.strip()
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                # 包含 key 和 value，确保不同值生成不同缓存
                items = sorted(obj.items(), key=lambda x: x[0])
                content = ";".join(f"{k}={v}" for k, v in items)
                return f"json:{content}"
            if isinstance(obj, list) and obj and isinstance(obj[0], dict):
                keys = sorted({key for item in obj if isinstance(item, dict) for key in item.keys()})
                return f"json_list:{','.join(keys)}:len={len(obj)}"
            return f"json:{type(obj).__name__}:{text[:512]}"
        except Exception:
            pass

        parsed = parse_qs(text, keep_blank_values=True)
        if parsed:
            # 包含完整的 key=value
            items = sorted(parsed.items())
            content = "&".join(f"{k}={'|'.join(v)}" for k, v in items)
            return f"form:{content}"

        return f"raw:{text[:512]}"

    @classmethod
    def generate_cache_key(cls, method: str, url: str, body: str) -> str:
        parsed = urlparse(url)
        url_path = parsed.path or "/"
        url_pattern = re.sub(r"/\d+", "/{id}", url_path)

        # 包含完整的 query string（参数名+值），不同参数值产生不同缓存 key
        query_map = parse_qs(parsed.query, keep_blank_values=True)
        query_items = sorted(query_map.items())
        query_feature = "&".join(f"{k}={'|'.join(v)}" for k, v in query_items)
        body_feature = cls._extract_body_feature(body)

        raw = f"{method.upper()}:{url_pattern}:{query_feature}:{body_feature}"
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        return f"ai_cache:{digest}"

    async def get(self, key: str) -> AIAnalysisResult | None:
        raw = await self.redis_client.get(key)
        if not raw:
            await self.redis_client.incr("ai_cache:miss_count")
            return None

        await self.redis_client.incr("ai_cache:hit_count")
        try:
            data = json.loads(raw)
            return AIAnalysisResult(**data)
        except Exception:
            return None

    async def set(self, key: str, result: AIAnalysisResult, ttl: int) -> None:
        await self.redis_client.setex(key, ttl, json.dumps(result.__dict__, ensure_ascii=False))
