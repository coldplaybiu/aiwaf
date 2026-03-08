# 文件路径: backend/database.py
from collections.abc import AsyncGenerator
from pathlib import Path

import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import get_settings

settings = get_settings()
engine = create_async_engine(settings.database_url, echo=False, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def check_table_exists(table_name: str) -> bool:
    query = text("SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name=:table_name)")
    async with engine.connect() as conn:
        result = await conn.execute(query, {"table_name": table_name})
        return bool(result.scalar())


async def init_db_if_needed() -> bool:
    exists = await check_table_exists("users")
    if exists:
        return False

    init_sql_path = Path(__file__).resolve().parents[1] / "database" / "init.sql"
    sql_text = init_sql_path.read_text(encoding="utf-8")

    conn = await asyncpg.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name,
    )
    try:
        await conn.execute(sql_text)
    finally:
        await conn.close()
    return True


async def ensure_auth_columns() -> None:
    alter_sql = [
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS status VARCHAR(16) NOT NULL DEFAULT 'active'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS login_fail_count INT NOT NULL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS locked_until TIMESTAMPTZ",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS username VARCHAR(64)",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS target_type VARCHAR(64)",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS target_id VARCHAR(64)",
    ]
    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))
        # 角色重命名: viewer -> auditor
        await conn.execute(text("UPDATE users SET role = 'auditor' WHERE role = 'viewer'"))
        # audit_logs 索引
        for idx_stmt in [
            "CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON audit_logs(created_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON audit_logs(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs(action)",
        ]:
            await conn.execute(text(idx_stmt))


async def get_users_count() -> int:
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT COUNT(1) FROM users"))
        return int(result.scalar() or 0)


async def ensure_site_certificate_columns() -> None:
    alter_sql = [
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS listen_port INT NOT NULL DEFAULT 80",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS domains_json JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS upstream_servers_json JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS ssl_enabled BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS protection_mode VARCHAR(32) NOT NULL DEFAULT 'block'",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS ai_enabled BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS request_timeout_seconds INT NOT NULL DEFAULT 15",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS read_timeout_seconds INT NOT NULL DEFAULT 30",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS write_timeout_seconds INT NOT NULL DEFAULT 30",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS max_request_body_size INT NOT NULL DEFAULT 10485760",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS http2_enabled BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS bot_protection_enabled BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS auth_challenge_enabled BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS auth_challenge_password VARCHAR(255)",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS ai_mode VARCHAR(32) NOT NULL DEFAULT 'assist'",
        "ALTER TABLE sites ADD COLUMN IF NOT EXISTS custom_headers_json JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE certificates ADD COLUMN IF NOT EXISTS fingerprint_sha256 VARCHAR(128)",
        "ALTER TABLE certificates ADD COLUMN IF NOT EXISTS san_domains_json TEXT NOT NULL DEFAULT '[]'",
        "ALTER TABLE bot_protection_config ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE bot_protection_config ADD COLUMN IF NOT EXISTS challenge_type VARCHAR(32) NOT NULL DEFAULT 'js_challenge'",
        "ALTER TABLE bot_protection_config ADD COLUMN IF NOT EXISTS challenge_ttl_seconds INT NOT NULL DEFAULT 1800",
        "ALTER TABLE bot_protection_config ADD COLUMN IF NOT EXISTS difficulty INT NOT NULL DEFAULT 3",
        "ALTER TABLE bot_protection_config ADD COLUMN IF NOT EXISTS skip_whitelist BOOLEAN NOT NULL DEFAULT TRUE",
    ]
    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))
        await conn.execute(text("ALTER TABLE sites ALTER COLUMN protection_mode SET DEFAULT 'block'"))


async def ensure_rule_columns() -> None:
    alter_sql = [
        "ALTER TABLE rules ADD COLUMN IF NOT EXISTS rule_code VARCHAR(32)",
        "ALTER TABLE rules ADD COLUMN IF NOT EXISTS detection_target_json JSONB NOT NULL DEFAULT '[\"all\"]'::jsonb",
        "ALTER TABLE rules ADD COLUMN IF NOT EXISTS match_type VARCHAR(32) NOT NULL DEFAULT 'regex'",
        "ALTER TABLE rules ADD COLUMN IF NOT EXISTS tags_json JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE rules ADD COLUMN IF NOT EXISTS is_builtin BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE rules ADD COLUMN IF NOT EXISTS hit_count INT NOT NULL DEFAULT 0",
        "ALTER TABLE rules ADD COLUMN IF NOT EXISTS last_hit_at TIMESTAMPTZ",
    ]
    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))
        await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS idx_rules_rule_code_unique ON rules(rule_code) WHERE rule_code IS NOT NULL"))


