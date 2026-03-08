# 文件路径: backend/schemas/bot_protection.py
from pydantic import BaseModel, Field


class BotProtectionConfigUpdate(BaseModel):
    enabled: bool = True
    challenge_type: str = Field(pattern="^(js_challenge|captcha)$")
    token_ttl: int = Field(ge=60, le=86400)
    js_challenge_difficulty: int = Field(ge=1, le=5)
    skip_whitelist: bool = True
