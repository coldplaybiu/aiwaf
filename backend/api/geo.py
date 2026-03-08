from datetime import datetime

from babel import Locale
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import pycountry

from database import get_db
from middleware.permission import require_roles
from models.geo_rule import GeoRule
from models.user import User
from schemas.geo import GeoRuleCreate, GeoRuleUpdate
from services.ip_list_service import publish_reload

router = APIRouter(prefix="/api/geo", tags=["geo"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


def _normalize_country_code(value: str) -> str:
    return value.strip().upper()


@router.get("/rules")
async def list_geo_rules(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (await db.execute(select(GeoRule).order_by(GeoRule.id.desc()))).scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": row.id,
                    "country_code": row.country_code,
                    "country_name": row.country_name,
                    "action": row.action,
                    "site_id": row.site_id,
                    "enabled": row.enabled,
                    "remark": row.remark,
                    "created_at": row.created_at,
                    "updated_at": row.updated_at,
                }
                for row in rows
            ],
            "total": len(rows),
        }
    )


@router.post("/rules")
async def create_geo_rule(
    payload: GeoRuleCreate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    country_code = _normalize_country_code(payload.country_code)
    if len(country_code) != 2:
        raise HTTPException(status_code=400, detail={"code": 40340, "message": "country_code必须为2位ISO代码"})
    if payload.action not in {"block", "allow", "log"}:
        raise HTTPException(status_code=400, detail={"code": 40341, "message": "action仅支持block/allow/log"})

    exists = (
        await db.execute(
            select(GeoRule).where(
                GeoRule.country_code == country_code,
                GeoRule.action == payload.action,
                GeoRule.site_id.is_(payload.site_id) if payload.site_id is None else GeoRule.site_id == payload.site_id,
            )
        )
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=400, detail={"code": 40342, "message": "相同国家/动作/站点规则已存在"})

    row = GeoRule(
        country_code=country_code,
        country_name=payload.country_name.strip(),
        action=payload.action,
        site_id=payload.site_id,
        enabled=payload.enabled,
        remark=payload.remark,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    await publish_reload(getattr(request.app.state, "redis", None), config_type="geo")
    return success_response({"id": row.id}, "地理规则创建成功")


@router.put("/rules/{rule_id}")
async def update_geo_rule(
    rule_id: int,
    payload: GeoRuleUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(GeoRule).where(GeoRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40343, "message": "地理规则不存在"})

    data = payload.model_dump(exclude_unset=True)
    if "country_code" in data and data["country_code"] is not None:
        row.country_code = _normalize_country_code(data["country_code"])
    if "country_name" in data and data["country_name"] is not None:
        row.country_name = data["country_name"].strip()
    if "action" in data and data["action"] is not None:
        if data["action"] not in {"block", "allow", "log"}:
            raise HTTPException(status_code=400, detail={"code": 40341, "message": "action仅支持block/allow/log"})
        row.action = data["action"]
    if "site_id" in data:
        row.site_id = data["site_id"]
    if "enabled" in data and data["enabled"] is not None:
        row.enabled = data["enabled"]
    if "remark" in data:
        row.remark = data["remark"]

    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="geo")
    return success_response({"id": row.id}, "地理规则更新成功")


@router.delete("/rules/{rule_id}")
async def delete_geo_rule(
    rule_id: int,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(GeoRule).where(GeoRule.id == rule_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40343, "message": "地理规则不存在"})

    await db.delete(row)
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="geo")
    return success_response(message="地理规则删除成功")


@router.get("/block-overseas")
async def get_block_overseas_status(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """查询「一键禁止海外访问」状态：是否存在全局 CN allow 规则"""
    row = (
        await db.execute(
            select(GeoRule).where(
                GeoRule.country_code == "CN",
                GeoRule.action == "allow",
                GeoRule.site_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return success_response({"enabled": False, "rule_id": None})
    return success_response({"enabled": row.enabled, "rule_id": row.id})


@router.post("/block-overseas")
async def enable_block_overseas(
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """启用「一键禁止海外访问」：创建全局 CN allow 规则，proxy 的 allowlist 机制将自动拦截所有非 CN IP"""
    exists = (
        await db.execute(
            select(GeoRule).where(
                GeoRule.country_code == "CN",
                GeoRule.action == "allow",
                GeoRule.site_id.is_(None),
            )
        )
    ).scalar_one_or_none()

    if exists is not None:
        if not exists.enabled:
            exists.enabled = True
            exists.updated_at = datetime.utcnow()
            await db.commit()
            await publish_reload(getattr(request.app.state, "redis", None), config_type="geo")
        return success_response({"id": exists.id}, "海外访问封禁已启用")

    row = GeoRule(
        country_code="CN",
        country_name="中国",
        action="allow",
        site_id=None,
        enabled=True,
        remark="一键禁止海外访问 - 仅允许中国IP",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    await publish_reload(getattr(request.app.state, "redis", None), config_type="geo")
    return success_response({"id": row.id}, "海外访问封禁已启用")


@router.delete("/block-overseas")
async def disable_block_overseas(
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """关闭「一键禁止海外访问」：删除全局 CN allow 规则"""
    row = (
        await db.execute(
            select(GeoRule).where(
                GeoRule.country_code == "CN",
                GeoRule.action == "allow",
                GeoRule.site_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return success_response(message="当前未启用海外封禁")

    await db.delete(row)
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="geo")
    return success_response(message="海外访问封禁已关闭")


@router.get("/countries")
async def list_countries(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
) -> dict:
    zh_locale = Locale.parse("zh_Hans")
    items = []
    for country in pycountry.countries:
        code = (country.alpha_2 or "").upper()
        if len(code) != 2:
            continue
        country_name = zh_locale.territories.get(code) or country.name
        items.append({"country_code": code, "country_name": str(country_name)})

    items.sort(key=lambda x: x["country_name"])
    return success_response({"items": items, "total": len(items)})
