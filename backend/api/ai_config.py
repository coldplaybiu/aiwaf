# 文件路径: backend/api/ai_config.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.ai_config import AIConfig
from models.user import User
from schemas.ai_config import AIConfigUpdate, PromptPreviewRequest, PromptTemplateUpdate

router = APIRouter(prefix="/api/ai", tags=["ai-config"])

DEFAULT_PROMPT_TEMPLATE = """你是AI-WAF智能检测引擎，请判断以下HTTP请求是否恶意，并仅返回JSON：
{
  "is_malicious": true/false,
  "threat_type": "类型",
  "confidence": 0.0-1.0,
  "reason": "简要原因",
  "suggested_action": "block/allow/monitor"
}

请求信息：
- method: {method}
- url: {url}
- headers: {headers}
- body: {body}
- client_ip: {client_ip}
- rule_engine_result: {rule_engine_result}
- request_count_5min: {request_count_5min}
"""


class _SafeMap(dict):
    def __missing__(self, key: str) -> str:
        return ""


def _render_template(template: str, variables: dict) -> str:
    """安全渲染模板：只替换已知变量占位符，其余花括号原样保留"""
    import re
    known_keys = set(variables.keys())

    def _replacer(m: re.Match) -> str:
        key = m.group(1)
        if key in known_keys:
            return str(variables[key])
        return m.group(0)  # 保留原样

    return re.sub(r"\{(\w+)\}", _replacer, template)


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


async def _get_or_create_config(db: AsyncSession) -> AIConfig:
    result = await db.execute(select(AIConfig).where(AIConfig.id == 1))
    config = result.scalar_one_or_none()
    if config is not None:
        if not config.prompt_template:
            config.prompt_template = DEFAULT_PROMPT_TEMPLATE
            await db.commit()
        return config

    config = AIConfig(
        id=1,
        analysis_mode="assist",
        model_work_mode="single",
        decision_strategy="confidence",
        confidence_threshold=0.7,
        cache_enabled=True,
        cache_ttl=300,
        health_check_interval=30,
        prompt_template=DEFAULT_PROMPT_TEMPLATE,
    )
    db.add(config)
    await db.commit()
    await db.refresh(config)
    return config


@router.get("/config")
async def get_ai_config(
    request: Request,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    config = await _get_or_create_config(db)
    redis_client = getattr(request.app.state, "redis", None)
    hit_count = int(await redis_client.get("ai_cache:hit_count") or 0) if redis_client else 0
    miss_count = int(await redis_client.get("ai_cache:miss_count") or 0) if redis_client else 0
    total_count = hit_count + miss_count
    cache_hit_rate = round((hit_count / total_count) * 100, 2) if total_count else 0.0

    return success_response(
        {
            "analysis_mode": config.analysis_mode,
            "model_work_mode": config.model_work_mode,
            "decision_strategy": config.decision_strategy,
            "confidence_threshold": config.confidence_threshold,
            "cache_enabled": config.cache_enabled,
            "cache_ttl": config.cache_ttl,
            "health_check_interval": config.health_check_interval,
            "cache_hit_rate": cache_hit_rate,
            "cache_hit_count": hit_count,
            "cache_miss_count": miss_count,
        }
    )


@router.put("/config")
async def update_ai_config(
    payload: AIConfigUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    config = await _get_or_create_config(db)

    config.analysis_mode = payload.analysis_mode
    config.model_work_mode = payload.model_work_mode
    config.decision_strategy = payload.decision_strategy
    config.confidence_threshold = payload.confidence_threshold
    config.cache_enabled = payload.cache_enabled
    config.cache_ttl = payload.cache_ttl
    config.health_check_interval = payload.health_check_interval
    config.updated_at = datetime.utcnow()

    await db.commit()
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "ai_config_updated")
    return success_response(message="AI配置更新成功")


@router.get("/prompt")
async def get_prompt_template(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    config = await _get_or_create_config(db)
    return success_response({"prompt_template": config.prompt_template})


@router.put("/prompt")
async def update_prompt_template(
    payload: PromptTemplateUpdate,
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    config = await _get_or_create_config(db)
    config.prompt_template = payload.prompt_template
    config.updated_at = datetime.utcnow()
    await db.commit()
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "ai_prompt_updated")
    return success_response(message="Prompt模板更新成功")


@router.post("/prompt/reset")
async def reset_prompt_template(
    request: Request,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    config = await _get_or_create_config(db)
    config.prompt_template = DEFAULT_PROMPT_TEMPLATE
    config.updated_at = datetime.utcnow()
    await db.commit()
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", "ai_prompt_reset")
    return success_response(message="Prompt模板已重置")


@router.post("/prompt/preview")
async def preview_prompt(
    payload: PromptPreviewRequest,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    config = await _get_or_create_config(db)
    template = config.prompt_template or DEFAULT_PROMPT_TEMPLATE

    variables = {
        "method": payload.method,
        "url": payload.url,
        "headers": str(payload.headers),
        "body": payload.body,
        "client_ip": payload.client_ip,
        "rule_engine_result": payload.rule_engine_result,
        "request_count_5min": payload.request_count_5min,
    }

    try:
        rendered = _render_template(template, variables)
    except Exception as exc:
        raise HTTPException(status_code=400, detail={"code": 40271, "message": f"Prompt渲染失败: {exc}"}) from exc

    return success_response({"prompt": rendered})
