# 文件路径: backend/api/access_logs.py
import csv
import io
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.access_log import AccessLog
from models.user import User

router = APIRouter(prefix="/api/logs/access", tags=["access-logs"])


class BatchDeleteRequest(BaseModel):
    ids: list[int] = Field(default_factory=list)


def success_response(data=None, message: str = "success", code: int = 0) -> dict:
    return {"code": code, "message": message, "data": data if data is not None else {}, "timestamp": datetime.now().isoformat()}


def _row_to_dict(row: AccessLog) -> dict:
    return {
        "id": row.id,
        "request_id": str(row.request_id) if row.request_id else None,
        "created_at": row.created_at,
        "site_id": row.site_id,
        "source_ip": str(row.source_ip) if row.source_ip else None,
        "source_country": row.source_country,
        "source_country_name": row.source_country_name,
        "source_province": row.source_province,
        "method": row.method,
        "host": row.host,
        "path": row.path,
        "query_string": row.query_string,
        "status_code": row.status_code,
        "bytes_sent": row.bytes_sent,
        "upstream_time_ms": row.upstream_time_ms,
        "total_time_ms": row.total_time_ms,
        "user_agent": row.user_agent,
    }


def _row_to_detail(row: AccessLog) -> dict:
    d = _row_to_dict(row)
    d["headers"] = row.headers
    d["request_body"] = row.request_body
    return d


@router.get("")
async def list_access_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    time_start: datetime | None = None,
    time_end: datetime | None = None,
    site_id: int | None = None,
    source_ip: str | None = None,
    method: str | None = None,
    url_keyword: str | None = None,
    status_code_min: int | None = None,
    status_code_max: int | None = None,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conditions = []
    if time_start:
        conditions.append(AccessLog.created_at >= time_start)
    if time_end:
        conditions.append(AccessLog.created_at <= time_end)
    if site_id is not None:
        conditions.append(AccessLog.site_id == site_id)
    if source_ip:
        conditions.append(AccessLog.source_ip.ilike(f"%{source_ip}%"))
    if method and method != "all":
        conditions.append(AccessLog.method == method.upper())
    if url_keyword:
        conditions.append(AccessLog.path.ilike(f"%{url_keyword}%"))
    if status_code_min is not None:
        conditions.append(AccessLog.status_code >= status_code_min)
    if status_code_max is not None:
        conditions.append(AccessLog.status_code <= status_code_max)

    query = select(AccessLog)
    count_query = select(func.count()).select_from(AccessLog)
    if conditions:
        query = query.where(and_(*conditions))
        count_query = count_query.where(and_(*conditions))

    query = query.order_by(AccessLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    rows = result.scalars().all()

    total_result = await db.execute(count_query)
    total = int(total_result.scalar_one() or 0)

    return success_response(
        {
            "items": [_row_to_dict(row) for row in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.get("/{log_id}")
async def access_log_detail(
    log_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(AccessLog).where(AccessLog.id == log_id))
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": 40480, "message": "访问日志不存在"})
    return success_response(_row_to_detail(row))


@router.post("/export")
async def export_access_logs(
    request: Request,
    format: str = Query(default="csv"),
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    max_rows = 10000
    query = select(AccessLog).order_by(AccessLog.created_at.desc()).limit(max_rows)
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
                d = _row_to_dict(row)
                d["created_at"] = d["created_at"].isoformat() if d["created_at"] else None
                yield json.dumps(d, ensure_ascii=False)
            yield "]"

        return StreamingResponse(gen_json(), media_type="application/json", headers={"Content-Disposition": "attachment; filename=access_logs.json"})

    csv_fields = ["id", "created_at", "source_ip", "source_country_name", "source_province", "method", "host", "path", "status_code", "bytes_sent", "total_time_ms", "user_agent"]

    def gen_csv():
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(csv_fields)
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)
        for row in rows:
            writer.writerow([
                row.id,
                row.created_at.isoformat() if row.created_at else "",
                str(row.source_ip) if row.source_ip else "",
                row.source_country_name or "",
                row.source_province or "",
                row.method,
                row.host or "",
                row.path,
                row.status_code,
                row.bytes_sent,
                row.total_time_ms,
                row.user_agent or "",
            ])
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)

    return StreamingResponse(gen_csv(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=access_logs.csv"})


@router.delete("/batch")
async def batch_delete_access_logs(
    payload: BatchDeleteRequest,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ids = payload.ids
    if not ids:
        return success_response({"deleted": 0}, "无待删除记录")

    result = await db.execute(select(AccessLog).where(AccessLog.id.in_(ids)))
    rows = result.scalars().all()
    deleted = 0
    for row in rows:
        await db.delete(row)
        deleted += 1
    await db.commit()
    return success_response({"deleted": deleted}, "批量删除成功")
