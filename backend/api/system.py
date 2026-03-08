import os
import platform
import subprocess
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from middleware.permission import require_roles
from models.system_setting import SystemSetting
from models.user import User
from services.ip_list_service import publish_reload

router = APIRouter(prefix="/api/system", tags=["system"])
settings = get_settings()
STARTED_AT = datetime.now()


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


def _backups_dir() -> Path:
    path = Path(__file__).resolve().parents[2] / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


@router.get("/settings")
async def get_settings_api(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (await db.execute(select(SystemSetting).order_by(SystemSetting.id.asc()))).scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": row.id,
                    "key": row.setting_key,
                    "value": row.setting_value,
                    "value_type": row.value_type,
                    "description": row.description,
                    "updated_at": row.updated_at,
                }
                for row in rows
            ],
            "total": len(rows),
        }
    )


@router.put("/settings")
async def update_settings_api(
    payload: dict,
    request: Request,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail={"code": 40380, "message": "请求体必须是key-value对象"})

    rows = (await db.execute(select(SystemSetting))).scalars().all()
    mapping = {item.setting_key: item for item in rows}

    changed = 0
    for key, value in payload.items():
        if key not in mapping:
            continue
        row = mapping[key]
        row.setting_value = str(value)
        row.updated_at = datetime.utcnow()
        changed += 1

    await db.commit()
    await publish_reload(getattr(request.app.state, "redis", None), config_type="system")
    return success_response({"updated": changed}, "系统设置更新成功")


@router.post("/backup")
async def backup_database(
    _: User = Depends(require_roles("admin")),
) -> dict:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"ai_waf_backup_{ts}.sql"
    file_path = _backups_dir() / filename

    cmd = [
        "pg_dump",
        "-h",
        settings.db_host,
        "-p",
        str(settings.db_port),
        "-U",
        settings.db_user,
        "-d",
        settings.db_name,
        "-f",
        str(file_path),
    ]
    env = os.environ.copy()
    env["PGPASSWORD"] = settings.db_password

    try:
        subprocess.run(cmd, env=env, check=True, capture_output=True, text=True)
    except FileNotFoundError:
        raise HTTPException(status_code=500, detail={"code": 40381, "message": "未找到pg_dump命令，请在部署环境安装PostgreSQL客户端"})
    except subprocess.CalledProcessError as exc:
        raise HTTPException(status_code=500, detail={"code": 40382, "message": f"备份失败: {exc.stderr or str(exc)}"})

    size = file_path.stat().st_size if file_path.exists() else 0
    return success_response({"filename": filename, "size": size}, "数据备份成功")


@router.post("/restore")
async def restore_database(
    file: UploadFile = File(...),
    confirm: bool = Form(False),
    _: User = Depends(require_roles("admin")),
) -> dict:
    if not confirm:
        raise HTTPException(status_code=400, detail={"code": 40383, "message": "恢复操作需要confirm=true二次确认"})

    backups = _backups_dir()
    target = backups / f"restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file.filename}"
    content = await file.read()
    target.write_bytes(content)

    cmd = [
        "psql",
        "-h",
        settings.db_host,
        "-p",
        str(settings.db_port),
        "-U",
        settings.db_user,
        "-d",
        settings.db_name,
        "-f",
        str(target),
    ]
    env = os.environ.copy()
    env["PGPASSWORD"] = settings.db_password

    try:
        subprocess.run(cmd, env=env, check=True, capture_output=True, text=True)
    except FileNotFoundError:
        raise HTTPException(status_code=500, detail={"code": 40384, "message": "未找到psql命令，请在部署环境安装PostgreSQL客户端"})
    except subprocess.CalledProcessError as exc:
        raise HTTPException(status_code=500, detail={"code": 40385, "message": f"恢复失败: {exc.stderr or str(exc)}"})

    return success_response({"filename": target.name}, "数据恢复成功")


@router.get("/about")
async def about(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    uptime_seconds = int((datetime.now() - STARTED_AT).total_seconds())

    db_version = str((await db.execute(text("SELECT version()"))).scalar() or "unknown")
    redis_version = "unknown"
    try:
        redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
        info = await redis_client.info(section="server")
        redis_version = str(info.get("redis_version") or "unknown")
        await redis_client.close()
    except Exception:
        redis_version = "unknown"

    backups = []
    for item in sorted(_backups_dir().glob("*.sql"), key=lambda x: x.stat().st_mtime, reverse=True):
        stat = item.stat()
        backups.append(
            {
                "filename": item.name,
                "size": stat.st_size,
                "updated_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "download_url": f"/backups/{item.name}",
            }
        )

    return success_response(
        {
            "project_name": "AI-WAF",
            "version": "v1.0.0",
            "uptime_seconds": uptime_seconds,
            "python_version": platform.python_version(),
            "os": f"{platform.system()} {platform.release()}",
            "database_version": db_version,
            "redis_version": redis_version,
            "frontend_version": "v1.0.0",
            "backups": backups,
        }
    )


@router.get("/logs")
async def system_logs(
    level: str = Query(default="ALL"),
    keyword: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    _: User = Depends(require_roles("admin", "operator", "auditor")),
) -> dict:
    logs_dir = Path(__file__).resolve().parents[2] / "proxy" / "logs"
    if not logs_dir.exists():
        logs_dir.mkdir(parents=True, exist_ok=True)
    candidates = sorted(logs_dir.glob("*.log"), key=lambda x: x.stat().st_mtime, reverse=True)
    if not candidates:
        return success_response({"items": [], "total": 0})

    lines: list[str] = []
    for file in candidates[:3]:
        try:
            content = file.read_text(encoding="utf-8", errors="ignore").splitlines()
            lines.extend(content[-2000:])
        except Exception:
            continue

    wanted_level = str(level or "ALL").upper()
    keyword_text = str(keyword or "").lower().strip()

    filtered: list[dict] = []
    for line in lines:
        upper_line = line.upper()
        if wanted_level != "ALL" and f"[{wanted_level}]" not in upper_line:
            continue
        if keyword_text and keyword_text not in line.lower():
            continue

        level_found = "INFO"
        for item in ["ERROR", "WARNING", "INFO", "DEBUG"]:
            if f"[{item}]" in upper_line:
                level_found = item
                break

        filtered.append({"raw": line, "level": level_found})

    sliced = filtered[-limit:]
    return success_response({"items": sliced, "total": len(sliced)})
