# 文件路径: backend/api/auto_ban.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.auto_ban_policy import AutoBanPolicy
from models.user import User
from schemas.auto_ban_policy import AutoBanPolicyCreate, AutoBanPolicyUpdate
from services.ip_list_service import publish_reload

router = APIRouter(prefix="/api/auto-ban", tags=["auto-ban"])


def success_response(data=None, message="success", code=0):
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


def _row_to_dict(r: AutoBanPolicy) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "description": r.description,
        "attack_types": r.attack_types,
        "threshold": r.threshold,
        "time_window": r.time_window,
        "ban_duration": r.ban_duration,
        "enabled": r.enabled,
        "priority": r.priority,
        "created_at": r.created_at,
        "updated_at": r.updated_at,
    }


@router.get("/policies")
async def list_policies(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            select(AutoBanPolicy).order_by(AutoBanPolicy.priority.asc(), AutoBanPolicy.id.desc())
        )
    ).scalars().all()
    return success_response({"items": [_row_to_dict(r) for r in rows], "total": len(rows)})


@router.post("/policies")
async def create_policy(
    payload: AutoBanPolicyCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    policy = AutoBanPolicy(
        name=payload.name,
        description=payload.description,
        attack_types=payload.attack_types,
        threshold=payload.threshold,
        time_window=payload.time_window,
        ban_duration=payload.ban_duration,
        enabled=payload.enabled,
        priority=payload.priority,
    )
    db.add(policy)
    await db.commit()
    await db.refresh(policy)
    await publish_reload(getattr(request.app.state, "redis", None), config_type="auto_ban")
    return success_response({"id": policy.id}, "自动封禁策略创建成功")


@router.put("/policies/{policy_id}")
async def update_policy(
    policy_id: int,
    payload: AutoBanPolicyUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(AutoBanPolicy).where(AutoBanPolicy.id == policy_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40490, "message": "自动封禁策略不存在"})

    data = payload.model_dump(exclude_unset=True)
    for field in ["name", "description", "attack_types", "threshold", "time_window", "ban_duration", "enabled", "priority"]:
        if field in data:
            setattr(row, field, data[field])

    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="auto_ban")
    return success_response({"id": row.id}, "自动封禁策略更新成功")


@router.delete("/policies/{policy_id}")
async def delete_policy(
    policy_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(AutoBanPolicy).where(AutoBanPolicy.id == policy_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40490, "message": "自动封禁策略不存在"})

    await db.delete(row)
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="auto_ban")
    return success_response(message="自动封禁策略删除成功")


@router.put("/policies/{policy_id}/status")
async def update_policy_status(
    policy_id: int,
    enabled: bool,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(AutoBanPolicy).where(AutoBanPolicy.id == policy_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40490, "message": "自动封禁策略不存在"})

    row.enabled = enabled
    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="auto_ban")
    return success_response({"id": row.id, "enabled": row.enabled}, "策略状态更新成功")
