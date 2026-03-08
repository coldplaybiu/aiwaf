# 文件路径: backend/models/ip_list.py
from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.dialects.postgresql import CIDR
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class IPBlacklist(Base):
    __tablename__ = "ip_blacklist"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ip_cidr: Mapped[str] = mapped_column(CIDR, unique=True, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    auto_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    auto_rule_id: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)


class IPWhitelist(Base):
    __tablename__ = "ip_whitelist"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ip_cidr: Mapped[str] = mapped_column(CIDR, unique=True, nullable=False)
    remark: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
