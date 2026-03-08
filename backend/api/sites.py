# 文件路径: backend/api/sites.py
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.site import Site
from models.user import User
from schemas.site import SiteCreate, SiteUpdate
from services.site_service import create_site, get_site_stats, publish_proxy_reload, update_site

router = APIRouter(prefix="/api/sites", tags=["sites"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


@router.get("")
async def list_sites(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Site).order_by(Site.id.desc()))
    items = result.scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": site.id,
                    "name": site.name,
                    "domains": site.domains_json,
                    "listen_port": site.listen_port,
                    "upstream_servers": site.upstream_servers_json,
                    "enabled": site.enabled,
                    "ssl_enabled": site.ssl_enabled,
                    "force_https": site.force_https,
                    "certificate_id": site.certificate_id,
                    "protection_mode": site.protection_mode,
                    "ai_enabled": site.ai_enabled,
                    "ai_mode": site.ai_mode,
                    "custom_headers": site.custom_headers_json,
                    "request_timeout_seconds": site.request_timeout_seconds,
                    "read_timeout_seconds": site.read_timeout_seconds,
                    "write_timeout_seconds": site.write_timeout_seconds,
                    "max_request_body_size": site.max_request_body_size,
                    "http2_enabled": site.http2_enabled,
                    "bot_protection_enabled": site.bot_protection_enabled,
                    "auth_challenge_enabled": site.auth_challenge_enabled,
                    "auth_challenge_password": site.auth_challenge_password,
                    "description": site.description,
                    "created_at": site.created_at,
                    "updated_at": site.updated_at,
                }
                for site in items
            ],
            "total": len(items),
        }
    )


@router.post("")
async def create_site_api(
    payload: SiteCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    site = await create_site(db, payload)
    await publish_proxy_reload(getattr(request.app.state, "redis", None))
    return success_response({"id": site.id}, "站点创建成功")


@router.get("/{site_id}")
async def get_site(
    site_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=404, detail={"code": 40230, "message": "站点不存在"})
    return success_response(
        {
            "id": site.id,
            "name": site.name,
            "domains": site.domains_json,
            "listen_port": site.listen_port,
            "upstream_servers": site.upstream_servers_json,
            "enabled": site.enabled,
            "ssl_enabled": site.ssl_enabled,
            "force_https": site.force_https,
            "certificate_id": site.certificate_id,
            "protection_mode": site.protection_mode,
            "ai_enabled": site.ai_enabled,
            "ai_mode": site.ai_mode,
            "custom_headers": site.custom_headers_json,
            "request_timeout_seconds": site.request_timeout_seconds,
            "read_timeout_seconds": site.read_timeout_seconds,
            "write_timeout_seconds": site.write_timeout_seconds,
            "max_request_body_size": site.max_request_body_size,
            "http2_enabled": site.http2_enabled,
            "bot_protection_enabled": site.bot_protection_enabled,
            "auth_challenge_enabled": site.auth_challenge_enabled,
            "auth_challenge_password": site.auth_challenge_password,
            "description": site.description,
            "created_at": site.created_at,
            "updated_at": site.updated_at,
        }
    )


@router.put("/{site_id}")
async def update_site_api(
    site_id: int,
    payload: SiteUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=404, detail={"code": 40230, "message": "站点不存在"})

    site = await update_site(db, site, payload)
    await publish_proxy_reload(getattr(request.app.state, "redis", None))
    return success_response({"id": site.id}, "站点更新成功")


@router.delete("/{site_id}")
async def delete_site(
    site_id: int,
    request: Request,
    confirm: bool = False,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not confirm:
        raise HTTPException(status_code=400, detail={"code": 40231, "message": "删除站点需要confirm=true确认"})

    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=404, detail={"code": 40230, "message": "站点不存在"})

    await db.delete(site)
    await db.commit()
    await publish_proxy_reload(getattr(request.app.state, "redis", None))
    return success_response(message="站点删除成功")


@router.put("/{site_id}/status")
async def change_site_status(
    site_id: int,
    enabled: bool,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=404, detail={"code": 40230, "message": "站点不存在"})

    site.enabled = enabled
    site.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await publish_proxy_reload(getattr(request.app.state, "redis", None))
    return success_response({"id": site.id, "enabled": site.enabled}, "站点状态更新成功")


@router.get("/{site_id}/stats")
async def site_stats(
    site_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=404, detail={"code": 40230, "message": "站点不存在"})

    data = await get_site_stats(db, site_id)
    return success_response(data)
