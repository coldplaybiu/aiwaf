# 文件路径: backend/api/users.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.audit import log_audit
from middleware.auth import get_current_user
from middleware.permission import require_roles
from models.audit_log import AuditLog
from models.user import User, UserStatus
from services.auth_service import hash_password

router = APIRouter(prefix="/api/users", tags=["users"])


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    role: str = Field(default="auditor")


class UserUpdateRequest(BaseModel):
    role: str | None = None
    status: str | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)


@router.get("")
async def list_users(
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(User).order_by(User.id.asc()))
    users = result.scalars().all()
    return success_response(
        data={
            "items": [
                {
                    "id": user.id,
                    "username": user.username,
                    "role": user.role,
                    "status": user.status,
                    "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                    "created_at": user.created_at.isoformat(),
                }
                for user in users
            ],
            "total": len(users),
        }
    )


@router.post("")
async def create_user(
    payload: UserCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if payload.role not in {"admin", "operator", "auditor"}:
        raise HTTPException(status_code=400, detail={"code": 40201, "message": "角色不合法"})

    exists = await db.execute(select(User).where(User.username == payload.username))
    if exists.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail={"code": 40202, "message": "用户名已存在"})

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        status=UserStatus.active.value,
        login_fail_count=0,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    await log_audit(
        db=db,
        user=current_user,
        action="users.create",
        target_type="user",
        target_id=str(user.id),
        detail={"username": user.username, "role": user.role},
        ip_address=request.client.host if request.client else None,
    )

    return success_response(data={"id": user.id}, message="用户创建成功")


@router.put("/{user_id}")
async def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail={"code": 40203, "message": "用户不存在"})

    if payload.role is not None:
        if payload.role not in {"admin", "operator", "auditor"}:
            raise HTTPException(status_code=400, detail={"code": 40201, "message": "角色不合法"})
        if user.id == current_user.id and payload.role != user.role:
            raise HTTPException(status_code=400, detail={"code": 40204, "message": "不能修改自己的角色"})
        user.role = payload.role

    if payload.status is not None:
        if payload.status not in {"active", "locked"}:
            raise HTTPException(status_code=400, detail={"code": 40205, "message": "状态不合法"})
        user.status = payload.status

    if payload.password:
        user.password_hash = hash_password(payload.password)
        # 改密码时自动解锁账户、重置失败计数
        user.login_fail_count = 0
        user.locked_until = None
        if user.status == UserStatus.locked.value:
            user.status = UserStatus.active.value

    user.updated_at = datetime.now()
    await db.commit()

    await log_audit(
        db=db,
        user=current_user,
        action="users.update",
        target_type="user",
        target_id=str(user.id),
        detail={"role": user.role, "status": user.status},
        ip_address=request.client.host if request.client else None,
    )

    return success_response(message="用户更新成功", data={"id": user.id})


@router.delete("/{user_id}")
async def delete_user(
    user_id: int,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail={"code": 40206, "message": "不能删除当前登录用户"})

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail={"code": 40203, "message": "用户不存在"})

    admin_count_result = await db.execute(select(func.count()).select_from(User).where(User.role == "admin"))
    admin_count = int(admin_count_result.scalar_one())
    if user.role == "admin" and admin_count <= 1:
        raise HTTPException(status_code=400, detail={"code": 40207, "message": "不能删除最后一个管理员"})

    await db.delete(user)
    await db.commit()

    await log_audit(
        db=db,
        user=current_user,
        action="users.delete",
        target_type="user",
        target_id=str(user_id),
        detail={"deleted_user_id": user_id},
        ip_address=request.client.host if request.client else None,
    )

    return success_response(message="用户删除成功")


@router.get("/audit-logs")
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    username: str | None = Query(default=None),
    action: str | None = Query(default=None),
    _: User = Depends(require_roles("admin", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    filters = []
    if start_time is not None:
        filters.append(AuditLog.created_at >= start_time)
    if end_time is not None:
        filters.append(AuditLog.created_at <= end_time)
    if username:
        filters.append(AuditLog.username.ilike(f"%{username}%"))
    if action and action != "all":
        filters.append(AuditLog.action.ilike(f"%{action}%"))

    query = select(AuditLog)
    count_query = select(func.count()).select_from(AuditLog)
    if filters:
        query = query.where(and_(*filters))
        count_query = count_query.where(and_(*filters))

    query = query.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()

    total_result = await db.execute(count_query)
    total = int(total_result.scalar_one())

    return success_response(
        data={
            "items": [
                {
                    "id": item.id,
                    "user_id": item.user_id,
                    "username": item.username,
                    "action": item.action,
                    "target_type": item.target_type,
                    "target_id": item.target_id,
                    "detail": item.detail,
                    "ip_address": str(item.ip_address) if item.ip_address else None,
                    "created_at": item.created_at.isoformat(),
                }
                for item in items
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )
