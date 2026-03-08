# 文件路径: backend/middleware/permission.py
from collections.abc import Callable

from fastapi import Depends, HTTPException

from middleware.auth import get_current_user
from models.user import User


def require_roles(*roles: str) -> Callable:
    async def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(status_code=403, detail={"code": 40100, "message": "无权限执行此操作"})
        return current_user

    return checker
