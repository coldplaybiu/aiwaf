# 文件路径: backend/models/bot_protection.py
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class BotProtectionConfig(Base):
    __tablename__ = "bot_protection_config"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    challenge_type: Mapped[str] = mapped_column(String(32), default="js_challenge", nullable=False)
    challenge_ttl_seconds: Mapped[int] = mapped_column(Integer, default=1800, nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    skip_whitelist: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
