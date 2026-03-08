import asyncio
import logging
from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import text

from config import get_settings
from database import AsyncSessionLocal
from services.notification_service import NotificationService

logger = logging.getLogger(__name__)
settings = get_settings()


async def _check_rule(session, rule: dict) -> tuple[bool, str]:
    event_type = str(rule["event_type"])
    threshold = int(rule["threshold_count"] or 1)
    window_seconds = int(rule["window_seconds"] or 300)
    window_start = datetime.now() - timedelta(seconds=window_seconds)

    if event_type == "high_freq_attack":
        row = (
            await session.execute(
                text(
                    """
                    SELECT source_ip::text, COUNT(1) AS cnt
                    FROM attack_logs
                    WHERE action = 'block' AND created_at >= :window_start
                    GROUP BY source_ip
                    ORDER BY cnt DESC
                    LIMIT 1
                    """
                ),
                {"window_start": window_start},
            )
        ).first()
        if row and int(row[1]) >= threshold:
            return True, f"IP {row[0]} 在 {window_seconds} 秒内触发拦截 {int(row[1])} 次"
        return False, ""

    if event_type == "all_models_offline":
        enabled_models = int((await session.execute(text("SELECT COUNT(1) FROM ai_models WHERE enabled = true"))).scalar() or 0)
        if enabled_models == 0:
            return True, "当前无可用AI模型"
        active_models = int(
            (
                await session.execute(
                    text(
                        """
                        SELECT COUNT(DISTINCT ai_model)
                        FROM attack_logs
                        WHERE ai_model IS NOT NULL
                          AND created_at >= :window_start
                        """
                    ),
                    {"window_start": window_start},
                )
            ).scalar()
            or 0
        )
        if active_models == 0:
            return True, f"最近 {window_seconds} 秒内无AI模型可用"
        return False, ""

    if event_type == "ai_model_offline":
        rows = (
            await session.execute(
                text(
                    """
                    SELECT m.name
                    FROM ai_models m
                    WHERE m.enabled = true
                      AND NOT EXISTS (
                          SELECT 1 FROM attack_logs l
                          WHERE l.ai_model = m.name
                            AND l.created_at >= :window_start
                      )
                    LIMIT 1
                    """
                ),
                {"window_start": window_start},
            )
        ).first()
        if rows:
            return True, f"模型 {rows[0]} 最近 {window_seconds} 秒无可用记录"
        return False, ""

    if event_type == "backend_down":
        fail_count = int(
            (
                await session.execute(
                    text("SELECT setting_value FROM system_settings WHERE setting_key = 'backend_health_fail_count'")
                )
            ).scalar()
            or 0
        )
        if fail_count >= 3:
            return True, f"后端健康检查连续失败 {fail_count} 次"
        return False, ""

    if event_type == "abnormal_traffic":
        current = int(
            (
                await session.execute(
                    text("SELECT COUNT(1) FROM access_logs WHERE created_at >= :window_start"),
                    {"window_start": window_start},
                )
            ).scalar()
            or 0
        )
        baseline_start = window_start - timedelta(seconds=window_seconds * 6)
        baseline = int(
            (
                await session.execute(
                    text("SELECT COUNT(1) FROM access_logs WHERE created_at >= :baseline_start AND created_at < :window_start"),
                    {"baseline_start": baseline_start, "window_start": window_start},
                )
            ).scalar()
            or 0
        )
        avg = baseline / 6 if baseline > 0 else 0
        if avg > 0 and current >= int(avg * threshold):
            return True, f"当前请求量 {current}，超过基线 {avg:.2f} 的 {threshold} 倍"
        return False, ""

    return False, ""


async def _run_once() -> None:
    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    async with AsyncSessionLocal() as session:
        service = NotificationService(session, redis_client)

        rows = (
            await session.execute(
                text(
                    """
                    SELECT id, name, event_type, threshold_count, window_seconds, cooldown_seconds, channel_ids
                    FROM alert_rules
                    WHERE enabled = true AND event_type != 'daily_report'
                    """
                )
            )
        ).mappings().all()

        for row in rows:
            triggered, detail = await _check_rule(session, row)
            if not triggered:
                continue

            payload = {
                "title": f"AI-WAF 告警：{row['name']}",
                "event_type": row["event_type"],
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "detail": detail,
            }
            result = await service.send_alert(
                rule_id=int(row["id"]),
                channel_ids=list(row["channel_ids"] or []),
                payload=payload,
                cooldown_seconds=int(row["cooldown_seconds"] or 300),
            )
            if result.get("sent", 0) > 0:
                await session.execute(text("UPDATE alert_rules SET last_triggered_at = NOW() WHERE id = :id"), {"id": int(row["id"])})

        await session.commit()
    await redis_client.close()


async def alert_monitor_job() -> None:
    while True:
        try:
            await _run_once()
        except Exception as exc:
            logger.exception("告警监控任务异常: %s", exc)
        await asyncio.sleep(60)
