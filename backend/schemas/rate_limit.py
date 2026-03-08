# 文件路径: backend/schemas/rate_limit.py
from pydantic import BaseModel, Field


class RateLimitRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    path_pattern: str = Field(default="*", min_length=1, max_length=1024)
    http_methods: list[str] = Field(default_factory=lambda: ["ALL"])
    time_window: int = Field(default=60, ge=1, le=86400)
    max_requests: int = Field(default=100, ge=1, le=1000000)
    action: str = Field(default="block")
    delay_seconds: int = Field(default=3, ge=0, le=120)
    ban_duration: int = Field(default=1800, ge=1, le=604800)
    site_id: int | None = None
    enabled: bool = True


class RateLimitRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    path_pattern: str | None = Field(default=None, min_length=1, max_length=1024)
    http_methods: list[str] | None = None
    time_window: int | None = Field(default=None, ge=1, le=86400)
    max_requests: int | None = Field(default=None, ge=1, le=1000000)
    action: str | None = None
    delay_seconds: int | None = Field(default=None, ge=0, le=120)
    ban_duration: int | None = Field(default=None, ge=1, le=604800)
    site_id: int | None = None
    enabled: bool | None = None
