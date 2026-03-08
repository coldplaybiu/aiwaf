import asyncio
import json
import logging
from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import text

from config import get_settings
from database import AsyncSessionLocal
from services.notification_service import NotificationService

logger = logging.getLogger(__name__)
settings = get_settings()


async def _build_report_payload() -> dict:
    start = (datetime.now() - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)

    async with AsyncSessionLocal() as session:
        total_requests = int(
            (
                await session.execute(
                    text("SELECT COUNT(1) FROM access_logs WHERE created_at >= :start AND created_at < :end"),
                    {"start": start, "end": end},
                )
            ).scalar()
            or 0
        )
        blocked_requests = int(
            (
                await session.execute(
                    text("SELECT COUNT(1) FROM attack_logs WHERE action='block' AND created_at >= :start AND created_at < :end"),
                    {"start": start, "end": end},
                )
            ).scalar()
            or 0
        )
        allow_requests = max(total_requests - blocked_requests, 0)
        block_rate = round((blocked_requests / total_requests * 100), 2) if total_requests > 0 else 0.0

        attack_types = (
            await session.execute(
                text(
                    """
                    SELECT COALESCE(attack_type, 'unknown') AS attack_type, COUNT(1) AS cnt
                    FROM attack_logs
                    WHERE created_at >= :start AND created_at < :end
                    GROUP BY attack_type
                    ORDER BY cnt DESC
                    """
                ),
                {"start": start, "end": end},
            )
        ).all()
        top_ips = (
            await session.execute(
                text(
                    """
                    SELECT source_ip::text AS source_ip, COUNT(1) AS cnt
                    FROM attack_logs
                    WHERE created_at >= :start AND created_at < :end
                    GROUP BY source_ip
                    ORDER BY cnt DESC
                    LIMIT 5
                    """
                ),
                {"start": start, "end": end},
            )
        ).all()
        top_urls = (
            await session.execute(
                text(
                    """
                    SELECT path, COUNT(1) AS cnt
                    FROM attack_logs
                    WHERE created_at >= :start AND created_at < :end
                    GROUP BY path
                    ORDER BY cnt DESC
                    LIMIT 5
                    """
                ),
                {"start": start, "end": end},
            )
        ).all()
        ai_usage = (
            await session.execute(
                text(
                    """
                    SELECT COUNT(1) FROM attack_logs
                    WHERE detection_method IN ('ai', 'both')
                      AND created_at >= :start AND created_at < :end
                    """
                ),
                {"start": start, "end": end},
            )
        ).scalar()

    detail = {
        "period": f"{start.date()}",
        "total_requests": total_requests,
        "blocked_requests": blocked_requests,
        "allowed_requests": allow_requests,
        "block_rate": block_rate,
        "attack_types": [{"name": row[0], "count": int(row[1])} for row in attack_types],
        "top_ips": [{"ip": row[0], "count": int(row[1])} for row in top_ips],
        "top_urls": [{"path": row[0], "count": int(row[1])} for row in top_urls],
        "ai_calls": int(ai_usage or 0),
    }

    return {
        "title": "AI-WAF 每日安全报告",
        "event_type": "daily_report",
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "detail": json.dumps(detail, ensure_ascii=False),
    }


async def _run_once() -> None:
    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    async with AsyncSessionLocal() as session:
        service = NotificationService(session, redis_client)
        payload = await _build_report_payload()

        rows = (
            await session.execute(
                text(
                    """
                    SELECT id, channel_ids, cooldown_seconds
                    FROM alert_rules
                    WHERE enabled = true AND event_type = 'daily_report'
                    """
                )
            )
        ).all()

        if rows:
            for row in rows:
                await service.send_alert(
                    rule_id=int(row[0]),
                    channel_ids=list(row[1] or []),
                    payload=payload,
                    cooldown_seconds=int(row[2] or 300),
                )
                rule = (await session.execute(text("SELECT id FROM alert_rules WHERE id = :id"), {"id": int(row[0])})).first()
                if rule is not None:
                    await session.execute(
                        text("UPDATE alert_rules SET last_triggered_at = NOW() WHERE id = :id"),
                        {"id": int(row[0])},
                    )
        else:
            channels = await service.get_enabled_channels()
            if channels:
                await service.send_alert(0, [c.id for c in channels], payload, cooldown_seconds=0)

        await session.commit()
    await redis_client.close()


async def daily_report_job() -> None:
    while True:
        now = datetime.now()
        next_run = now.replace(hour=9, minute=0, second=0, microsecond=0)
        if next_run <= now:
            next_run = next_run + timedelta(days=1)
        await asyncio.sleep((next_run - now).total_seconds())

        try:
            await _run_once()
        except Exception as exc:
            logger.exception("每日安全报告任务异常: %s", exc)
