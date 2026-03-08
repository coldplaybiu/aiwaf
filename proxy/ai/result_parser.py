# 文件路径: proxy/ai/result_parser.py
import json
import logging
import re
from typing import Any

from ai.models.base import AIAnalysisResult, AIModelConfig

logger = logging.getLogger("ai-waf-proxy.ai.result_parser")


class AIResultParser:
    """AI结果解析器"""

    @staticmethod
    def _to_bool(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes", "y", "恶意", "malicious"}
        return False

    @staticmethod
    def _to_float(value: Any) -> float:
        try:
            confidence = float(value)
        except Exception:
            confidence = 0.0
        return min(max(confidence, 0.0), 1.0)

    @staticmethod
    def _extract_json_candidates(text: str) -> list[str]:
        candidates: list[str] = []
        raw = text.strip()
        if raw:
            candidates.append(raw)

        code_blocks = re.findall(r"```json\s*(\{[\s\S]*?\})\s*```", text, flags=re.IGNORECASE)
        candidates.extend(code_blocks)

        bracket_blocks = re.findall(r"(\{[\s\S]*\})", text)
        candidates.extend(bracket_blocks)
        return candidates

    @staticmethod
    def _try_load_json(text: str) -> dict | None:
        try:
            loaded = json.loads(text)
            if isinstance(loaded, dict):
                return loaded
        except Exception:
            return None
        return None

    def parse(
        self,
        raw_response: str,
        model_config: AIModelConfig,
        response_time_ms: int,
        prompt_sent: str,
        cache_hit: bool = False,
    ) -> AIAnalysisResult:
        payload: dict[str, Any] | None = None
        for candidate in self._extract_json_candidates(raw_response):
            payload = self._try_load_json(candidate)
            if payload is not None:
                break

        if payload is None:
            logger.error("AI结果解析失败，原始响应=%s", raw_response[:1000])
            return AIAnalysisResult(
                is_malicious=False,
                threat_type="unknown",
                confidence=0.0,
                reason="AI返回无法解析",
                suggested_action="monitor",
                model_name=model_config.model_name,
                model_id=model_config.id,
                response_time_ms=response_time_ms,
                raw_response=raw_response,
                prompt_sent=prompt_sent,
                cache_hit=cache_hit,
            )

        is_malicious = self._to_bool(payload.get("is_malicious", False))
        confidence = self._to_float(payload.get("confidence", 0.0))
        threat_type = str(payload.get("threat_type") or "unknown")
        reason = str(payload.get("reason") or "")
        suggested_action = str(payload.get("suggested_action") or "monitor").lower()
        if suggested_action not in {"block", "allow", "monitor"}:
            suggested_action = "monitor"

        return AIAnalysisResult(
            is_malicious=is_malicious,
            threat_type=threat_type,
            confidence=confidence,
            reason=reason,
            suggested_action=suggested_action,
            model_name=model_config.model_name,
            model_id=model_config.id,
            response_time_ms=response_time_ms,
            raw_response=raw_response,
            prompt_sent=prompt_sent,
            cache_hit=cache_hit,
        )
