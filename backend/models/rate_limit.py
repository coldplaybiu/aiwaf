# 文件路径: backend/models/rate_limit.py
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class RateLimitRule(Base):
    __tablename__ = "rate_limit_rules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    path_pattern: Mapped[str] = mapped_column(String(1024), default="*", nullable=False)
    http_methods: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    time_window: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    max_requests: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    action: Mapped[str] = mapped_column(String(16), default="block", nullable=False)
    delay_seconds: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    ban_duration: Mapped[int] = mapped_column(Integer, default=1800, nullable=False)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id", ondelete="SET NULL"), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
