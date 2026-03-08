from datetime import datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.block_page import BlockPageConfig
from models.user import User
from services.ip_list_service import publish_reload

router = APIRouter(prefix="/api/block-page", tags=["block-page"])

DEFAULT_HTML = """<!DOCTYPE html>
<html lang=\"zh-CN\"><head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\"><title>请求已被拦截</title>
<style>body{margin:0;font-family:Arial,'Microsoft YaHei';background:#0f172a;color:#fff;display:flex;align-items:center;justify-content:center;min-height:100vh}.card{background:#1e293b;padding:28px;border-radius:12px;max-width:560px}h1{margin:0 0 8px}p{line-height:1.8;color:#cbd5e1}</style></head>
<body><div class=\"card\"><h1>请求已被AI-WAF拦截</h1><p>事件ID：{event_id}</p><p>若有疑问请联系管理员。</p></div></body></html>"""


class BlockPagePayload(BaseModel):
    html_content: str = Field(min_length=1)
    status_code: int = Field(default=403)
    title: str = Field(default="请求已被AI-WAF拦截")


class PreviewPayload(BaseModel):
    html_content: str = Field(min_length=1)
    event_id: str = Field(default="preview-event-id")


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


async def _get_or_create(db: AsyncSession) -> BlockPageConfig:
    row = (await db.execute(select(BlockPageConfig).where(BlockPageConfig.id == 1))).scalar_one_or_none()
    if row is not None:
        return row

    row = BlockPageConfig(id=1, title="请求已被AI-WAF拦截", html_content=DEFAULT_HTML, status_code=403)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.get("/config")
async def get_config(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await _get_or_create(db)
    return success_response(
        {
            "title": row.title,
            "html_content": row.html_content,
            "status_code": row.status_code,
            "updated_at": row.updated_at,
        }
    )


@router.put("/config")
async def update_config(
    payload: BlockPagePayload,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await _get_or_create(db)
    row.title = payload.title
    row.html_content = payload.html_content
    row.status_code = payload.status_code
    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="block_page")
    return success_response(message="拦截页面配置更新成功")


@router.post("/reset")
async def reset_config(
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await _get_or_create(db)
    row.title = "请求已被AI-WAF拦截"
    row.html_content = DEFAULT_HTML
    row.status_code = 403
    row.updated_at = datetime.utcnow()
    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="block_page")
    return success_response(message="已恢复默认拦截页面")


@router.post("/preview")
async def preview(payload: PreviewPayload, _: User = Depends(require_roles("admin", "operator", "auditor"))) -> dict:
    rendered = payload.html_content.replace("{event_id}", str(payload.event_id))
    return success_response({"html": rendered})
