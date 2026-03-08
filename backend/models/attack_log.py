# 文件路径: backend/models/attack_log.py
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class AttackLog(Base):
    __tablename__ = "attack_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    site_id: Mapped[int | None] = mapped_column(nullable=True)
    source_ip: Mapped[str] = mapped_column(INET, nullable=False)
    source_country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    source_country_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_province: Mapped[str | None] = mapped_column(String(32), nullable=True)
    country_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    query_string: Mapped[str | None] = mapped_column(Text, nullable=True)
    headers: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    request_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    matched_rule_id: Mapped[int | None] = mapped_column(nullable=True)
    ai_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ai_score: Mapped[float | None] = mapped_column(nullable=True)
    ai_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_raw_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_cache_hit: Mapped[bool] = mapped_column(default=False, nullable=False)
    ai_response_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attack_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_false_positive: Mapped[bool] = mapped_column(default=False, nullable=False)
    false_positive_by: Mapped[int | None] = mapped_column(nullable=True)
    false_positive_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    detection_method: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
