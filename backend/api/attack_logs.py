# 文件路径: backend/api/attack_logs.py
import csv
import io
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.auth import get_current_user
from middleware.permission import require_roles
from models.attack_log import AttackLog
from models.user import User

router = APIRouter(prefix="/api/logs/attacks", tags=["attack-logs"])


class BatchDeleteRequest(BaseModel):
    ids: list[int] = Field(default_factory=list)


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {"code": code, "message": message, "data": data if data is not None else {}, "timestamp": datetime.now().isoformat()}


@router.get("")
async def list_attack_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    time_start: datetime | None = None,
    time_end: datetime | None = None,
    attack_type: list[str] = Query(default=[]),
    detection_method: str | None = None,
    action: str | None = None,
    site_id: int | None = None,
    source_ip: str | None = None,
    url_keyword: str | None = None,
    is_false_positive: bool | None = None,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conditions = []
    if time_start:
        conditions.append(AttackLog.created_at >= time_start)
    if time_end:
        conditions.append(AttackLog.created_at <= time_end)
    if attack_type:
        conditions.append(AttackLog.attack_type.in_(attack_type))
    if detection_method and detection_method != "all":
        conditions.append(AttackLog.detection_method == detection_method)
    if action and action != "all":
        action_map = {"blocked": "block", "allowed": "allow", "logged": "log"}
        conditions.append(AttackLog.action == action_map.get(action, action))
    if site_id is not None:
        conditions.append(AttackLog.site_id == site_id)
    if source_ip:
        conditions.append(AttackLog.source_ip.ilike(f"%{source_ip}%"))
    if url_keyword:
        conditions.append(or_(AttackLog.path.ilike(f"%{url_keyword}%"), AttackLog.query_string.ilike(f"%{url_keyword}%")))
    if is_false_positive is not None:
        conditions.append(AttackLog.is_false_positive == is_false_positive)

    query = select(AttackLog)
    count_query = select(func.count()).select_from(AttackLog)
    if conditions:
        query = query.where(and_(*conditions))
        count_query = count_query.where(and_(*conditions))

    query = query.order_by(AttackLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    rows = result.scalars().all()

    total_result = await db.execute(count_query)
    total = int(total_result.scalar_one() or 0)

    return success_response(
        {
            "items": [
                {
                    "id": row.id,
                    "created_at": row.created_at,
                    "source_ip": str(row.source_ip) if row.source_ip else None,
                    "source_country": row.source_country,
                    "source_country_name": row.source_country_name,
                    "source_province": row.source_province,
                    "method": row.method,
                    "path": row.path,
                    "attack_type": row.attack_type,
                    "action": row.action,
                    "site_id": row.site_id,
                    "detection_method": row.detection_method,
                    "ai_score": row.ai_score,
                    "is_false_positive": row.is_false_positive,
                }
                for row in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.get("/{log_id}")
async def attack_log_detail(
    log_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(AttackLog).where(AttackLog.id == log_id))
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40280, "message": "攻击日志不存在"})

    rule_info = None
    ai_result = None
    reason_obj = None
    if row.reason:
        try:
            reason_obj = json.loads(row.reason) if isinstance(row.reason, str) else row.reason
        except Exception:
            reason_obj = None

    if isinstance(reason_obj, dict):
        # reason 格式: {"rules": [...], "ai": {...}}
        rules_list = reason_obj.get("rules")
        if isinstance(rules_list, list) and rules_list:
            rule_info = rules_list[0]
        ai_data = reason_obj.get("ai")
        if isinstance(ai_data, dict) and ai_data:
            ai_result = {
                "model_name": ai_data.get("model_name") or row.ai_model,
                "confidence": ai_data.get("confidence") or row.ai_score,
                "threat_type": ai_data.get("threat_type") or row.attack_type,
                "reason": ai_data.get("reason", ""),
            }
    elif isinstance(reason_obj, list) and reason_obj:
        # 兼容旧格式: reason 为数组
        rule_info = reason_obj[0]

    # fallback: 如果 reason 中没有 AI 数据，但独立字段有
    if ai_result is None and (row.ai_model or row.ai_score is not None):
        ai_result = {
            "model_name": row.ai_model,
            "confidence": row.ai_score,
            "threat_type": row.attack_type,
            "reason": "",
        }

    return success_response(
        {
            "id": row.id,
            "request_id": row.request_id,
            "created_at": row.created_at,
            "source_ip": str(row.source_ip) if row.source_ip else None,
            "source_country": row.source_country,
            "source_country_name": row.source_country_name,
            "site_id": row.site_id,
            "method": row.method,
            "host": row.host,
            "path": row.path,
            "query_string": row.query_string,
            "headers": row.headers,
            "request_body": row.request_body,
            "attack_type": row.attack_type,
            "action": row.action,
            "status_code": row.status_code,
            "rule_info": rule_info,
            "ai_result": ai_result,
            "reason": row.reason,
            "is_false_positive": row.is_false_positive,
            "false_positive_by": row.false_positive_by,
            "false_positive_at": row.false_positive_at,
        }
    )


@router.put("/{log_id}/false-positive")
async def mark_false_positive(
    log_id: int,
    is_false_positive: bool,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(AttackLog).where(AttackLog.id == log_id))
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40280, "message": "攻击日志不存在"})

    row.is_false_positive = is_false_positive
    row.false_positive_by = current_user.id if is_false_positive else None
    row.false_positive_at = datetime.utcnow() if is_false_positive else None
    await db.commit()
    return success_response(message="误报标记状态已更新")


@router.post("/export")
async def export_attack_logs(
    request: Request,
    format: str = Query(default="csv"),
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    max_rows = 10000

    query = select(AttackLog).order_by(AttackLog.created_at.desc()).limit(max_rows)
    result = await db.execute(query)
    rows = result.scalars().all()

    if format == "json":
        def gen_json():
            yield "["
            first = True
            for row in rows:
                if not first:
                    yield ","
                first = False
                yield json.dumps(
                    {
                        "id": row.id,
                        "created_at": row.created_at.isoformat(),
                        "source_ip": str(row.source_ip) if row.source_ip else None,
                        "source_country": row.source_country,
                        "source_country_name": row.source_country_name,
                        "method": row.method,
                        "path": row.path,
                        "attack_type": row.attack_type,
                        "action": row.action,
                        "site_id": row.site_id,
                        "is_false_positive": row.is_false_positive,
                    },
                    ensure_ascii=False,
                )
            yield "]"

        return StreamingResponse(gen_json(), media_type="application/json", headers={"Content-Disposition": "attachment; filename=attack_logs.json"})

    def gen_csv():
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["id", "created_at", "source_ip", "source_country", "source_country_name", "method", "path", "attack_type", "action", "site_id", "is_false_positive"])
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)
        for row in rows:
            writer.writerow([
                row.id,
                row.created_at.isoformat(),
                str(row.source_ip) if row.source_ip else None,
                row.source_country,
                row.source_country_name,
                row.method,
                row.path,
                row.attack_type,
                row.action,
                row.site_id,
                row.is_false_positive,
            ])
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)

    return StreamingResponse(gen_csv(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=attack_logs.csv"})


@router.delete("/batch")
async def batch_delete_attack_logs(
    payload: BatchDeleteRequest,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ids = payload.ids
    if not ids:
        return success_response({"deleted": 0}, "无待删除记录")

    result = await db.execute(select(AttackLog).where(AttackLog.id.in_(ids)))
    rows = result.scalars().all()
    deleted = 0
    for row in rows:
        await db.delete(row)
        deleted += 1
    await db.commit()
    return success_response({"deleted": deleted}, "批量删除成功")
