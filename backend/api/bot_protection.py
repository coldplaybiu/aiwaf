# 文件路径: backend/api/bot_protection.py
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.bot_protection import BotProtectionConfig
from models.user import User
from schemas.bot_protection import BotProtectionConfigUpdate

router = APIRouter(prefix="/api/bot-protection", tags=["bot-protection"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


async def _get_or_create_config(db: AsyncSession) -> BotProtectionConfig:
    row = (await db.execute(select(BotProtectionConfig).where(BotProtectionConfig.id == 1))).scalar_one_or_none()
    if row is not None:
        return row

    row = BotProtectionConfig(id=1, enabled=True, challenge_type="js_challenge", challenge_ttl_seconds=1800, difficulty=3, skip_whitelist=True)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.get("/config")
async def get_bot_protection_config(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cfg = await _get_or_create_config(db)
    return success_response(
        {
            "enabled": cfg.enabled,
            "challenge_type": cfg.challenge_type,
            "token_ttl": cfg.challenge_ttl_seconds,
            "js_challenge_difficulty": cfg.difficulty,
            "skip_whitelist": cfg.skip_whitelist,
        }
    )


@router.put("/config")
async def update_bot_protection_config(
    payload: BotProtectionConfigUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cfg = await _get_or_create_config(db)
    cfg.enabled = payload.enabled
    cfg.challenge_type = payload.challenge_type
    cfg.challenge_ttl_seconds = payload.token_ttl
    cfg.difficulty = payload.js_challenge_difficulty
    cfg.skip_whitelist = payload.skip_whitelist
    cfg.updated_at = datetime.now()
    await db.commit()

    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "bot_protection_updated")

    return success_response(message="人机验证配置更新成功")
