# 文件路径: backend/middleware/auth.py
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.user import User
from services.auth_service import AuthError, decode_token

security = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail={"code": 40002, "message": "未提供有效的认证凭据"})

    token = credentials.credentials

    try:
        payload = decode_token(token)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail={"code": exc.code, "message": exc.message}) from exc

    jti = payload.get("jti")
    if jti:
        redis_client = getattr(request.app.state, "redis", None)
        if redis_client is not None:
            blacklisted = await redis_client.exists(f"token_blacklist:{jti}")
            if blacklisted:
                raise HTTPException(status_code=401, detail={"code": 40008, "message": "Token已失效，请重新登录"})

    token_type = payload.get("type")
    if token_type != "access":
        raise HTTPException(status_code=401, detail={"code": 40005, "message": "Token类型错误"})

    exp = payload.get("exp")
    if exp is None or datetime.fromtimestamp(exp, tz=UTC) <= datetime.now(UTC):
        raise HTTPException(status_code=401, detail={"code": 40002, "message": "Token已过期"})

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail={"code": 40002, "message": "Token无效"})

    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail={"code": 40006, "message": "用户不存在"})

    if user.status != "active":
        raise HTTPException(status_code=403, detail={"code": 40101, "message": "账户不可用"})

    return user
