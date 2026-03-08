# 文件路径: backend/services/auth_service.py
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import os
from uuid import uuid4

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from models.user import User, UserStatus

settings = get_settings()
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


class AuthError(Exception):
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()
    rounds = 200_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), rounds).hex()
    return f"pbkdf2_sha256${rounds}${salt}${digest}"


def verify_password(plain_password: str, password_hash: str) -> bool:
    if password_hash and password_hash.startswith("pbkdf2_sha256$"):
        try:
            _, rounds_text, salt, expected = password_hash.split("$", 3)
            rounds = int(rounds_text)
            actual = hashlib.pbkdf2_hmac(
                "sha256",
                plain_password.encode("utf-8"),
                salt.encode("utf-8"),
                rounds,
            ).hex()
            return hmac.compare_digest(actual, expected)
        except Exception:
            return False

    try:
        return pwd_context.verify(plain_password, password_hash)
    except Exception:
        return False


def _create_token(subject: str, role: str, token_type: str, expires_delta: timedelta) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "role": role,
        "type": token_type,
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(user: User) -> tuple[str, int]:
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    token = _create_token(str(user.id), user.role, "access", expires_delta)
    return token, int(expires_delta.total_seconds())


def create_refresh_token(user: User) -> str:
    expires_delta = timedelta(minutes=settings.refresh_token_expire_minutes)
    return _create_token(str(user.id), user.role, "refresh", expires_delta)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise AuthError(40002, "Token无效或已过期") from exc
    return payload


async def login(db: AsyncSession, username: str, password: str) -> tuple[User, str, str, int]:
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user is None:
        raise AuthError(40001, "用户名或密码错误")

    now = datetime.now(UTC)
    if user.locked_until is not None and user.locked_until > now:
        raise AuthError(40004, "账户已锁定，请稍后再试")

    if user.status == UserStatus.locked.value:
        raise AuthError(40004, "账户已锁定，请联系管理员")

    if not verify_password(password, user.password_hash):
        user.login_fail_count = (user.login_fail_count or 0) + 1
        if user.login_fail_count >= settings.login_fail_threshold:
            user.locked_until = now + timedelta(minutes=settings.account_lock_minutes)
            user.status = UserStatus.locked.value
        await db.commit()
        raise AuthError(40001, "用户名或密码错误")

    user.login_fail_count = 0
    user.locked_until = None
    user.status = UserStatus.active.value
    user.last_login_at = now
    await db.commit()
    await db.refresh(user)

    access_token, expires_in = create_access_token(user)
    refresh_token = create_refresh_token(user)
    return user, access_token, refresh_token, expires_in


async def refresh_access_token(db: AsyncSession, refresh_token: str) -> tuple[str, int]:
    payload = decode_token(refresh_token)
    if payload.get("type") != "refresh":
        raise AuthError(40005, "刷新Token类型错误")

    user_id = payload.get("sub")
    if not user_id:
        raise AuthError(40002, "Token无效")

    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalar_one_or_none()
    if user is None or user.status != UserStatus.active.value:
        raise AuthError(40006, "用户不存在或不可用")

    return create_access_token(user)


async def change_password(db: AsyncSession, user: User, old_password: str, new_password: str) -> None:
    if len(new_password) < 6:
        raise AuthError(40003, "新密码长度至少6位")

    if not verify_password(old_password, user.password_hash):
        raise AuthError(40007, "旧密码错误")

    user.password_hash = hash_password(new_password)
    user.updated_at = datetime.now(UTC)
    await db.commit()
