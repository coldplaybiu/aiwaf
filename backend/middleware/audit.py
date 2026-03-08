# 文件路径: backend/middleware/audit.py
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog
from models.user import User


async def log_audit(
    db: AsyncSession,
    user: User | None,
    action: str,
    target_type: str,
    target_id: str,
    detail: dict | None = None,
    ip_address: str | None = None,
) -> None:
    audit = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else None,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail or {},
        ip_address=ip_address,
    )
    db.add(audit)
    await db.commit()
