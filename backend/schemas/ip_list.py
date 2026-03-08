# 文件路径: backend/schemas/ip_list.py
from datetime import datetime

from pydantic import BaseModel, Field


class IPBlacklistCreate(BaseModel):
    ip_address: str = Field(min_length=2, max_length=64)
    cidr: str | None = None
    expire_at: datetime | None = None
    reason: str | None = None
    source: str = "manual"
    auto_reason: str | None = None
    auto_rule_id: int | None = None


class IPWhitelistCreate(BaseModel):
    ip_address: str = Field(min_length=2, max_length=64)
    cidr: str | None = None
    remark: str | None = None


class BatchDeleteRequest(BaseModel):
    ids: list[int] = Field(default_factory=list)
