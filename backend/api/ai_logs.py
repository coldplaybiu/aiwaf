# 文件路径: backend/api/ai_logs.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.attack_log import AttackLog
from models.user import User

router = APIRouter(prefix="/api/ai/logs", tags=["ai-logs"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


@router.get("")
async def list_ai_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    time_start: datetime | None = None,
    time_end: datetime | None = None,
    model_name: str | None = None,
    is_malicious: bool | None = None,
    confidence_min: float | None = Query(default=None, ge=0.0, le=1.0),
    confidence_max: float | None = Query(default=None, ge=0.0, le=1.0),
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conditions = [
        AttackLog.detection_method.in_(["ai", "both"]),
    ]

    if time_start:
        conditions.append(AttackLog.created_at >= time_start)
    if time_end:
        conditions.append(AttackLog.created_at <= time_end)
    if model_name:
        conditions.append(AttackLog.ai_model.ilike(f"%{model_name}%"))
    if confidence_min is not None:
        conditions.append(AttackLog.ai_score >= confidence_min)
    if confidence_max is not None:
        conditions.append(AttackLog.ai_score <= confidence_max)
    if is_malicious is not None:
        if is_malicious:
            conditions.append(or_(AttackLog.action == "block", AttackLog.attack_type.is_not(None)))
        else:
            conditions.append(and_(AttackLog.action != "block", AttackLog.attack_type.is_(None)))

    query = select(AttackLog).where(and_(*conditions))
    count_query = select(func.count()).select_from(AttackLog).where(and_(*conditions))

    query = query.order_by(AttackLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(query)).scalars().all()
    total = int((await db.execute(count_query)).scalar_one() or 0)

    return success_response(
        {
            "items": [
                {
                    "id": row.id,
                    "created_at": row.created_at,
                    "request_id": row.request_id,
                    "source_ip": str(row.source_ip) if row.source_ip else None,
                    "method": row.method,
                    "path": row.path,
                    "ai_model": row.ai_model,
                    "ai_score": row.ai_score,
                    "ai_response_ms": row.ai_response_ms,
                    "ai_cache_hit": row.ai_cache_hit,
                    "attack_type": row.attack_type,
                    "action": row.action,
                    "detection_method": row.detection_method,
                }
                for row in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.get("/{log_id}")
async def ai_log_detail(
    log_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(AttackLog).where(AttackLog.id == log_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40290, "message": "AI分析日志不存在"})

    if row.detection_method not in {"ai", "both"}:
        raise HTTPException(status_code=400, detail={"code": 40291, "message": "该日志不是AI分析记录"})

    return success_response(
        {
            "id": row.id,
            "request_id": row.request_id,
            "created_at": row.created_at,
            "source_ip": str(row.source_ip) if row.source_ip else None,
            "method": row.method,
            "host": row.host,
            "path": row.path,
            "query_string": row.query_string,
            "headers": row.headers,
            "request_body": row.request_body,
            "ai_model": row.ai_model,
            "ai_score": row.ai_score,
            "ai_response_ms": row.ai_response_ms,
            "ai_cache_hit": row.ai_cache_hit,
            "ai_prompt": row.ai_prompt,
            "ai_raw_response": row.ai_raw_response,
            "attack_type": row.attack_type,
            "action": row.action,
            "reason": row.reason,
            "status_code": row.status_code,
            "detection_method": row.detection_method,
        }
    )