async def ensure_ip_url_list_columns() -> None:
    alter_sql = [
        "ALTER TABLE ip_blacklist ADD COLUMN IF NOT EXISTS auto_reason TEXT",
        "ALTER TABLE ip_blacklist ADD COLUMN IF NOT EXISTS auto_rule_id BIGINT",
        "ALTER TABLE url_whitelist ADD COLUMN IF NOT EXISTS match_type VARCHAR(16) NOT NULL DEFAULT 'exact'",
        "ALTER TABLE url_whitelist ADD COLUMN IF NOT EXISTS site_id BIGINT",
        "ALTER TABLE url_whitelist ADD COLUMN IF NOT EXISTS reason VARCHAR(255)",
        "ALTER TABLE url_whitelist ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT TRUE",
    ]
    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))


async def ensure_log_columns() -> None:
    alter_sql = [
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS source_country VARCHAR(2)",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS source_country_name VARCHAR(64)",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS source_province VARCHAR(32)",
        "ALTER TABLE access_logs ADD COLUMN IF NOT EXISTS source_country VARCHAR(2)",
        "ALTER TABLE access_logs ADD COLUMN IF NOT EXISTS source_country_name VARCHAR(64)",
        "ALTER TABLE access_logs ADD COLUMN IF NOT EXISTS source_province VARCHAR(32)",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS is_false_positive BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS false_positive_by BIGINT",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS false_positive_at TIMESTAMPTZ",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS detection_method VARCHAR(16)",
        "ALTER TABLE access_logs ADD COLUMN IF NOT EXISTS query_string TEXT",
        "ALTER TABLE access_logs ADD COLUMN IF NOT EXISTS headers JSONB",
        "ALTER TABLE access_logs ADD COLUMN IF NOT EXISTS request_body TEXT",
    ]
    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))
        await conn.execute(text("UPDATE attack_logs SET source_country = COALESCE(source_country, country_code)"))


async def ensure_geo_columns() -> None:
    alter_sql = [
        "ALTER TABLE geo_rules ADD COLUMN IF NOT EXISTS country_name VARCHAR(64)",
        "ALTER TABLE geo_rules ADD COLUMN IF NOT EXISTS site_id BIGINT",
        "ALTER TABLE geo_rules ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE geo_rules ADD COLUMN IF NOT EXISTS remark VARCHAR(255)",
    ]
    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))

        await conn.execute(text("UPDATE geo_rules SET country_name = COALESCE(country_name, country_code)"))
        await conn.execute(text("ALTER TABLE geo_rules ALTER COLUMN country_name SET NOT NULL"))
        await conn.execute(text("ALTER TABLE geo_rules DROP CONSTRAINT IF EXISTS geo_rules_country_code_action_key"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_geo_rules_country_site_enabled ON geo_rules(country_code, site_id, enabled)"))


async def ensure_notification_columns() -> None:
    alter_sql = [
        "ALTER TABLE alert_rules ADD COLUMN IF NOT EXISTS cooldown_seconds INT NOT NULL DEFAULT 300",
        "ALTER TABLE alert_rules ADD COLUMN IF NOT EXISTS last_triggered_at TIMESTAMPTZ",
        "ALTER TABLE notification_channels ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT TRUE",
    ]
    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))
        await conn.execute(text("UPDATE alert_rules SET cooldown_seconds = COALESCE(cooldown_seconds, 300)"))


async def ensure_block_page_columns() -> None:
    alter_sql = [
        "ALTER TABLE block_page_config ADD COLUMN IF NOT EXISTS status_code INT NOT NULL DEFAULT 403",
    ]
    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))
        await conn.execute(text("UPDATE block_page_config SET status_code = COALESCE(status_code, 403)"))


