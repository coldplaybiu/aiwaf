# 文件路径: backend/api/ai_models.py
import os
import re
from datetime import datetime
from time import perf_counter

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from middleware.permission import require_roles
from models.ai_model import AIModel
from models.user import User
from schemas.ai_model import AIModelCreate, AIModelUpdate
from utils.crypto import decrypt_text, encrypt_text

router = APIRouter(prefix="/api/ai/models", tags=["ai-models"])
settings = get_settings()

_LOCALHOST_RE = re.compile(r"^(https?://)(localhost|127\.0\.0\.1)(:\d+)?(/.*)?$", re.IGNORECASE)
_IN_DOCKER = os.path.exists("/.dockerenv")


def _resolve_url(url: str) -> str:
    """在 Docker 容器内将 localhost / 127.0.0.1 自动替换为 host.docker.internal"""
    if not _IN_DOCKER:
        return url
    m = _LOCALHOST_RE.match(url)
    if m:
        return f"{m.group(1)}host.docker.internal{m.group(3) or ''}{m.group(4) or ''}"
    return url


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


def _mask_key(raw_key: str | None) -> str | None:
    if not raw_key:
        return None
    if len(raw_key) <= 8:
        return "*" * len(raw_key)
    return f"{raw_key[:4]}{'*' * (len(raw_key) - 8)}{raw_key[-4:]}"


def _model_to_dict(model: AIModel, reveal_key: bool = False) -> dict:
    api_key_raw = None
    if model.api_key_encrypted:
        try:
            api_key_raw = decrypt_text(model.api_key_encrypted)
        except Exception:
            api_key_raw = None

    return {
        "id": model.id,
        "name": model.name,
        "type": model.type,
        "api_base_url": model.api_base_url,
        "api_key_masked": api_key_raw if reveal_key else _mask_key(api_key_raw),
        "model_name": model.model_name,
        "temperature": model.temperature,
        "max_tokens": model.max_tokens,
        "top_p": model.top_p,
        "timeout_seconds": model.timeout_seconds,
        "max_concurrency": model.max_concurrency,
        "qps_limit": model.qps_limit,
        "priority": model.priority,
        "system_prompt": model.system_prompt,
        "enabled": model.enabled,
        "created_at": model.created_at,
        "updated_at": model.updated_at,
    }


def _extract_api_error(resp: httpx.Response) -> str:
    """从 API 响应体中提取可读错误信息"""
    try:
        body = resp.json()
        if isinstance(body, dict):
            # OpenAI 格式: {"error": {"message": "..."}}
            err = body.get("error", {})
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])[:300]
            # 其他格式: {"message": "..."} 或 {"msg": "..."}
            for key in ("message", "msg", "detail", "error"):
                if isinstance(body.get(key), str) and body[key]:
                    return body[key][:300]
        return resp.text[:300]
    except Exception:
        return resp.text[:300] if resp.text else f"HTTP {resp.status_code}"


