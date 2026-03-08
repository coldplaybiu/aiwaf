# 文件路径: backend/api/dashboard.py
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.user import User
from services.stats_service import (
    get_ai_overview,
    get_attack_type_distribution,
    get_dashboard_overview,
    get_dashboard_trends,
    get_province_distribution,
    get_system_info,
    get_top_ips,
    get_top_urls,
)
from utils.ip_lookup import PROVINCE_COORDS, get_ip2region

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {"code": code, "message": message, "data": data if data is not None else {}, "timestamp": datetime.now().isoformat()}


@router.get('/overview')
async def dashboard_overview(
    request: Request,
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    data = await get_dashboard_overview(db, getattr(request.app.state, 'redis', None))
    return success_response(data)


@router.get('/trends')
async def dashboard_trends(
    type: str = Query(default='request'),
    range: str = Query(default='24h'),
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    data = await get_dashboard_trends(db, type, range)
    return success_response(data)


@router.get('/top-ips')
async def dashboard_top_ips(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return success_response(await get_top_ips(db))


@router.get('/top-urls')
async def dashboard_top_urls(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return success_response(await get_top_urls(db))


@router.get('/attack-types')
async def dashboard_attack_types(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return success_response(await get_attack_type_distribution(db))


@router.get('/system-info')
async def dashboard_system_info(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
) -> dict:
    return success_response(get_system_info())


@router.get('/ai-overview')
async def dashboard_ai_overview(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return success_response(await get_ai_overview(db))


@router.get('/province-distribution')
async def dashboard_province_distribution(
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
    db: AsyncSession = Depends(get_db),
) -> dict:
    data = await get_province_distribution(db)
    return success_response(data)


@router.get('/my-location')
async def dashboard_my_location(
    request: Request,
    _: User = Depends(require_roles('admin', 'operator', 'auditor')),
) -> dict:
    client_ip = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if not client_ip:
        client_ip = request.client.host if request.client else ""

    result = {"ip": client_ip, "province": None, "city": None, "lng": None, "lat": None}

    lookup = get_ip2region()
    info = lookup.lookup(client_ip)
    if info and info.get("province"):
        province = info["province"]
        result["province"] = province
        result["city"] = info.get("city")
        coords = PROVINCE_COORDS.get(province)
        if coords:
            result["lng"] = coords[0]
            result["lat"] = coords[1]

    return success_response(result)
