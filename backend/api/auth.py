# 文件路径: backend/api/auth.py
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.auth import get_current_user
from middleware.audit import log_audit
from models.user import User
from schemas.auth import LoginRequest, LoginResponse, PasswordChangeRequest, TokenRefreshRequest, UserProfile
from services.auth_service import AuthError, change_password, decode_token, login, refresh_access_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


@router.post("/login")
async def login_api(payload: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        user, access_token, refresh_token, expires_in = await login(db, payload.username, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail={"code": exc.code, "message": exc.message}) from exc

    await log_audit(
        db=db,
        user=user,
        action="auth.login",
        target_type="user",
        target_id=str(user.id),
        detail={"username": user.username},
        ip_address=request.client.host if request.client else None,
    )

    data = LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
    ).model_dump()
    return success_response(data=data, message="登录成功")


@router.post("/logout")
async def logout_api(request: Request, current_user: User = Depends(get_current_user)) -> dict:
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "").strip()
    if token:
        payload = decode_token(token)
        jti = payload.get("jti")
        exp = payload.get("exp")
        if jti and exp:
            ttl = max(1, exp - int(datetime.now(UTC).timestamp()))
            redis_client = getattr(request.app.state, "redis", None)
            if redis_client is not None:
                await redis_client.setex(f"token_blacklist:{jti}", ttl, "1")

    return success_response(message="登出成功", data={"user_id": current_user.id})


@router.post("/refresh")
async def refresh_api(payload: TokenRefreshRequest, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        access_token, expires_in = await refresh_access_token(db, payload.refresh_token)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail={"code": exc.code, "message": exc.message}) from exc

    return success_response(data={"access_token": access_token, "token_type": "bearer", "expires_in": expires_in})


@router.get("/profile")
async def profile_api(current_user: User = Depends(get_current_user)) -> dict:
    data = UserProfile(
        id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status=current_user.status,
        last_login_at=current_user.last_login_at,
    ).model_dump()
    return success_response(data=data)


@router.put("/password")
async def change_password_api(
    payload: PasswordChangeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        await change_password(db, current_user, payload.old_password, payload.new_password)
    except AuthError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message}) from exc

    await log_audit(
        db=db,
        user=current_user,
        action="auth.change_password",
        target_type="user",
        target_id=str(current_user.id),
        detail={"username": current_user.username},
        ip_address=request.client.host if request.client else None,
    )
    return success_response(message="密码修改成功")
