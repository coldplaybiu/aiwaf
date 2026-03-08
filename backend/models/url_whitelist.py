# 文件路径: backend/models/url_whitelist.py
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class URLWhitelist(Base):
    __tablename__ = "url_whitelist"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    path_pattern: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    method: Mapped[str] = mapped_column(String(16), default="ALL", nullable=False)
    match_type: Mapped[str] = mapped_column(String(16), default="exact", nullable=False)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id", ondelete="SET NULL"), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    remark: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
