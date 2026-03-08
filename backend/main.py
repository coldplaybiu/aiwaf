# 文件路径: backend/main.py
import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from logging.handlers import RotatingFileHandler

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# ---------- 文件日志 ----------
_log_dir = Path(__file__).resolve().parent.parent / "proxy" / "logs"
_log_dir.mkdir(parents=True, exist_ok=True)
_fmt = logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s")
_fh = RotatingFileHandler(_log_dir / "backend.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8")
_fh.setFormatter(_fmt)
_fh.setLevel(logging.INFO)
_root_logger = logging.getLogger()
_root_logger.addHandler(_fh)
_root_logger.setLevel(logging.INFO)

logger = logging.getLogger("ai_waf_backend")

from api.auth import router as auth_router
from api.ai_config import router as ai_config_router
from api.ai_logs import router as ai_logs_router
from api.ai_models import router as ai_models_router
from api.attack_logs import router as attack_logs_router
from api.access_logs import router as access_logs_router
from api.auto_ban import router as auto_ban_router
from api.bot_protection import router as bot_protection_router
from api.block_page import router as block_page_router
from api.certificates import router as certificates_router
from api.geo import router as geo_router
from api.ip_lists import router as ip_lists_router
from api.notifications import router as notifications_router
from api.rate_limit import router as rate_limit_router
from api.response_detection import router as response_detection_router
from api.rules import router as rules_router
from api.sites import router as sites_router
from api.system import router as system_router
from api.analytics import router as analytics_router
from api.dashboard import router as dashboard_router
from api.network_test import router as network_test_router
from api.url_whitelist import router as url_whitelist_router
from api.users import router as users_router
from config import get_settings
from database import (
    AsyncSessionLocal,
    engine,
    ensure_auth_columns,
    ensure_ai_columns,
    ensure_auto_ban_columns,
    ensure_block_page_columns,
    ensure_geo_columns,
    ensure_ip_url_list_columns,
    ensure_log_columns,
    ensure_notification_columns,
    ensure_rate_limit_columns,
    ensure_response_detection_columns,
    ensure_system_defaults,
    ensure_rule_columns,
    ensure_site_certificate_columns,
    get_users_count,
    init_db_if_needed,
)
from models.user import User
from services.auth_service import hash_password
from services.rule_service import import_default_rules_if_empty
from tasks.blacklist_expire import blacklist_expire_job
from tasks.alert_monitor import alert_monitor_job
from tasks.daily_report import daily_report_job
from tasks.log_cleanup import log_cleanup_job

settings = get_settings()
redis_client: Redis | None = None
blacklist_cleanup_task = None
log_cleanup_task = None
daily_report_task = None
alert_monitor_task = None


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    global redis_client, blacklist_cleanup_task, log_cleanup_task, daily_report_task, alert_monitor_task
    logger.info("WAF Backend 正在启动...")
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    logger.info("数据库连接正常")

    await init_db_if_needed()
    await ensure_auth_columns()
    await ensure_site_certificate_columns()
    await ensure_rule_columns()
    await ensure_ip_url_list_columns()
    await ensure_log_columns()
    await ensure_ai_columns()
    await ensure_rate_limit_columns()
    await ensure_response_detection_columns()
    await ensure_geo_columns()
    await ensure_notification_columns()
    await ensure_block_page_columns()
    await ensure_auto_ban_columns()
    await ensure_system_defaults()
    logger.info("数据库迁移完成")

    _ = await get_users_count()
    async with AsyncSessionLocal() as session:
        await create_default_admin(session)

    async with AsyncSessionLocal() as session:
        await import_default_rules_if_empty(session)

    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    await redis_client.ping()
    app.state.redis = redis_client
    logger.info("Redis 连接正常")

    blacklist_cleanup_task = asyncio.create_task(blacklist_expire_job(redis_client))
    log_cleanup_task = asyncio.create_task(log_cleanup_job())
    daily_report_task = asyncio.create_task(daily_report_job())
    alert_monitor_task = asyncio.create_task(alert_monitor_job())
    logger.info("后台任务已启动")
    logger.info("WAF Backend 启动完成")

    yield

    if redis_client is not None:
        await redis_client.close()
    if blacklist_cleanup_task is not None:
        blacklist_cleanup_task.cancel()
        try:
            await blacklist_cleanup_task
        except asyncio.CancelledError:
            pass
    if log_cleanup_task is not None:
        log_cleanup_task.cancel()
        try:
            await log_cleanup_task
        except asyncio.CancelledError:
            pass
    if daily_report_task is not None:
        daily_report_task.cancel()
        try:
            await daily_report_task
        except asyncio.CancelledError:
            pass
    if alert_monitor_task is not None:
        alert_monitor_task.cancel()
        try:
            await alert_monitor_task
        except asyncio.CancelledError:
            pass
    await engine.dispose()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

backups_dir = Path(__file__).resolve().parents[1] / "backups"
backups_dir.mkdir(parents=True, exist_ok=True)
app.mount("/backups", StaticFiles(directory=str(backups_dir)), name="backups")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health() -> dict:
    return success_response({"service": "backend", "status": "ok"})


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(sites_router)
app.include_router(certificates_router)
app.include_router(rules_router)
app.include_router(ip_lists_router)
app.include_router(rate_limit_router)
app.include_router(geo_router)
app.include_router(notifications_router)
app.include_router(response_detection_router)
app.include_router(block_page_router)
app.include_router(url_whitelist_router)
app.include_router(attack_logs_router)
app.include_router(access_logs_router)
app.include_router(dashboard_router)
app.include_router(analytics_router)
app.include_router(ai_models_router)
app.include_router(ai_config_router)
app.include_router(ai_logs_router)
app.include_router(bot_protection_router)
app.include_router(auto_ban_router)
app.include_router(network_test_router)
app.include_router(system_router)


async def create_default_admin(db: AsyncSession) -> None:
    exists = await db.execute(select(User).where(User.username == "admin"))
    admin_user = exists.scalar_one_or_none()
    if admin_user is not None:
        if admin_user.status == "locked" and admin_user.locked_until is None:
            admin_user.status = "active"
            admin_user.login_fail_count = 0
            await db.commit()
        return

    admin = User(
        username="admin",
        password_hash=hash_password(settings.default_admin_password),
        role="admin",
        status="active",
        login_fail_count=0,
    )
    db.add(admin)
    await db.commit()
    print("默认管理员账户已创建")


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    code = 40200
    message = str(exc.detail)
    if isinstance(exc.detail, dict):
        code = int(exc.detail.get("code", code))
        message = str(exc.detail.get("message", message))

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": code,
            "message": message,
            "data": {},
            "timestamp": datetime.now().isoformat(),
        },
    )


@app.exception_handler(Exception)
async def global_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={
            "code": 50000,
            "message": f"服务器内部错误: {str(exc)}",
            "data": {},
            "timestamp": datetime.now().isoformat(),
        },
    )
