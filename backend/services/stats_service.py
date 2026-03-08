# 文件路径: backend/services/stats_service.py
import json
from datetime import datetime, timedelta

import psutil
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def _today_key() -> str:
    return datetime.now().strftime('%Y%m%d')


async def get_dashboard_overview(db: AsyncSession, redis_client: Redis | None) -> dict:
    cache_key = f"stats:dashboard:{_today_key()}"
    if redis_client is not None:
      cached = await redis_client.get(cache_key)
      if cached:
          return json.loads(cached)

    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - timedelta(days=1)

    result = await db.execute(
        text(
            """
            SELECT
              (SELECT COUNT(1) FROM access_logs WHERE created_at >= :today_start) AS today_requests,
              (SELECT COUNT(1) FROM attack_logs WHERE created_at >= :today_start AND action='block') AS today_blocked,
              (SELECT COUNT(1) FROM access_logs WHERE created_at >= :today_start) -
              (SELECT COUNT(1) FROM attack_logs WHERE created_at >= :today_start AND action='block') AS today_allowed,
              (SELECT COUNT(1) FROM attack_logs WHERE created_at >= :today_start AND ai_model IS NOT NULL) AS today_ai_calls,
              (SELECT COUNT(1) FROM access_logs WHERE created_at >= :yesterday_start AND created_at < :today_start) AS y_requests,
              (SELECT COUNT(1) FROM attack_logs WHERE created_at >= :yesterday_start AND created_at < :today_start AND action='block') AS y_blocked
            """
        ),
        {"today_start": today_start, "yesterday_start": yesterday_start},
    )
    row = result.first()

    today_requests = int(row.today_requests or 0)
    today_blocked = int(row.today_blocked or 0)
    today_allowed = int(row.today_allowed or 0)
    today_ai_calls = int(row.today_ai_calls or 0)
    y_requests = int(row.y_requests or 0)
    y_blocked = int(row.y_blocked or 0)

    def pct(curr: int, prev: int) -> float:
        if prev <= 0:
            return 100.0 if curr > 0 else 0.0
        return round((curr - prev) * 100 / prev, 2)

    data = {
        "today_requests": today_requests,
        "today_blocked": today_blocked,
        "today_allowed": today_allowed,
        "today_ai_calls": today_ai_calls,
        "block_rate": round(today_blocked * 100 / today_requests, 2) if today_requests else 0.0,
        "change_requests": pct(today_requests, y_requests),
        "change_blocked": pct(today_blocked, y_blocked),
    }

    if redis_client is not None:
        await redis_client.setex(cache_key, 60, json.dumps(data, ensure_ascii=False))
    return data


async def get_dashboard_trends(db: AsyncSession, trend_type: str, trend_range: str) -> dict:
    now = datetime.now()
    if trend_range == '24h':
        start = now - timedelta(hours=23)
        points = [start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=i) for i in range(24)]
        fmt = '%Y-%m-%d %H:00:00'
        group_expr = "to_char(date_trunc('hour', created_at), 'YYYY-MM-DD HH24:00:00')"
    elif trend_range == '7d':
        start = now - timedelta(days=6)
        points = [start.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=i) for i in range(7)]
        fmt = '%Y-%m-%d 00:00:00'
        group_expr = "to_char(date_trunc('day', created_at), 'YYYY-MM-DD 00:00:00')"
    else:
        start = now - timedelta(days=29)
        points = [start.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=i) for i in range(30)]
        fmt = '%Y-%m-%d 00:00:00'
        group_expr = "to_char(date_trunc('day', created_at), 'YYYY-MM-DD 00:00:00')"

    if trend_type == 'attack':
        result = await db.execute(
            text(
                f"""
                SELECT {group_expr} AS ts, COUNT(1) AS cnt
                FROM attack_logs
                WHERE created_at >= :start
                GROUP BY ts
                ORDER BY ts ASC
                """
            ),
            {"start": start},
        )
        mapping = {row.ts: int(row.cnt) for row in result}
        x_data = [p.strftime(fmt) for p in points]
        y_data = [mapping.get(x, 0) for x in x_data]
        return {"x_data": x_data, "series": [{"name": "攻击请求", "data": y_data}]}

    req_result = await db.execute(
        text(
            f"""
            SELECT {group_expr} AS ts, COUNT(1) AS cnt
            FROM access_logs
            WHERE created_at >= :start
            GROUP BY ts
            ORDER BY ts ASC
            """
        ),
        {"start": start},
    )
    attack_result = await db.execute(
        text(
            f"""
            SELECT {group_expr} AS ts, COUNT(1) AS cnt
            FROM attack_logs
            WHERE created_at >= :start
            GROUP BY ts
            ORDER BY ts ASC
            """
        ),
        {"start": start},
    )
    req_map = {row.ts: int(row.cnt) for row in req_result}
    atk_map = {row.ts: int(row.cnt) for row in attack_result}
    x_data = [p.strftime(fmt) for p in points]
    return {
        "x_data": x_data,
        "series": [
            {"name": "总请求", "data": [req_map.get(x, 0) for x in x_data]},
            {"name": "攻击请求", "data": [atk_map.get(x, 0) for x in x_data]},
        ],
    }


