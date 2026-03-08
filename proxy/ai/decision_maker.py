# 文件路径: proxy/ai/decision_maker.py
from collections import Counter

from ai.models.base import AIAnalysisResult


class AIDecisionMaker:
    """多模型决策器"""

    def decide(
        self,
        results: list[AIAnalysisResult],
        strategy: str,
        threshold: float,
        priorities: dict[int, int],
    ) -> AIAnalysisResult:
        if not results:
            raise ValueError("缺少模型结果")

        if strategy == "vote":
            return self._vote(results)
        if strategy == "highest_confidence":
            return self._highest_confidence(results)
        if strategy == "weighted_avg":
            return self._weighted_avg(results, threshold, priorities)

        return self._highest_confidence(results)

    def _vote(self, results: list[AIAnalysisResult]) -> AIAnalysisResult:
        malicious_count = sum(1 for item in results if item.is_malicious)
        final_is_malicious = malicious_count > (len(results) / 2)
        avg_confidence = sum(item.confidence for item in results) / len(results)

        threat_counter = Counter(item.threat_type for item in results if item.threat_type)
        final_threat = threat_counter.most_common(1)[0][0] if threat_counter else "unknown"
        merged_reason = " | ".join(item.reason for item in results if item.reason)

        first = results[0]
        return AIAnalysisResult(
            is_malicious=final_is_malicious,
            threat_type=final_threat,
            confidence=min(max(avg_confidence, 0.0), 1.0),
            reason=merged_reason,
            suggested_action="block" if final_is_malicious else "allow",
            model_name="multi:vote",
            model_id=first.model_id,
            response_time_ms=max(item.response_time_ms for item in results),
            raw_response="\n---\n".join(item.raw_response for item in results),
            prompt_sent=first.prompt_sent,
            cache_hit=all(item.cache_hit for item in results),
        )

    def _highest_confidence(self, results: list[AIAnalysisResult]) -> AIAnalysisResult:
        return max(results, key=lambda item: item.confidence)

    def _weighted_avg(self, results: list[AIAnalysisResult], threshold: float, priorities: dict[int, int]) -> AIAnalysisResult:
        weighted_sum = 0.0
        total_weight = 0.0
        best_weight = -1.0
        best_item = results[0]

        for item in results:
            priority = max(1, int(priorities.get(item.model_id, 100)))
            weight = 1.0 / priority
            weighted_sum += item.confidence * weight
            total_weight += weight
            if weight > best_weight:
                best_weight = weight
                best_item = item

        weighted_confidence = weighted_sum / total_weight if total_weight else 0.0
        final_is_malicious = weighted_confidence >= threshold

        return AIAnalysisResult(
            is_malicious=final_is_malicious,
            threat_type=best_item.threat_type,
            confidence=min(max(weighted_confidence, 0.0), 1.0),
            reason=" | ".join(item.reason for item in results if item.reason),
            suggested_action="block" if final_is_malicious else "allow",
            model_name="multi:weighted_avg",
            model_id=best_item.model_id,
            response_time_ms=max(item.response_time_ms for item in results),
            raw_response="\n---\n".join(item.raw_response for item in results),
            prompt_sent=best_item.prompt_sent,
            cache_hit=all(item.cache_hit for item in results),
        )
