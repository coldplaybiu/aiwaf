# 文件路径: backend/models/site.py
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class Site(Base):
    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    upstream_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    force_https: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id", ondelete="SET NULL"), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    listen_port: Mapped[int] = mapped_column(Integer, default=80, nullable=False)
    domains_json: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    upstream_servers_json: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    ssl_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    protection_mode: Mapped[str] = mapped_column(String(32), default="block", nullable=False)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_mode: Mapped[str] = mapped_column(String(32), default="assist", nullable=False)
    custom_headers_json: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)

    request_timeout_seconds: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    read_timeout_seconds: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    write_timeout_seconds: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    max_request_body_size: Mapped[int] = mapped_column(Integer, default=10 * 1024 * 1024, nullable=False)
    http2_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    bot_protection_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auth_challenge_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auth_challenge_password: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