async def get_top_ips(db: AsyncSession) -> list[dict]:
    result = await db.execute(
        text(
            """
            SELECT source_ip, COUNT(1) AS cnt, MAX(created_at) AS last_at,
                   MAX(source_country_name) AS country_name, MAX(source_province) AS province
            FROM attack_logs
            GROUP BY source_ip
            ORDER BY cnt DESC
            LIMIT 10
            """
        )
    )
    rows = result.fetchall()

    blocked_ips_result = await db.execute(text("SELECT ip_cidr FROM ip_blacklist"))
    blocked = {str(row[0]) for row in blocked_ips_result.fetchall()}

    return [
        {
            "ip": str(row.source_ip) if row.source_ip else None,
            "country": row.country_name or "未知",
            "province": row.province or "",
            "count": int(row.cnt),
            "last_attack_time": row.last_at,
            "is_blocked": str(row.source_ip) in blocked if row.source_ip else False,
        }
        for row in rows
    ]


async def get_top_urls(db: AsyncSession) -> list[dict]:
    result = await db.execute(
        text(
            """
            SELECT path, COUNT(1) AS cnt, MAX(attack_type) AS attack_type
            FROM attack_logs
            GROUP BY path
            ORDER BY cnt DESC
            LIMIT 10
            """
        )
    )
    return [{"url": row.path, "count": int(row.cnt), "attack_type": row.attack_type} for row in result.fetchall()]


async def get_attack_type_distribution(db: AsyncSession) -> list[dict]:
    result = await db.execute(
        text(
            """
            SELECT COALESCE(attack_type, 'unknown') AS attack_type, COUNT(1) AS cnt
            FROM attack_logs
            GROUP BY COALESCE(attack_type, 'unknown')
            ORDER BY cnt DESC
            """
        )
    )
    rows = result.fetchall()
    total = sum(int(row.cnt) for row in rows) or 1
    return [{"name": row.attack_type, "value": int(row.cnt), "ratio": round(int(row.cnt) * 100 / total, 2)} for row in rows]


def get_system_info() -> dict:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage('/')
    boot = datetime.fromtimestamp(psutil.boot_time())
    uptime = datetime.now() - boot
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "memory": {"used": vm.used, "total": vm.total, "percent": vm.percent},
        "disk": {"used": disk.used, "total": disk.total, "percent": disk.percent},
        "uptime_seconds": int(uptime.total_seconds()),
    }


async def get_ai_overview(db: AsyncSession) -> dict:
    model_count_result = await db.execute(text("SELECT COUNT(1) FROM ai_models"))
    online_count_result = await db.execute(text("SELECT COUNT(1) FROM ai_models WHERE enabled = true"))
    today_ai_calls_result = await db.execute(
        text("SELECT COUNT(1) FROM attack_logs WHERE ai_model IS NOT NULL AND created_at >= date_trunc('day', NOW())")
    )
    today_ai_detected_result = await db.execute(
        text("SELECT COUNT(1) FROM attack_logs WHERE ai_model IS NOT NULL AND action='block' AND created_at >= date_trunc('day', NOW())")
    )

    return {
        "model_total": int(model_count_result.scalar_one() or 0),
        "online_model_total": int(online_count_result.scalar_one() or 0),
        "today_ai_calls": int(today_ai_calls_result.scalar_one() or 0),
        "today_ai_detected": int(today_ai_detected_result.scalar_one() or 0),
        "cache_hit_rate": 0.0,
    }


async def get_province_distribution(db: AsyncSession) -> list[dict]:
    result = await db.execute(
        text(
            """
            SELECT source_province, COUNT(1) AS cnt
            FROM attack_logs
            WHERE source_province IS NOT NULL AND source_province != ''
            GROUP BY source_province
            ORDER BY cnt DESC
            """
        )
    )
    return [{"name": row.source_province, "value": int(row.cnt)} for row in result.fetchall()]
