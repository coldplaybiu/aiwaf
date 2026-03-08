# 文件路径: backend/schemas/site.py
from datetime import datetime

from pydantic import BaseModel, Field


class UpstreamServer(BaseModel):
    host: str
    port: int = Field(ge=1, le=65535)
    weight: int = Field(default=1, ge=1, le=100)


class SiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    domains: list[str] = Field(min_length=1)
    listen_port: int = Field(default=80, ge=1, le=65535)
    upstream_servers: list[UpstreamServer] = Field(min_length=1)
    ssl_enabled: bool = False
    force_https: bool = False
    certificate_id: int | None = None
    protection_mode: str = "block"
    ai_enabled: bool = True
    ai_mode: str = "assist"
    custom_headers: list[dict] | None = None
    bot_protection_enabled: bool = False
    auth_challenge_enabled: bool = False
    auth_challenge_password: str | None = None
    request_timeout_seconds: int = 15
    read_timeout_seconds: int = 30
    write_timeout_seconds: int = 30
    max_request_body_size: int = 10 * 1024 * 1024
    http2_enabled: bool = True
    description: str | None = None


class SiteUpdate(BaseModel):
    name: str | None = None
    domains: list[str] | None = None
    listen_port: int | None = Field(default=None, ge=1, le=65535)
    upstream_servers: list[UpstreamServer] | None = None
    ssl_enabled: bool | None = None
    force_https: bool | None = None
    certificate_id: int | None = None
    protection_mode: str | None = None
    ai_enabled: bool | None = None
    ai_mode: str | None = None
    custom_headers: list[dict] | None = None
    bot_protection_enabled: bool | None = None
    auth_challenge_enabled: bool | None = None
    auth_challenge_password: str | None = None
    request_timeout_seconds: int | None = None
    read_timeout_seconds: int | None = None
    write_timeout_seconds: int | None = None
    max_request_body_size: int | None = None
    http2_enabled: bool | None = None
    description: str | None = None


class SiteResponse(BaseModel):
    id: int
    name: str
    domains: list[str]
    listen_port: int
    upstream_servers: list[dict]
    enabled: bool
    ssl_enabled: bool
    force_https: bool
    certificate_id: int | None
    protection_mode: str
    ai_enabled: bool
    created_at: datetime
    updated_at: datetime


class SiteListResponse(BaseModel):
    items: list[SiteResponse]
    total: int