async def _detect_local_api_format(base_url: str, timeout: int) -> str:
    """探测本地模型的 API 格式：ollama 或 openai"""
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            resp = await client.get(f"{base_url}/api/tags", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                if "models" in data:
                    return "ollama"
        except Exception:
            pass
        try:
            resp = await client.get(f"{base_url}/v1/models", timeout=5)
            if resp.status_code == 200:
                return "openai"
        except Exception:
            pass
    return "openai"


async def _test_connection(model: AIModel) -> tuple[bool, int, str]:
    timeout = min(max(int(model.timeout_seconds), 1), 30)
    start = perf_counter()

    try:
        if model.type == "local":
            base_url = _resolve_url(model.api_base_url.rstrip('/'))
            api_format = await _detect_local_api_format(base_url, timeout)

            messages = [
                {"role": "system", "content": "你是健康检查助手，只回复OK"},
                {"role": "user", "content": "你好，请回复OK"},
            ]

            if api_format == "ollama":
                url = f"{base_url}/api/chat"
                payload = {
                    "model": model.model_name,
                    "messages": messages,
                    "stream": False,
                    "options": {"temperature": 0.0, "num_predict": 32, "top_p": 0.9},
                }
            else:
                url = f"{base_url}/v1/chat/completions"
                payload = {
                    "model": model.model_name,
                    "messages": messages,
                    "temperature": 0.0,
                    "max_tokens": 32,
                    "top_p": 0.9,
                    "stream": False,
                }

            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code != 200:
                    detail = _extract_api_error(resp)
                    raise HTTPException(status_code=resp.status_code, detail={"code": 40264, "message": f"本地模型返回错误({resp.status_code}): {detail}"})
                data = resp.json()
                if api_format == "ollama":
                    content = ((data.get("message") or {}).get("content") or "").strip()
                else:
                    content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        else:
            if not model.api_key_encrypted:
                raise HTTPException(status_code=400, detail={"code": 40261, "message": "在线模型缺少API Key"})

            try:
                api_key = decrypt_text(model.api_key_encrypted)
            except Exception as exc:
                raise HTTPException(status_code=500, detail={"code": 40262, "message": f"API Key解密失败: {exc}"}) from exc

            url = f"{_resolve_url(model.api_base_url.rstrip('/'))}/chat/completions"
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload = {
                "model": model.model_name,
                "messages": [
                    {"role": "system", "content": "你是健康检查助手，只回复OK"},
                    {"role": "user", "content": "你好，请回复OK"},
                ],
                "temperature": 0.0,
                "max_tokens": 16,
                "top_p": 0.9,
                "enable_thinking": False,  # Qwen3等思考模型在非流式调用时需要关闭思考
            }
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code != 200:
                    detail = _extract_api_error(resp)
                    status_map = {401: "认证失败", 403: "访问被拒绝", 429: "请求限流"}
                    label = status_map.get(resp.status_code, f"HTTP {resp.status_code}")
                    code_map = {401: 40001, 403: 40001, 429: 40263}
                    raise HTTPException(
                        status_code=min(resp.status_code, 502),
                        detail={"code": code_map.get(resp.status_code, 40264), "message": f"模型{label}: {detail}"},
                    )
                data = resp.json()
                content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()

    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail={"code": 40265, "message": f"连接超时（{timeout}秒），请检查API地址是否可达"})
    except httpx.ConnectError as exc:
        raise HTTPException(status_code=502, detail={"code": 40264, "message": f"无法连接到模型服务: {exc}"}) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail={"code": 40264, "message": f"网络请求异常: {exc}"}) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail={"code": 40264, "message": f"测试连接异常: {type(exc).__name__}: {exc}"}) from exc

    elapsed_ms = int((perf_counter() - start) * 1000)
    return ("ok" in content.lower()), elapsed_ms, content[:200]


