# 文件路径: backend/api/rate_limit.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.rate_limit import RateLimitRule
from models.user import User
from schemas.rate_limit import RateLimitRuleCreate, RateLimitRuleUpdate
from services.ip_list_service import publish_reload

router = APIRouter(prefix="/api/rate-limit", tags=["rate-limit"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


def _normalize_methods(methods: list[str] | None) -> list[str]:
    if not methods:
        return ["ALL"]
    values = [item.upper() for item in methods if str(item).strip()]
    if "ALL" in values:
        return ["ALL"]
    return sorted(list(set(values)))


@router.get("/rules")
async def list_rules(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (await db.execute(select(RateLimitRule).order_by(RateLimitRule.id.desc()))).scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": row.id,
                    "name": row.name,
                    "path_pattern": row.path_pattern,
                    "http_methods": row.http_methods,
                    "time_window": row.time_window,
                    "max_requests": row.max_requests,
                    "action": row.action,
                    "delay_seconds": row.delay_seconds,
                    "ban_duration": row.ban_duration,
                    "site_id": row.site_id,
                    "enabled": row.enabled,
                    "created_at": row.created_at,
                    "updated_at": row.updated_at,
                }
                for row in rows
            ],
            "total": len(rows),
        }
    )


@router.post("/rules")
async def create_rule(
    payload: RateLimitRuleCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rule = RateLimitRule(
        name=payload.name,
        path_pattern=payload.path_pattern,
        http_methods=_normalize_methods(payload.http_methods),
        time_window=payload.time_window,
        max_requests=payload.max_requests,
        action=payload.action,
        delay_seconds=payload.delay_seconds,
        ban_duration=payload.ban_duration,
        site_id=payload.site_id,
        enabled=payload.enabled,
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    await publish_reload(getattr(request.app.state, "redis", None), config_type="rate_limit")
    return success_response({"id": rule.id}, "频率限制规则创建成功")


@router.put("/rules/{rule_id}")
async def update_rule(
    rule_id: int,
    payload: RateLimitRuleUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(RateLimitRule).where(RateLimitRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40295, "message": "频率限制规则不存在"})

    data = payload.model_dump(exclude_unset=True)
    for field in ["name", "path_pattern", "time_window", "max_requests", "action", "delay_seconds", "ban_duration", "site_id", "enabled"]:
        if field in data:
            setattr(row, field, data[field])

    if "http_methods" in data:
        row.http_methods = _normalize_methods(data["http_methods"])

    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="rate_limit")
    return success_response({"id": row.id}, "频率限制规则更新成功")


@router.delete("/rules/{rule_id}")
async def delete_rule(
    rule_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(RateLimitRule).where(RateLimitRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40295, "message": "频率限制规则不存在"})

    await db.delete(row)
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="rate_limit")
    return success_response(message="频率限制规则删除成功")


@router.put("/rules/{rule_id}/status")
async def update_rule_status(
    rule_id: int,
    enabled: bool,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(RateLimitRule).where(RateLimitRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40295, "message": "频率限制规则不存在"})

    row.enabled = enabled
    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="rate_limit")
    return success_response({"id": row.id, "enabled": row.enabled}, "规则状态更新成功")
