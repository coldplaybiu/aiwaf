from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.alert_rule import AlertRule
from models.notification import NotificationChannel
from models.user import User
from services.notification_service import NotificationService, encrypt_sensitive_config, mask_config_for_view
from services.ip_list_service import publish_reload

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


class ChannelPayload(BaseModel):
    id: int | None = None
    name: str = Field(min_length=1, max_length=128)
    channel_type: str = Field(min_length=1, max_length=32)
    config: dict = Field(default_factory=dict)
    enabled: bool = True


class ConfigUpdatePayload(BaseModel):
    items: list[ChannelPayload] = Field(default_factory=list)


class TestPayload(BaseModel):
    channel_id: int


class AlertRulePayload(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    event_type: str = Field(min_length=1, max_length=64)
    severity: str = Field(default="high", max_length=16)
    threshold_count: int = Field(default=50, ge=1)
    window_seconds: int = Field(default=300, ge=10)
    channel_ids: list[int] = Field(default_factory=list)
    cooldown_seconds: int = Field(default=300, ge=30)
    enabled: bool = True


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/config")
async def get_config(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (await db.execute(select(NotificationChannel).order_by(NotificationChannel.id.desc()))).scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": row.id,
                    "name": row.name,
                    "channel_type": row.channel_type,
                    "config": mask_config_for_view(row.config or {}),
                    "enabled": row.enabled,
                    "created_at": row.created_at,
                    "updated_at": row.updated_at,
                }
                for row in rows
            ],
            "total": len(rows),
        }
    )


@router.put("/config")
async def update_config(
    payload: ConfigUpdatePayload,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    existing = (await db.execute(select(NotificationChannel))).scalars().all()
    existing_map = {item.id: item for item in existing}
    payload_ids = {item.id for item in payload.items if item.id is not None}

    keep_ids: set[int] = set()
    for item in payload.items:
        if item.id and item.id in existing_map:
            row = existing_map[item.id]
            row.name = item.name
            row.channel_type = item.channel_type
            row.enabled = item.enabled
            row.config = encrypt_sensitive_config(item.config)
            row.updated_at = datetime.utcnow()
            keep_ids.add(row.id)
        else:
            row = NotificationChannel(
                name=item.name,
                channel_type=item.channel_type,
                config=encrypt_sensitive_config(item.config),
                enabled=item.enabled,
            )
            db.add(row)

    for row in existing:
        if row.id not in payload_ids:
            await db.delete(row)

    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="notification")
    return success_response(message="通知渠道已更新")


@router.post("/test")
async def test_notify(
    payload: TestPayload,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    channel = (await db.execute(select(NotificationChannel).where(NotificationChannel.id == payload.channel_id))).scalar_one_or_none()
    if channel is None:
        raise HTTPException(status_code=404, detail={"code": 40350, "message": "通知渠道不存在"})

    service = NotificationService(db, getattr(request.app.state, "redis", None))
    result = await service.send_test(channel)
    if result["success"]:
        return success_response({"channel_id": channel.id}, "测试通知发送成功")
    raise HTTPException(status_code=400, detail={"code": 40351, "message": f"测试通知发送失败: {result.get('error', 'unknown')}"})


@router.get("/rules")
async def list_rules(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (await db.execute(select(AlertRule).order_by(AlertRule.id.desc()))).scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": row.id,
                    "name": row.name,
                    "event_type": row.event_type,
                    "severity": row.severity,
                    "threshold_count": row.threshold_count,
                    "window_seconds": row.window_seconds,
                    "cooldown_seconds": row.cooldown_seconds if hasattr(row, "cooldown_seconds") else 300,
                    "channel_ids": row.channel_ids,
                    "enabled": row.enabled,
                    "last_triggered_at": row.last_triggered_at,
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
    payload: AlertRulePayload,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = AlertRule(
        name=payload.name,
        event_type=payload.event_type,
        severity=payload.severity,
        threshold_count=payload.threshold_count,
        window_seconds=payload.window_seconds,
        cooldown_seconds=payload.cooldown_seconds,
        channel_ids=payload.channel_ids,
        enabled=payload.enabled,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    await publish_reload(getattr(request.app.state, "redis", None), config_type="notification")
    return success_response({"id": row.id}, "告警规则创建成功")


@router.put("/rules/{rule_id}")
async def update_rule(
    rule_id: int,
    payload: AlertRulePayload,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(AlertRule).where(AlertRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40352, "message": "告警规则不存在"})

    row.name = payload.name
    row.event_type = payload.event_type
    row.severity = payload.severity
    row.threshold_count = payload.threshold_count
    row.window_seconds = payload.window_seconds
    row.cooldown_seconds = payload.cooldown_seconds
    row.channel_ids = payload.channel_ids
    row.enabled = payload.enabled
    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="notification")
    return success_response({"id": row.id}, "告警规则更新成功")


@router.delete("/rules/{rule_id}")
async def delete_rule(
    rule_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(AlertRule).where(AlertRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40352, "message": "告警规则不存在"})

    await db.delete(row)
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="notification")
    return success_response(message="告警规则删除成功")
