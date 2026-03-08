# 文件路径: proxy/ai/models/base.py
import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

_LOCALHOST_RE = re.compile(r"^(https?://)(localhost|127\.0\.0\.1)(:\d+)?(/.*)?$", re.IGNORECASE)
_IN_DOCKER = os.path.exists("/.dockerenv")


def resolve_model_url(url: str) -> str:
    """在 Docker 容器内将 localhost / 127.0.0.1 自动替换为 host.docker.internal"""
    if not _IN_DOCKER:
        return url
    m = _LOCALHOST_RE.match(url)
    if m:
        return f"{m.group(1)}host.docker.internal{m.group(3) or ''}{m.group(4) or ''}"
    return url


@dataclass
class AIModelConfig:
    """模型配置"""

    id: int
    name: str
    type: str
    model_name: str
    api_base_url: str
    api_key: Optional[str]
    temperature: float = 0.1
    max_tokens: int = 1024
    top_p: float = 0.9
    timeout_seconds: int = 30
    max_concurrency: int = 5
    system_prompt: Optional[str] = None

    def __post_init__(self):
        self.api_base_url = resolve_model_url(self.api_base_url)


@dataclass
class AIAnalysisResult:
    """AI分析结果"""

    is_malicious: bool
    threat_type: str
    confidence: float
    reason: str
    suggested_action: str
    model_name: str
    model_id: int
    response_time_ms: int
    raw_response: str
    prompt_sent: str
    cache_hit: bool = False


class AIModelTimeoutError(TimeoutError):
    """模型请求超时异常"""


class AIModelRequestError(RuntimeError):
    """模型请求异常"""


class BaseModelAdapter(ABC):
    """大模型适配器基类"""

    def __init__(self, config: AIModelConfig):
        self.config = config

    @abstractmethod
    async def analyze(self, prompt: str, system_prompt: str) -> str:
        """发送分析请求，返回模型原始文本响应"""

    @abstractmethod
    async def health_check(self) -> bool:
        """健康检查，返回模型是否可用"""

    @abstractmethod
    async def aclose(self) -> None:
        """关闭适配器资源"""
