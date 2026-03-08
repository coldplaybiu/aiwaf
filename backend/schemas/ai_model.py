# 文件路径: backend/schemas/ai_model.py
from datetime import datetime

from pydantic import BaseModel, Field


class AIModelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    type: str = Field(pattern="^(local|online)$")
    api_base_url: str = Field(min_length=1, max_length=1024)
    api_key: str | None = None
    model_name: str = Field(min_length=1, max_length=128)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=8192)
    top_p: float = Field(default=0.9, ge=0.0, le=1.0)
    max_concurrency: int = Field(default=5, ge=1, le=100)
    qps_limit: int = Field(default=10, ge=1, le=10000)
    timeout_seconds: int = Field(default=30, ge=1, le=30)
    priority: int = Field(default=100, ge=1, le=10000)
    system_prompt: str | None = None


class AIModelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    type: str | None = Field(default=None, pattern="^(local|online)$")
    api_base_url: str | None = Field(default=None, min_length=1, max_length=1024)
    api_key: str | None = None
    model_name: str | None = Field(default=None, min_length=1, max_length=128)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=8192)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    max_concurrency: int | None = Field(default=None, ge=1, le=100)
    qps_limit: int | None = Field(default=None, ge=1, le=10000)
    timeout_seconds: int | None = Field(default=None, ge=1, le=30)
    priority: int | None = Field(default=None, ge=1, le=10000)
    system_prompt: str | None = None


class AIModelResponse(BaseModel):
    id: int
    name: str
    type: str
    api_base_url: str
    api_key_masked: str | None
    model_name: str
    temperature: float
    max_tokens: int
    top_p: float
    timeout_seconds: int
    max_concurrency: int
    qps_limit: int
    priority: int
    system_prompt: str | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


class AIModelStatusResponse(BaseModel):
    id: int
    enabled: bool
    realtime_status: str
