# 文件路径: backend/tasks/log_cleanup.py
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from database import AsyncSessionLocal

logger = logging.getLogger(__name__)


async def _cleanup_once() -> None:
    async with AsyncSessionLocal() as session:
        retention_row = await session.execute(
            text("SELECT setting_value FROM system_settings WHERE setting_key='log_retention_days'")
        )
        row = retention_row.first()
        retention_days = int(row[0]) if row else 90

        deadline = datetime.now(timezone.utc) - timedelta(days=retention_days)
        attack_res = await session.execute(text("DELETE FROM attack_logs WHERE created_at < :deadline"), {"deadline": deadline})
        access_res = await session.execute(text("DELETE FROM access_logs WHERE created_at < :deadline"), {"deadline": deadline})
        await session.commit()

        logger.info(
            "日志清理完成: attack_logs=%s, access_logs=%s, retention_days=%s",
            attack_res.rowcount or 0,
            access_res.rowcount or 0,
            retention_days,
        )


async def log_cleanup_job() -> None:
    while True:
        now = datetime.now()
        next_run = now.replace(hour=2, minute=0, second=0, microsecond=0)
        if next_run <= now:
            next_run = next_run + timedelta(days=1)
        await asyncio.sleep((next_run - now).total_seconds())

        try:
            await _cleanup_once()
        except Exception as exc:
            logger.exception("日志清理任务异常: %s", exc)
