# 文件路径: backend/tasks/blacklist_expire.py
import asyncio
import logging

from redis.asyncio import Redis

from database import AsyncSessionLocal
from services.ip_list_service import cleanup_expired_blacklist

logger = logging.getLogger(__name__)


async def blacklist_expire_job(redis_client: Redis | None = None) -> None:
    while True:
        try:
            async with AsyncSessionLocal() as session:
                deleted = await cleanup_expired_blacklist(session, redis_client)
                if deleted > 0:
                    logger.info("黑名单过期清理完成，删除 %s 条记录", deleted)
        except Exception as exc:
            logger.exception("黑名单过期清理任务异常: %s", exc)
        await asyncio.sleep(60)
