# 文件路径: backend/api/analytics.py
import csv
import io
import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.user import User

router = APIRouter(prefix='/api/analytics', tags=['analytics'])


def success_response(data: dict | list | None = None, message: str = 'success', code: int = 0) -> dict:
    return {'code': code, 'message': message, 'data': data if data is not None else {}, 'timestamp': datetime.now().isoformat()}


class ExportRequest(BaseModel):
    format: str = 'csv'


@router.get('/overview')
async def analytics_overview(
    days: int = Query(default=7, ge=1, le=365),
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    start = datetime.now() - timedelta(days=days)
    result = await db.execute(
        text(
            """
            SELECT
              (SELECT COUNT(1) FROM access_logs WHERE created_at >= :start) AS total_requests,
              (SELECT COUNT(1) FROM attack_logs WHERE created_at >= :start AND action='block') AS total_blocked,
              (SELECT COUNT(1) FROM access_logs WHERE created_at >= :start) -
              (SELECT COUNT(1) FROM attack_logs WHERE created_at >= :start AND action='block') AS total_allowed,
              (SELECT COUNT(1) FROM attack_logs WHERE created_at >= :start AND ai_model IS NOT NULL) AS total_ai
            """
        ),
        {'start': start},
    )
    row = result.first()
    total_requests = int(row.total_requests or 0)
    total_blocked = int(row.total_blocked or 0)
    return success_response(
        {
            'total_requests': total_requests,
            'total_blocked': total_blocked,
            'total_allowed': int(row.total_allowed or 0),
            'total_ai': int(row.total_ai or 0),
            'block_rate': round(total_blocked * 100 / total_requests, 2) if total_requests else 0,
        }
    )


@router.get('/attack-trends')
async def analytics_attack_trends(
    days: int = Query(default=7, ge=1, le=365),
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    start = datetime.now() - timedelta(days=days - 1)
    result = await db.execute(
        text(
            """
            SELECT to_char(date_trunc('day', created_at), 'YYYY-MM-DD') AS d, COUNT(1) AS cnt
            FROM attack_logs
            WHERE created_at >= :start
            GROUP BY d
            ORDER BY d ASC
            """
        ),
        {'start': start},
    )
    rows = result.fetchall()
    return success_response({'x_data': [row.d for row in rows], 'y_data': [int(row.cnt) for row in rows]})


@router.get('/rule-hits')
async def analytics_rule_hits(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        text(
            """
            SELECT name AS rule_name, hit_count, severity
            FROM rules
            ORDER BY hit_count DESC NULLS LAST
            LIMIT 20
            """
        )
    )
    return success_response([{'rule_name': row.rule_name, 'hit_count': int(row.hit_count or 0), 'severity': row.severity} for row in result.fetchall()])


@router.get('/ai-stats')
async def analytics_ai_stats(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        text(
            """
            SELECT ai_model AS model_name,
                   COUNT(1) AS call_count,
                   AVG(latency_ms) AS avg_latency,
                   SUM(CASE WHEN action='block' THEN 1 ELSE 0 END) AS detected_count
            FROM attack_logs
            WHERE ai_model IS NOT NULL
            GROUP BY ai_model
            ORDER BY call_count DESC
            """
        )
    )
    rows = result.fetchall()
    data = []
    for row in rows:
        calls = int(row.call_count or 0)
        detected = int(row.detected_count or 0)
        data.append(
            {
                'model_name': row.model_name,
                'call_count': calls,
                'avg_latency': round(float(row.avg_latency or 0), 2),
                'detect_rate': round(detected * 100 / calls, 2) if calls else 0,
                'error_rate': 0.0,
                'cache_hit_rate': 0.0,
            }
        )
    return success_response(data)


@router.get('/geo-distribution')
async def analytics_geo_distribution(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        text(
            """
            SELECT COALESCE(country_code, 'UN') AS country, COUNT(1) AS cnt
            FROM attack_logs
            GROUP BY COALESCE(country_code, 'UN')
            ORDER BY cnt DESC
            """
        )
    )
    return success_response([{'country': row.country, 'count': int(row.cnt)} for row in result.fetchall()])


@router.post('/export')
async def analytics_export(
    payload: ExportRequest,
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
):
    overview = (await analytics_overview(7, _=None, db=db))['data']
    if payload.format == 'json':
        content = json.dumps(overview, ensure_ascii=False, indent=2)
        return StreamingResponse(iter([content]), media_type='application/json', headers={'Content-Disposition': 'attachment; filename=analytics_report.json'})

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['metric', 'value'])
    for k, v in overview.items():
        writer.writerow([k, v])
    return StreamingResponse(iter([output.getvalue()]), media_type='text/csv', headers={'Content-Disposition': 'attachment; filename=analytics_report.csv'})
