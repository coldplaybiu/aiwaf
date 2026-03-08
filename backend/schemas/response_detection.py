# 文件路径: backend/schemas/response_detection.py
from pydantic import BaseModel, Field


class ResponseDetectionRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    data_type: str = Field(default="custom")
    pattern: str = Field(min_length=1)
    action: str = Field(default="mask")
    mask_char: str = Field(default="***", min_length=1, max_length=32)
    enabled: bool = True


class ResponseDetectionRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    data_type: str | None = None
    pattern: str | None = Field(default=None, min_length=1)
    action: str | None = None
    mask_char: str | None = Field(default=None, min_length=1, max_length=32)
    enabled: bool | None = None
