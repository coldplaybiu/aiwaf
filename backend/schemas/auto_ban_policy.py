# 文件路径: backend/schemas/auto_ban_policy.py
from pydantic import BaseModel, Field


class AutoBanPolicyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    attack_types: list[str] = Field(default_factory=list)
    threshold: int = Field(default=10, ge=1, le=10000)
    time_window: int = Field(default=300, ge=10, le=86400)
    ban_duration: int = Field(default=1800, ge=0, le=31536000)
    enabled: bool = True
    priority: int = Field(default=100, ge=1, le=9999)


class AutoBanPolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    attack_types: list[str] | None = None
    threshold: int | None = Field(default=None, ge=1, le=10000)
    time_window: int | None = Field(default=None, ge=10, le=86400)
    ban_duration: int | None = Field(default=None, ge=0, le=31536000)
    enabled: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=9999)
