# 文件路径: backend/api/rules.py
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.rule import Rule
from models.user import User
from schemas.rule import RuleCreate, RuleTestRequest, RuleUpdate
from services.rule_service import create_rule, delete_rule, import_rules, list_rules, test_rules, update_rule

router = APIRouter(prefix="/api/rules", tags=["rules"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


class RulePriorityUpdate(BaseModel):
    id: int
    priority: int = Field(ge=1, le=10000)


class RuleImportRequest(BaseModel):
    rules: list[RuleCreate]


@router.get("")
async def get_rules(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    is_builtin: bool | None = Query(default=None),
    tags: list[str] = Query(default=[]),
    enabled: bool | None = Query(default=None),
    severity: str | None = Query(default=None),
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    items, total = await list_rules(
        db,
        page=page,
        page_size=page_size,
        is_builtin=is_builtin,
        severity=severity,
        enabled=enabled,
        tags=tags,
    )
    return success_response(
        {
            "items": [
                {
                    "id": item.id,
                    "rule_code": item.rule_code,
                    "name": item.name,
                    "description": item.description,
                    "detection_target": item.detection_target_json,
                    "match_type": item.match_type,
                    "pattern": item.pattern,
                    "action": item.action,
                    "severity": item.severity,
                    "priority": item.priority,
                    "tags": item.tags_json,
                    "enabled": item.enabled,
                    "is_builtin": item.is_builtin,
                    "hit_count": item.hit_count,
                    "last_hit_at": item.last_hit_at,
                }
                for item in items
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("")
async def create_rule_api(
    payload: RuleCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rule = await create_rule(db, payload)
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "rules")
    return success_response({"id": rule.id}, "规则创建成功")


@router.get("/{rule_id:int}")
async def get_rule_detail(
    rule_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Rule).where(Rule.id == rule_id))
    rule = result.scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail={"code": 40258, "message": "规则不存在"})

    return success_response(
        {
            "id": rule.id,
            "rule_code": rule.rule_code,
            "name": rule.name,
            "description": rule.description,
            "detection_target": rule.detection_target_json,
            "match_type": rule.match_type,
            "pattern": rule.pattern,
            "action": rule.action,
            "severity": rule.severity,
            "priority": rule.priority,
            "tags": rule.tags_json,
            "enabled": rule.enabled,
            "is_builtin": rule.is_builtin,
            "hit_count": rule.hit_count,
            "last_hit_at": rule.last_hit_at,
        }
    )


@router.put("/{rule_id:int}")
async def update_rule_api(
    rule_id: int,
    payload: RuleUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Rule).where(Rule.id == rule_id))
    rule = result.scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail={"code": 40258, "message": "规则不存在"})

    rule = await update_rule(db, rule, payload)
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "rules")
    return success_response({"id": rule.id}, "规则更新成功")


@router.delete("/{rule_id:int}")
async def delete_rule_api(
    rule_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Rule).where(Rule.id == rule_id))
    rule = result.scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail={"code": 40258, "message": "规则不存在"})

    await delete_rule(db, rule)
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "rules")
    return success_response(message="规则删除成功")


@router.put("/{rule_id:int}/status")
async def update_rule_status(
    rule_id: int,
    enabled: bool,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Rule).where(Rule.id == rule_id))
    rule = result.scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail={"code": 40258, "message": "规则不存在"})

    payload = RuleUpdate(enabled=enabled)
    await update_rule(db, rule, payload)
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "rules")
    return success_response({"id": rule.id, "enabled": enabled}, "规则状态更新成功")


@router.post("/test")
async def rule_test(
    payload: RuleTestRequest,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    hits = await test_rules(db, method=payload.method, url=payload.url, headers=payload.headers, body=payload.body)
    return success_response({"hit_rules": hits, "is_safe": len(hits) == 0})


@router.put("/sort")
async def sort_rules(
    payload: list[RulePriorityUpdate],
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    for item in payload:
        result = await db.execute(select(Rule).where(Rule.id == item.id))
        rule = result.scalar_one_or_none()
        if rule is not None:
            rule.priority = item.priority
    await db.commit()
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "rules")
    return success_response(message="优先级更新成功")


@router.post("/import")
async def import_rules_api(
    payload: RuleImportRequest,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    count = await import_rules(db, payload.rules)
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "rules")
    return success_response({"imported": count}, "规则导入成功")


@router.get("/export")
async def export_rules(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    result = await db.execute(select(Rule).order_by(Rule.priority.asc(), Rule.id.asc()))
    rules = result.scalars().all()
    data = [
        {
            "rule_code": item.rule_code,
            "name": item.name,
            "description": item.description,
            "detection_target": item.detection_target_json,
            "match_type": item.match_type,
            "pattern": item.pattern,
            "action": item.action,
            "severity": item.severity,
            "priority": item.priority,
            "tags": item.tags_json,
            "is_builtin": item.is_builtin,
            "enabled": item.enabled,
        }
        for item in rules
    ]
    return Response(
        content=json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=rules_export.json"},
    )
