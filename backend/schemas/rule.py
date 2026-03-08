# 文件路径: backend/schemas/rule.py
from datetime import datetime

from pydantic import BaseModel, Field


class RuleCreate(BaseModel):
    rule_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    detection_target: list[str] = Field(min_length=1)
    match_type: str = Field(default="regex")
    pattern: str = Field(min_length=1)
    action: str = Field(default="block")
    severity: str = Field(default="medium")
    priority: int = Field(default=100)
    tags: list[str] = Field(default_factory=list)
    enabled: bool = True


class RuleUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    detection_target: list[str] | None = None
    match_type: str | None = None
    pattern: str | None = None
    action: str | None = None
    severity: str | None = None
    priority: int | None = None
    tags: list[str] | None = None
    enabled: bool | None = None


class RuleResponse(BaseModel):
    id: int
    rule_code: str
    name: str
    description: str | None
    detection_target: list[str]
    match_type: str
    pattern: str
    action: str
    severity: str
    priority: int
    tags: list[str]
    enabled: bool
    is_builtin: bool
    hit_count: int
    last_hit_at: datetime | None


class RuleTestRequest(BaseModel):
    method: str = "GET"
    url: str
    headers: dict = Field(default_factory=dict)
    body: str = ""


class RuleTestHit(BaseModel):
    rule_id: int
    rule_code: str
    name: str
    severity: str
    action: str
    matched_content: str


class RuleTestResponse(BaseModel):
    hit_rules: list[RuleTestHit]
    is_safe: bool
