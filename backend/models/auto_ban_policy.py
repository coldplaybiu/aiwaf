# 文件路径: backend/models/auto_ban_policy.py
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class AutoBanPolicy(Base):
    __tablename__ = "auto_ban_policies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    attack_types: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    threshold: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    time_window: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    ban_duration: Mapped[int] = mapped_column(Integer, default=1800, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
