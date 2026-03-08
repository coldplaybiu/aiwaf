# 文件路径: backend/api/ip_lists.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.ip_list import IPBlacklist, IPWhitelist
from models.user import User
from schemas.ip_list import BatchDeleteRequest, IPBlacklistCreate, IPWhitelistCreate
from services.ip_list_service import add_blacklist, add_whitelist, list_blacklist, list_whitelist, publish_reload

router = APIRouter(prefix="/api/ip", tags=["ip-lists"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {"code": code, "message": message, "data": data if data is not None else {}, "timestamp": datetime.now().isoformat()}


@router.get("/blacklist")
async def get_blacklist(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    keyword: str | None = Query(default=None),
    source: str | None = Query(default=None),
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    items, total = await list_blacklist(db, page, page_size, keyword, source)
    return success_response(
        {
            "items": [
                {
                    "id": item.id,
                    "ip_cidr": str(item.ip_cidr) if item.ip_cidr else None,
                    "reason": item.reason,
                    "source": item.source,
                    "auto_reason": item.auto_reason,
                    "auto_rule_id": item.auto_rule_id,
                    "expires_at": item.expires_at,
                    "created_at": item.created_at,
                }
                for item in items
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("/blacklist")
async def create_blacklist(
    payload: IPBlacklistCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    item = await add_blacklist(db, payload)
    await publish_reload(getattr(request.app.state, "redis", None))
    return success_response({"id": item.id}, "黑名单添加成功")


@router.delete("/blacklist/{item_id}")
async def delete_blacklist(
    item_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(IPBlacklist).where(IPBlacklist.id == item_id))
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail={"code": 40263, "message": "黑名单记录不存在"})
    ip_cidr = str(item.ip_cidr) if item.ip_cidr else None
    await db.delete(item)
    await db.commit()
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client and ip_cidr:
        # temp_ban key 用的是纯 IP（无 /32 后缀），需要去掉 CIDR 后缀
        bare_ip = ip_cidr.split("/")[0]
        await redis_client.delete(f"temp_ban:{bare_ip}")
    await publish_reload(redis_client)
    return success_response(message="删除成功")


@router.delete("/blacklist/batch")
async def delete_blacklist_batch(
    payload: BatchDeleteRequest,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not payload.ids:
        return success_response({"deleted": 0}, "无待删除记录")

    result = await db.execute(select(IPBlacklist).where(IPBlacklist.id.in_(payload.ids)))
    items = result.scalars().all()
    redis_client = getattr(request.app.state, "redis", None)
    deleted = 0
    for item in items:
        if redis_client and item.ip_cidr:
            bare_ip = str(item.ip_cidr).split("/")[0]
            await redis_client.delete(f"temp_ban:{bare_ip}")
        await db.delete(item)
        deleted += 1
    await db.commit()
    await publish_reload(redis_client)
    return success_response({"deleted": deleted}, "批量删除成功")


@router.get("/whitelist")
async def get_whitelist(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    keyword: str | None = Query(default=None),
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    items, total = await list_whitelist(db, page, page_size, keyword)
    return success_response(
        {
            "items": [{"id": item.id, "ip_cidr": str(item.ip_cidr) if item.ip_cidr else None, "remark": item.remark, "created_at": item.created_at} for item in items],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("/whitelist")
async def create_whitelist(
    payload: IPWhitelistCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    item = await add_whitelist(db, payload)
    await publish_reload(getattr(request.app.state, "redis", None))
    return success_response({"id": item.id}, "白名单添加成功")


@router.delete("/whitelist/{item_id}")
async def delete_whitelist(
    item_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(IPWhitelist).where(IPWhitelist.id == item_id))
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail={"code": 40264, "message": "白名单记录不存在"})
    await db.delete(item)
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None))
    return success_response(message="删除成功")


@router.delete("/whitelist/batch")
async def delete_whitelist_batch(
    payload: BatchDeleteRequest,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not payload.ids:
        return success_response({"deleted": 0}, "无待删除记录")

    result = await db.execute(select(IPWhitelist).where(IPWhitelist.id.in_(payload.ids)))
    items = result.scalars().all()
    deleted = 0
    for item in items:
        await db.delete(item)
        deleted += 1
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None))
    return success_response({"deleted": deleted}, "批量删除成功")