async def ensure_system_defaults() -> None:
    defaults = [
        ("admin_session_ttl", "86400", "int", "管理员会话有效期（秒）"),
        ("login_fail_threshold", "5", "int", "登录失败锁定次数"),
        ("login_fail_lock_seconds", "900", "int", "登录失败锁定时长（秒）"),
    ]
    async with engine.begin() as conn:
        for key, value, value_type, desc in defaults:
            await conn.execute(
                text(
                    """
                    INSERT INTO system_settings (setting_key, setting_value, value_type, description)
                    VALUES (:k, :v, :t, :d)
                    ON CONFLICT (setting_key) DO NOTHING
                    """
                ),
                {"k": key, "v": value, "t": value_type, "d": desc},
            )


async def ensure_ai_columns() -> None:
    alter_sql = [
        "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS type VARCHAR(32) NOT NULL DEFAULT 'online'",
        "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS api_base_url VARCHAR(1024) NOT NULL DEFAULT ''",
        "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS model_name VARCHAR(128) NOT NULL DEFAULT ''",
        "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS top_p DOUBLE PRECISION NOT NULL DEFAULT 0.9",
        "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS max_concurrency INT NOT NULL DEFAULT 5",
        "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS qps_limit INT NOT NULL DEFAULT 10",
        "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS priority INT NOT NULL DEFAULT 100",
        "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS system_prompt TEXT",
        "ALTER TABLE ai_config ADD COLUMN IF NOT EXISTS analysis_mode VARCHAR(32) NOT NULL DEFAULT 'assist'",
        "ALTER TABLE ai_config ADD COLUMN IF NOT EXISTS model_work_mode VARCHAR(32) NOT NULL DEFAULT 'single'",
        "ALTER TABLE ai_config ADD COLUMN IF NOT EXISTS decision_strategy VARCHAR(32) NOT NULL DEFAULT 'confidence'",
        "ALTER TABLE ai_config ADD COLUMN IF NOT EXISTS cache_ttl INT NOT NULL DEFAULT 300",
        "ALTER TABLE ai_config ADD COLUMN IF NOT EXISTS health_check_interval INT NOT NULL DEFAULT 30",
        "ALTER TABLE ai_config ADD COLUMN IF NOT EXISTS prompt_template TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS ai_prompt TEXT",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS ai_raw_response TEXT",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS ai_cache_hit BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE attack_logs ADD COLUMN IF NOT EXISTS ai_response_ms INT",
    ]

    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))

        async def has_column(table: str, column: str) -> bool:
            result = await conn.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND table_name = :table
                          AND column_name = :column
                    )
                    """
                ),
                {"table": table, "column": column},
            )
            return bool(result.scalar())

        if await has_column("ai_models", "model_type"):
            await conn.execute(text("UPDATE ai_models SET type = COALESCE(NULLIF(type, ''), model_type, 'online')"))
        if await has_column("ai_models", "endpoint"):
            await conn.execute(text("UPDATE ai_models SET api_base_url = COALESCE(NULLIF(api_base_url, ''), endpoint, '')"))
        if await has_column("ai_models", "provider"):
            await conn.execute(text("UPDATE ai_models SET model_name = COALESCE(NULLIF(model_name, ''), provider, name)"))

        if await has_column("ai_config", "detection_mode"):
            await conn.execute(text("UPDATE ai_config SET analysis_mode = COALESCE(NULLIF(analysis_mode, ''), detection_mode, 'assist')"))
        if await has_column("ai_config", "route_strategy"):
            await conn.execute(text("UPDATE ai_config SET model_work_mode = COALESCE(NULLIF(model_work_mode, ''), route_strategy, 'single')"))
        if await has_column("ai_config", "decision_policy"):
            await conn.execute(text("UPDATE ai_config SET decision_strategy = COALESCE(NULLIF(decision_strategy, ''), decision_policy, 'confidence')"))
        if await has_column("ai_config", "cache_ttl_seconds"):
            await conn.execute(text("UPDATE ai_config SET cache_ttl = COALESCE(cache_ttl, cache_ttl_seconds, 300)"))


async def ensure_rate_limit_columns() -> None:
    alter_sql = [
        "ALTER TABLE rate_limit_rules ADD COLUMN IF NOT EXISTS http_methods JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE rate_limit_rules ADD COLUMN IF NOT EXISTS time_window INT NOT NULL DEFAULT 60",
        "ALTER TABLE rate_limit_rules ADD COLUMN IF NOT EXISTS action VARCHAR(16) NOT NULL DEFAULT 'block'",
        "ALTER TABLE rate_limit_rules ADD COLUMN IF NOT EXISTS delay_seconds INT NOT NULL DEFAULT 3",
        "ALTER TABLE rate_limit_rules ADD COLUMN IF NOT EXISTS ban_duration INT NOT NULL DEFAULT 1800",
        "ALTER TABLE rate_limit_rules ADD COLUMN IF NOT EXISTS site_id BIGINT",
        "ALTER TABLE rate_limit_rules ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT TRUE",
    ]

    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))

        async def has_column(table: str, column: str) -> bool:
            result = await conn.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND table_name = :table
                          AND column_name = :column
                    )
                    """
                ),
                {"table": table, "column": column},
            )
            return bool(result.scalar())

        if await has_column("rate_limit_rules", "window_seconds"):
            await conn.execute(text("UPDATE rate_limit_rules SET time_window = COALESCE(time_window, window_seconds, 60)"))

        if await has_column("rate_limit_rules", "method"):
            await conn.execute(
                text(
                    """
                    UPDATE rate_limit_rules
                    SET http_methods = CASE
                        WHEN method IS NULL OR method = '' OR UPPER(method) = 'ALL' THEN '["ALL"]'::jsonb
                        ELSE to_jsonb(ARRAY[UPPER(method)])
                    END
                    WHERE http_methods = '[]'::jsonb
                    """
                )
            )

        if await has_column("rate_limit_rules", "block_seconds"):
            await conn.execute(text("UPDATE rate_limit_rules SET ban_duration = COALESCE(ban_duration, block_seconds, 1800)"))

        await conn.execute(text("UPDATE rate_limit_rules SET http_methods = '[\"ALL\"]'::jsonb WHERE http_methods = '[]'::jsonb"))


