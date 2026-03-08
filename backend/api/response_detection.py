# 文件路径: backend/api/response_detection.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.response_detection import ResponseDetectionRule
from models.user import User
from schemas.response_detection import ResponseDetectionRuleCreate, ResponseDetectionRuleUpdate
from services.ip_list_service import publish_reload

router = APIRouter(prefix="/api/response-detection", tags=["response-detection"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/rules")
async def list_rules(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (await db.execute(select(ResponseDetectionRule).order_by(ResponseDetectionRule.priority.asc(), ResponseDetectionRule.id.asc()))).scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": row.id,
                    "name": row.name,
                    "description": row.description,
                    "data_type": row.data_type,
                    "pattern": row.pattern,
                    "action": row.action,
                    "mask_char": row.mask_char,
                    "enabled": row.enabled,
                    "is_builtin": row.is_builtin,
                    "priority": row.priority,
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
    payload: ResponseDetectionRuleCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rule = ResponseDetectionRule(
        name=payload.name,
        description=payload.description,
        data_type=payload.data_type,
        pattern=payload.pattern,
        action=payload.action,
        mask_char=payload.mask_char,
        enabled=payload.enabled,
        is_builtin=False,
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    await publish_reload(getattr(request.app.state, "redis", None), config_type="response_detection")
    return success_response({"id": rule.id}, "响应体检测规则创建成功")


@router.put("/rules/{rule_id}")
async def update_rule(
    rule_id: int,
    payload: ResponseDetectionRuleUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(ResponseDetectionRule).where(ResponseDetectionRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40320, "message": "响应体检测规则不存在"})

    data = payload.model_dump(exclude_unset=True)
    for field in ["name", "description", "data_type", "pattern", "action", "mask_char", "enabled"]:
        if field in data:
            setattr(row, field, data[field])

    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="response_detection")
    return success_response({"id": row.id}, "响应体检测规则更新成功")


@router.delete("/rules/{rule_id}")
async def delete_rule(
    rule_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(ResponseDetectionRule).where(ResponseDetectionRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40320, "message": "响应体检测规则不存在"})
    if row.is_builtin:
        raise HTTPException(status_code=400, detail={"code": 40321, "message": "内置规则不可删除"})

    await db.delete(row)
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="response_detection")
    return success_response(message="响应体检测规则删除成功")


@router.put("/rules/{rule_id}/status")
async def update_rule_status(
    rule_id: int,
    enabled: bool,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(ResponseDetectionRule).where(ResponseDetectionRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40320, "message": "响应体检测规则不存在"})

    row.enabled = enabled
    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="response_detection")
    return success_response({"id": row.id, "enabled": row.enabled}, "规则状态更新成功")
