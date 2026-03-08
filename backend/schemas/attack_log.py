# 文件路径: backend/schemas/attack_log.py
from datetime import datetime

from pydantic import BaseModel, Field


class AttackLogFilter(BaseModel):
    time_start: datetime | None = None
    time_end: datetime | None = None
    attack_type: list[str] = Field(default_factory=list)
    detection_method: str | None = None
    action: str | None = None
    site_id: int | None = None
    source_ip: str | None = None
    url_keyword: str | None = None
    is_false_positive: bool | None = None


class AttackLogResponse(BaseModel):
    id: int
    created_at: datetime
    source_ip: str
    method: str
    path: str
    attack_type: str | None
    action: str
    site_id: int | None
    detection_method: str | None
    ai_score: float | None
    is_false_positive: bool


class AttackLogDetail(BaseModel):
    id: int
    request_id: str
    created_at: datetime
    source_ip: str
    method: str
    host: str | None
    path: str
    query_string: str | None
    headers: dict
    request_body: str | None
    attack_type: str | None
    action: str
    status_code: int | None
    rule_info: dict | None
    ai_result: dict | None
    reason: str | None
    is_false_positive: bool
    false_positive_by: int | None
    false_positive_at: datetime | None
