# 文件路径: proxy/middleware/__init__.py
from typing import Optional

from models import RequestContext, ResponseContext


class BaseMiddleware:
    async def process_request(self, request: RequestContext) -> Optional[ResponseContext]:
        """处理请求，返回None表示继续，返回Response表示直接响应"""
        return None

    async def process_response(self, request: RequestContext, response: ResponseContext) -> ResponseContext:
        """处理响应"""
        return response
