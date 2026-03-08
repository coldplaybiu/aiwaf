# 文件路径: backend/models/ai_config.py
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class AIConfig(Base):
    __tablename__ = "ai_config"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_mode: Mapped[str] = mapped_column(String(32), default="assist", nullable=False)
    model_work_mode: Mapped[str] = mapped_column(String(32), default="single", nullable=False)
    decision_strategy: Mapped[str] = mapped_column(String(32), default="confidence", nullable=False)
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.7, nullable=False)
    cache_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    cache_ttl: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    health_check_interval: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    prompt_template: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
