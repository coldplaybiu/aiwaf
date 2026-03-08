# 文件路径: proxy/middleware/ai_engine.py
import logging

import asyncpg
import redis.asyncio as redis

from ai.health_checker import AIHealthChecker
from ai.prompt_builder import PromptBuilder
from ai.router import AIRouter, AllModelsUnavailable
from middleware import BaseMiddleware
from models import RequestContext, ResponseContext

logger = logging.getLogger("ai_waf_proxy.middleware.ai")

DEFAULT_SYSTEM_PROMPT = (
    "You are a WAF security engine. Analyze HTTP requests for attacks. "
    "Security-first: when uncertain, lean toward blocking. "
    "Output ONLY valid JSON, no explanation. "
    "The 'reason' field MUST be in Chinese."
)


class AIDetectionMiddleware(BaseMiddleware):
    """AI检测中间件"""

    def __init__(self, db_pool: asyncpg.Pool, redis_url: str):
        self.redis_client = redis.from_url(redis_url, decode_responses=True)
        self.ai_router = AIRouter(db_pool=db_pool, redis_client=self.redis_client)
        self.prompt_builder = PromptBuilder(db_pool=db_pool, redis_client=self.redis_client)
        self.health_checker = AIHealthChecker(self.ai_router)

    async def startup(self) -> None:
        await self.health_checker.startup()

    async def shutdown(self) -> None:
        await self.health_checker.shutdown()
        await self.ai_router.close()
        await self.redis_client.close()

    async def process_request(self, request: RequestContext) -> ResponseContext | None:
        if request.action in {"block", "captcha"}:
            return None

        if request.action == "allow":
            return None

        need_ai = await self.ai_router.should_analyze(request)
        if not need_ai:
            return None

        prompt_result = await self.prompt_builder.build(request)
        try:
            result = await self.ai_router.analyze(
                request=request,
                prompt=prompt_result.prompt,
                default_system_prompt=DEFAULT_SYSTEM_PROMPT,
            )
        except AllModelsUnavailable:
            logger.warning("所有AI模型不可用，降级为规则引擎结果 request_id=%s", request.request_id)
            request.ai_result = {"degraded": True, "reason": "all_models_unavailable"}
            return None
        except Exception as exc:
            logger.error("AI检测失败，降级为规则引擎结果 request_id=%s error=%s", request.request_id, exc)
            request.ai_result = {"degraded": True, "reason": str(exc)}
            return None

        threshold = await self.ai_router.get_confidence_threshold()

        request.ai_result = {
            "is_malicious": result.is_malicious,
            "threat_type": result.threat_type,
            "confidence": result.confidence,
            "reason": result.reason,
            "suggested_action": result.suggested_action,
            "model_name": result.model_name,
            "model_id": result.model_id,
            "response_time_ms": result.response_time_ms,
            "raw_response": result.raw_response,
            "prompt_sent": result.prompt_sent,
            "cache_hit": result.cache_hit,
        }

        if result.is_malicious and result.confidence >= threshold:
            request.action = "block"
            request.attack_type = result.threat_type
            if request.rule_result == "clean":
                request.rule_result = "malicious"
        elif result.is_malicious and result.confidence < threshold:
            request.action = "log"
            request.attack_type = result.threat_type
            if request.rule_result == "clean":
                request.rule_result = "suspicious"

        return None

    async def process_response(self, request: RequestContext, response: ResponseContext) -> ResponseContext:
        return response
