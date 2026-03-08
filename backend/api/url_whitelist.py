# 文件路径: backend/api/url_whitelist.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.url_whitelist import URLWhitelist
from models.user import User
from services.ip_list_service import publish_reload

router = APIRouter(prefix="/api/url/whitelist", tags=["url-whitelist"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {"code": code, "message": message, "data": data if data is not None else {}, "timestamp": datetime.now().isoformat()}


class URLWhitelistCreate(BaseModel):
    path_pattern: str = Field(min_length=1, max_length=1024)
    match_type: str = Field(default="exact")
    site_id: int | None = None
    reason: str | None = None
    enabled: bool = True


class URLWhitelistUpdate(BaseModel):
    path_pattern: str | None = None
    match_type: str | None = None
    site_id: int | None = None
    reason: str | None = None
    enabled: bool | None = None


@router.get("")
async def list_url_whitelist(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(URLWhitelist).order_by(URLWhitelist.id.desc()))
    items = result.scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": item.id,
                    "path_pattern": item.path_pattern,
                    "match_type": item.match_type,
                    "site_id": item.site_id,
                    "enabled": item.enabled,
                    "reason": item.reason,
                    "created_at": item.created_at,
                }
                for item in items
            ],
            "total": len(items),
        }
    )


@router.post("")
async def create_url_whitelist(
    payload: URLWhitelistCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if payload.match_type not in {"exact", "regex", "prefix"}:
        raise HTTPException(status_code=400, detail={"code": 40265, "message": "match_type不合法"})

    item = URLWhitelist(
        path_pattern=payload.path_pattern,
        match_type=payload.match_type,
        site_id=payload.site_id,
        reason=payload.reason,
        enabled=payload.enabled,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    await publish_reload(getattr(request.app.state, "redis", None))
    return success_response({"id": item.id}, "URL白名单添加成功")


@router.put("/{item_id}")
async def update_url_whitelist(
    item_id: int,
    payload: URLWhitelistUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(URLWhitelist).where(URLWhitelist.id == item_id))
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail={"code": 40266, "message": "URL白名单记录不存在"})

    if payload.match_type is not None and payload.match_type not in {"exact", "regex", "prefix"}:
        raise HTTPException(status_code=400, detail={"code": 40265, "message": "match_type不合法"})

    for field in ["path_pattern", "match_type", "site_id", "reason", "enabled"]:
        value = getattr(payload, field)
        if value is not None:
            setattr(item, field, value)

    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None))
    return success_response(message="更新成功")


@router.delete("/{item_id}")
async def delete_url_whitelist(
    item_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(URLWhitelist).where(URLWhitelist.id == item_id))
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail={"code": 40266, "message": "URL白名单记录不存在"})

    await db.delete(item)
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None))
    return success_response(message="删除成功")
