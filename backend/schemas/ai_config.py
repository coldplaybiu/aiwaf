# 文件路径: backend/schemas/ai_config.py
from pydantic import BaseModel, Field


class AIConfigUpdate(BaseModel):
    analysis_mode: str = Field(pattern="^(off|assist|full)$")
    model_work_mode: str = Field(pattern="^(single|multi|fallback|load_balance)$")
    decision_strategy: str = Field(pattern="^(confidence|vote|strict)$")
    confidence_threshold: float = Field(ge=0.0, le=1.0)
    cache_enabled: bool
    cache_ttl: int = Field(ge=1, le=86400)
    health_check_interval: int = Field(ge=5, le=3600)


class PromptTemplateUpdate(BaseModel):
    prompt_template: str = Field(min_length=20)


class PromptPreviewRequest(BaseModel):
    method: str = "GET"
    url: str = "/"
    headers: dict = Field(default_factory=dict)
    body: str = ""
    client_ip: str = "127.0.0.1"
    rule_engine_result: str = "clean"
    request_count_5min: int = 0