async def ensure_response_detection_columns() -> None:
    alter_sql = [
        "ALTER TABLE response_detection_rules ADD COLUMN IF NOT EXISTS description TEXT",
        "ALTER TABLE response_detection_rules ADD COLUMN IF NOT EXISTS data_type VARCHAR(32) NOT NULL DEFAULT 'custom'",
        "ALTER TABLE response_detection_rules ADD COLUMN IF NOT EXISTS mask_char VARCHAR(32) NOT NULL DEFAULT '***'",
        "ALTER TABLE response_detection_rules ADD COLUMN IF NOT EXISTS is_builtin BOOLEAN NOT NULL DEFAULT FALSE",
    ]

    async with engine.begin() as conn:
        for stmt in alter_sql:
            await conn.execute(text(stmt))

        await conn.execute(
            text(
                """
                UPDATE response_detection_rules
                SET is_builtin = true,
                    data_type = CASE
                        WHEN name ILIKE '%身份证%' THEN 'id_card'
                        WHEN name ILIKE '%手机号%' THEN 'phone'
                        WHEN name ILIKE '%银行卡%' THEN 'bank_card'
                        WHEN name ILIKE '%邮箱%' THEN 'email'
                        WHEN name ILIKE '%数据库%' THEN 'db_error'
                        WHEN name ILIKE '%路径%' THEN 'server_path'
                        WHEN name ILIKE '%堆栈%' THEN 'stack_trace'
                        ELSE data_type
                    END
                WHERE is_builtin = false
                  AND name IN (
                      '身份证号检测',
                      '手机号检测',
                      '银行卡号检测',
                      '邮箱检测',
                      '数据库错误检测',
                      '服务器路径检测',
                      '堆栈跟踪检测'
                  )
                """
            )
        )


async def ensure_auto_ban_columns() -> None:
    async with engine.begin() as conn:
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS auto_ban_policies (
                id BIGSERIAL PRIMARY KEY,
                name VARCHAR(128) NOT NULL,
                description TEXT,
                attack_types JSONB NOT NULL DEFAULT '[]'::jsonb,
                threshold INT NOT NULL DEFAULT 10,
                time_window INT NOT NULL DEFAULT 300,
                ban_duration INT NOT NULL DEFAULT 1800,
                enabled BOOLEAN NOT NULL DEFAULT TRUE,
                priority INT NOT NULL DEFAULT 100,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_auto_ban_policies_enabled ON auto_ban_policies(enabled)"
        ))
