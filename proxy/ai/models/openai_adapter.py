# 文件路径: proxy/ai/models/openai_adapter.py
import httpx

from .base import AIModelConfig, AIModelRequestError, AIModelTimeoutError, BaseModelAdapter


class OpenAIAdapter(BaseModelAdapter):
    """OpenAI兼容接口适配器"""

    def __init__(self, config: AIModelConfig):
        super().__init__(config)
        limits = httpx.Limits(max_connections=max(config.max_concurrency * 2, 10), max_keepalive_connections=config.max_concurrency)
        self.client = httpx.AsyncClient(timeout=float(config.timeout_seconds), limits=limits)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.api_key or ''}",
            "Content-Type": "application/json",
        }

    async def analyze(self, prompt: str, system_prompt: str) -> str:
        url = f"{self.config.api_base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": self.config.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "top_p": self.config.top_p,
            "enable_thinking": False,  # Qwen3等思考模型在非流式调用时需要关闭
        }
        try:
            response = await self.client.post(url, headers=self._headers(), json=payload)
        except httpx.TimeoutException as exc:
            raise AIModelTimeoutError(f"OpenAI兼容接口超时: {exc}") from exc
        except httpx.HTTPError as exc:
            raise AIModelRequestError(f"OpenAI兼容接口请求失败: {exc}") from exc

        if response.status_code == 401:
            raise AIModelRequestError("模型认证失败（401）")
        if response.status_code == 429:
            raise AIModelRequestError("模型请求被限流（429）")
        if response.status_code >= 500:
            raise AIModelRequestError(f"模型服务异常（{response.status_code}）")

        response.raise_for_status()
        data = response.json()
        content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        if not content:
            raise AIModelRequestError("OpenAI兼容接口返回内容为空")
        return content

    async def health_check(self) -> bool:
        try:
            test_resp = await self.analyze("你好，请回复OK", "你是健康检查助手，只回复OK")
            return "ok" in test_resp.lower()
        except Exception:
            return False

    async def aclose(self) -> None:
        await self.client.aclose()