@router.get("")
async def list_models(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        result = await db.execute(select(AIModel).order_by(AIModel.priority.asc(), AIModel.id.asc()))
        items = result.scalars().all()

        data = []
        for item in items:
            row = _model_to_dict(item)
            status_key = f"ai_model_status:{item.id}"
            status = await redis_client.hget(status_key, "status")
            if not status:
                status = await redis_client.get(f"ai:model:status:{item.id}")
            row["realtime_status"] = status or "unknown"
            row["queue_length"] = int(await redis_client.hget(status_key, "queue_length") or 0)
            row["avg_response_ms"] = int(await redis_client.hget(status_key, "avg_response_ms") or 0)
            row["error_count"] = int(await redis_client.hget(status_key, "error_count") or 0)
            data.append(row)

        return success_response({"items": data, "total": len(data)})
    finally:
        await redis_client.close()


@router.post("")
async def create_model(
    payload: AIModelCreate,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    exists = await db.execute(select(AIModel).where(AIModel.name == payload.name))
    if exists.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail={"code": 40265, "message": "模型名称已存在"})

    model = AIModel(
        name=payload.name,
        type=payload.type,
        api_base_url=payload.api_base_url,
        api_key_encrypted=encrypt_text(payload.api_key) if payload.api_key else None,
        model_name=payload.model_name,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        top_p=payload.top_p,
        timeout_seconds=payload.timeout_seconds,
        max_concurrency=payload.max_concurrency,
        qps_limit=payload.qps_limit,
        priority=payload.priority,
        system_prompt=payload.system_prompt,
        enabled=True,
    )
    db.add(model)
    await db.commit()
    await db.refresh(model)
    return success_response({"id": model.id}, "模型添加成功")


@router.get("/{model_id}")
async def get_model(
    model_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(AIModel).where(AIModel.id == model_id))
    model = result.scalar_one_or_none()
    if model is None:
        raise HTTPException(status_code=404, detail={"code": 40266, "message": "模型不存在"})
    return success_response(_model_to_dict(model))


@router.put("/{model_id}")
async def update_model(
    model_id: int,
    payload: AIModelUpdate,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(AIModel).where(AIModel.id == model_id))
    model = result.scalar_one_or_none()
    if model is None:
        raise HTTPException(status_code=404, detail={"code": 40266, "message": "模型不存在"})

    updates = payload.model_dump(exclude_unset=True)
    for field in [
        "name",
        "type",
        "api_base_url",
        "model_name",
        "temperature",
        "max_tokens",
        "top_p",
        "timeout_seconds",
        "max_concurrency",
        "qps_limit",
        "priority",
        "system_prompt",
    ]:
        if field in updates:
            setattr(model, field, updates[field])

    if "api_key" in updates:
        model.api_key_encrypted = encrypt_text(updates["api_key"]) if updates["api_key"] else None

    model.updated_at = datetime.utcnow()
    await db.commit()
    return success_response({"id": model.id}, "模型更新成功")


@router.delete("/{model_id}")
async def delete_model(
    model_id: int,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(AIModel).where(AIModel.id == model_id))
    model = result.scalar_one_or_none()
    if model is None:
        raise HTTPException(status_code=404, detail={"code": 40266, "message": "模型不存在"})

    await db.delete(model)
    await db.commit()
    return success_response(message="模型删除成功")


@router.put("/{model_id}/status")
async def update_model_status(
    model_id: int,
    enabled: bool,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(AIModel).where(AIModel.id == model_id))
    model = result.scalar_one_or_none()
    if model is None:
        raise HTTPException(status_code=404, detail={"code": 40266, "message": "模型不存在"})

    model.enabled = enabled
    model.updated_at = datetime.utcnow()
    await db.commit()
    return success_response({"id": model.id, "enabled": model.enabled}, "模型状态更新成功")


@router.post("/{model_id}/test")
async def test_model_connection(
    model_id: int,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(AIModel).where(AIModel.id == model_id))
    model = result.scalar_one_or_none()
    if model is None:
        raise HTTPException(status_code=404, detail={"code": 40266, "message": "模型不存在"})

    try:
        ok, elapsed_ms, preview = await _test_connection(model)
    except HTTPException:
        # 测试失败时也更新 Redis 状态为 offline
        redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            await redis_client.hset(
                f"ai_model_status:{model_id}",
                mapping={"status": "offline", "last_check": datetime.now().isoformat()},
            )
        finally:
            await redis_client.close()
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail={"code": 40264, "message": f"测试失败: {exc}"}) from exc

    # 手动测试后立即更新 Redis 探活状态
    status = "online" if ok else "offline"
    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis_client.hset(
            f"ai_model_status:{model_id}",
            mapping={
                "status": status,
                "avg_response_ms": elapsed_ms,
                "last_check": datetime.now().isoformat(),
                "error_count": 0 if ok else 1,
            },
        )
    finally:
        await redis_client.close()

    return success_response(
        {
            "success": ok,
            "response_time_ms": elapsed_ms,
            "preview": preview,
        }
    )


@router.get("/{model_id}/stats")
async def get_model_stats(
    model_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    model_result = await db.execute(select(AIModel).where(AIModel.id == model_id))
    model = model_result.scalar_one_or_none()
    if model is None:
        raise HTTPException(status_code=404, detail={"code": 40266, "message": "模型不存在"})

    query = text(
        """
        SELECT
            COUNT(1) AS calls,
            COALESCE(AVG(COALESCE(latency_ms, 0)), 0) AS avg_latency,
            COALESCE(SUM(CASE WHEN action = 'block' THEN 1 ELSE 0 END), 0) AS blocked,
            COALESCE(SUM(CASE WHEN ai_score IS NULL THEN 1 ELSE 0 END), 0) AS errors
        FROM attack_logs
        WHERE ai_model = :model_name
          AND created_at >= NOW() - INTERVAL '7 day'
        """
    )
    stats_row = (await db.execute(query, {"model_name": model.model_name})).first()

    calls = int(stats_row.calls or 0)
    blocked = int(stats_row.blocked or 0)
    errors = int(stats_row.errors or 0)
    detect_rate = round((blocked / calls) * 100, 2) if calls else 0.0
    error_rate = round((errors / calls) * 100, 2) if calls else 0.0

    return success_response(
        {
            "model_id": model.id,
            "calls": calls,
            "avg_latency_ms": round(float(stats_row.avg_latency or 0), 2),
            "detect_rate": detect_rate,
            "error_rate": error_rate,
            "window": "7d",
        }
    )
