# 文件路径: proxy/ai/models/ollama_adapter.py
import logging

import httpx

from .base import AIModelConfig, AIModelRequestError, AIModelTimeoutError, BaseModelAdapter

logger = logging.getLogger(__name__)


class OllamaAdapter(BaseModelAdapter):
    """本地模型适配器，自动兼容 OpenAI 格式 (LM Studio/vLLM) 和 Ollama 格式"""

    def __init__(self, config: AIModelConfig):
        super().__init__(config)
        limits = httpx.Limits(max_connections=max(config.max_concurrency * 2, 10), max_keepalive_connections=config.max_concurrency)
        self.client = httpx.AsyncClient(timeout=float(config.timeout_seconds), limits=limits)
        # None = 未检测, "openai" = OpenAI兼容, "ollama" = Ollama原生
        self._api_format: str | None = None

    async def _detect_api_format(self) -> str:
        """探测本地模型服务的 API 格式"""
        base = self.config.api_base_url.rstrip("/")
        # 先尝试 Ollama 格式
        try:
            resp = await self.client.get(f"{base}/api/tags", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                if "models" in data:
                    logger.info("本地模型 %s 使用 Ollama 格式", self.config.name)
                    return "ollama"
        except Exception:
            pass
        # 再尝试 OpenAI 格式 (LM Studio, vLLM)
        try:
            resp = await self.client.get(f"{base}/v1/models", timeout=5)
            if resp.status_code == 200:
                logger.info("本地模型 %s 使用 OpenAI 兼容格式", self.config.name)
                return "openai"
        except Exception:
            pass
        # 默认使用 OpenAI 格式
        logger.info("本地模型 %s 无法探测格式，默认 OpenAI 兼容", self.config.name)
        return "openai"

    async def _call_openai(self, messages: list[dict], max_tokens: int | None = None) -> str:
        base = self.config.api_base_url.rstrip("/")
        url = f"{base}/v1/chat/completions"
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": max_tokens or self.config.max_tokens,
            "top_p": self.config.top_p,
            "stream": False,
        }
        resp = await self.client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()

    async def _call_ollama(self, messages: list[dict], num_predict: int | None = None) -> str:
        base = self.config.api_base_url.rstrip("/")
        url = f"{base}/api/chat"
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": self.config.temperature,
                "num_predict": num_predict or self.config.max_tokens,
                "top_p": self.config.top_p,
            },
        }
        resp = await self.client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return ((data.get("message") or {}).get("content") or "").strip()

    async def analyze(self, prompt: str, system_prompt: str) -> str:
        if self._api_format is None:
            self._api_format = await self._detect_api_format()

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]
        try:
            if self._api_format == "openai":
                content = await self._call_openai(messages)
            else:
                content = await self._call_ollama(messages)
        except httpx.TimeoutException as exc:
            raise AIModelTimeoutError(f"本地模型请求超时: {exc}") from exc
        except httpx.HTTPError as exc:
            raise AIModelRequestError(f"本地模型请求失败: {exc}") from exc

        if not content:
            raise AIModelRequestError("本地模型返回内容为空")
        return content

    async def health_check(self) -> bool:
        if self._api_format is None:
            self._api_format = await self._detect_api_format()

        try:
            if self._api_format == "openai":
                base = self.config.api_base_url.rstrip("/")
                resp = await self.client.get(f"{base}/v1/models", timeout=5)
                return resp.status_code == 200
            else:
                base = self.config.api_base_url.rstrip("/")
                resp = await self.client.get(f"{base}/api/tags", timeout=5)
                if resp.status_code != 200:
                    return False
                data = resp.json()
                models = data.get("models", [])
                names = {item.get("name") for item in models if isinstance(item, dict)}
                return self.config.model_name in names
        except Exception:
            return False

    async def aclose(self) -> None:
        await self.client.aclose()
