# 文件路径: proxy/ai/health_checker.py
import asyncio
from datetime import datetime

from ai.router import AIRouter


class AIHealthChecker:
    """AI模型健康检查任务"""

    def __init__(self, ai_router: AIRouter):
        self.ai_router = ai_router
        self._task: asyncio.Task | None = None

    async def startup(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def shutdown(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while True:
            interval = await self.ai_router.get_health_interval()
            await self.run_once()
            await asyncio.sleep(max(5, interval))

    async def run_once(self) -> None:
        models = await self.ai_router.get_enabled_models()
        for model in models:
            model_id = int(model["id"])
            ok = await self.ai_router.health_check_model(model)
            status = "online" if ok else "offline"

            queue_len = self.ai_router.queue_lengths.get(model_id, 0)
            if queue_len >= int(model["max_concurrency"]):
                status = "busy"

            avg_ms = self.ai_router.get_avg_response_ms(model_id)
            error_count = await self.ai_router.get_error_count(model_id)
            if not ok and error_count >= 3:
                status = "offline"

            await self.ai_router.redis_client.hset(
                f"ai_model_status:{model_id}",
                mapping={
                    "status": status,
                    "queue_length": queue_len,
                    "avg_response_ms": avg_ms,
                    "last_check": datetime.now().isoformat(),
                    "error_count": error_count,
                },
            )
