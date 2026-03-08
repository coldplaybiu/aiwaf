-- 文件路径: database/init.sql

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(64) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'auditor',
    status VARCHAR(16) NOT NULL DEFAULT 'active',
    login_fail_count INT NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    username VARCHAR(64),
    action VARCHAR(128) NOT NULL,
    target_type VARCHAR(64),
    target_id VARCHAR(64),
    ip_address INET,
    detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON audit_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs(action);

CREATE TABLE IF NOT EXISTS certificates (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    domain VARCHAR(255) NOT NULL,
    cert_pem TEXT NOT NULL,
    key_pem TEXT NOT NULL,
    issuer VARCHAR(255),
    valid_from TIMESTAMPTZ,
    valid_to TIMESTAMPTZ,
    auto_renew BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    fingerprint_sha256 VARCHAR(128),
    san_domains_json TEXT NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sites (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(128) NOT NULL UNIQUE,
    domain VARCHAR(255) NOT NULL UNIQUE,
    upstream_url VARCHAR(1024) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    force_https BOOLEAN NOT NULL DEFAULT FALSE,
    bot_protection_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    auth_challenge_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    auth_challenge_password VARCHAR(255),
    certificate_id BIGINT REFERENCES certificates(id) ON DELETE SET NULL,
    description TEXT,
    listen_port INT NOT NULL DEFAULT 80,
    domains_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    upstream_servers_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    ssl_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    protection_mode VARCHAR(32) NOT NULL DEFAULT 'block',
    ai_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ai_mode VARCHAR(32) NOT NULL DEFAULT 'assist',
    custom_headers_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    request_timeout_seconds INT NOT NULL DEFAULT 15,
    read_timeout_seconds INT NOT NULL DEFAULT 30,
    write_timeout_seconds INT NOT NULL DEFAULT 30,
    max_request_body_size INT NOT NULL DEFAULT 10485760,
    http2_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rules (
    id BIGSERIAL PRIMARY KEY,
    rule_code VARCHAR(32) UNIQUE,
    name VARCHAR(128) NOT NULL,
    category VARCHAR(64) NOT NULL,
    pattern TEXT NOT NULL,
    match_type VARCHAR(32) NOT NULL DEFAULT 'regex',
    action VARCHAR(16) NOT NULL DEFAULT 'block',
    severity VARCHAR(16) NOT NULL DEFAULT 'medium',
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    priority INT NOT NULL DEFAULT 100,
    description TEXT,
    detection_target_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    tags_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_builtin BOOLEAN NOT NULL DEFAULT FALSE,
    hit_count INT NOT NULL DEFAULT 0,
    last_hit_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rules_category_enabled ON rules(category, enabled);
CREATE INDEX IF NOT EXISTS idx_rules_priority ON rules(priority);

CREATE TABLE IF NOT EXISTS ip_blacklist (
    id BIGSERIAL PRIMARY KEY,
    ip_cidr CIDR NOT NULL UNIQUE,
    reason VARCHAR(255),
    expires_at TIMESTAMPTZ,
    source VARCHAR(64) NOT NULL DEFAULT 'manual',
    auto_reason TEXT,
    auto_rule_id BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ip_blacklist_expires_at ON ip_blacklist(expires_at);

CREATE TABLE IF NOT EXISTS ip_whitelist (
    id BIGSERIAL PRIMARY KEY,
    ip_cidr CIDR NOT NULL UNIQUE,
    remark VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ip_whitelist_ip_cidr ON ip_whitelist(ip_cidr);

CREATE TABLE IF NOT EXISTS url_whitelist (
    id BIGSERIAL PRIMARY KEY,
    path_pattern VARCHAR(1024) NOT NULL UNIQUE,
    method VARCHAR(16) NOT NULL DEFAULT 'ALL',
    match_type VARCHAR(16) NOT NULL DEFAULT 'exact',
    site_id BIGINT REFERENCES sites(id) ON DELETE SET NULL,
    reason VARCHAR(255),
    remark VARCHAR(255),
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rate_limit_rules (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    path_pattern VARCHAR(1024) NOT NULL DEFAULT '*',
    http_methods JSONB NOT NULL DEFAULT '["ALL"]'::jsonb,
    time_window INT NOT NULL DEFAULT 60,
    max_requests INT NOT NULL DEFAULT 100,
    action VARCHAR(16) NOT NULL DEFAULT 'block',
    delay_seconds INT NOT NULL DEFAULT 3,
    ban_duration INT NOT NULL DEFAULT 1800,
    site_id BIGINT REFERENCES sites(id) ON DELETE SET NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS geo_rules (
    id BIGSERIAL PRIMARY KEY,
    country_code CHAR(2) NOT NULL,
    country_name VARCHAR(64) NOT NULL,
    action VARCHAR(16) NOT NULL DEFAULT 'block',
    site_id BIGINT REFERENCES sites(id) ON DELETE CASCADE,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    remark VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_geo_rules_country_enabled ON geo_rules(country_code, enabled);
CREATE INDEX IF NOT EXISTS idx_geo_rules_country_site_enabled ON geo_rules(country_code, site_id, enabled);

CREATE TABLE IF NOT EXISTS ai_models (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(128) NOT NULL UNIQUE,
    type VARCHAR(32) NOT NULL DEFAULT 'online',
    api_base_url VARCHAR(1024) NOT NULL,
    model_name VARCHAR(128) NOT NULL,
    api_key_encrypted TEXT,
    max_tokens INT NOT NULL DEFAULT 1024,
    temperature NUMERIC(3, 2) NOT NULL DEFAULT 0.10,
    top_p NUMERIC(3, 2) NOT NULL DEFAULT 0.90,
    timeout_seconds INT NOT NULL DEFAULT 30,
    max_concurrency INT NOT NULL DEFAULT 5,
    qps_limit INT NOT NULL DEFAULT 10,
    priority INT NOT NULL DEFAULT 100,
    system_prompt TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_config (
    id BIGSERIAL PRIMARY KEY,
    analysis_mode VARCHAR(32) NOT NULL DEFAULT 'assist',
    model_work_mode VARCHAR(32) NOT NULL DEFAULT 'single',
    decision_strategy VARCHAR(32) NOT NULL DEFAULT 'confidence',
    confidence_threshold NUMERIC(3, 2) NOT NULL DEFAULT 0.70,
    cache_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    cache_ttl INT NOT NULL DEFAULT 300,
    health_check_interval INT NOT NULL DEFAULT 30,
    prompt_template TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS attack_logs (
    id BIGSERIAL PRIMARY KEY,
    request_id UUID NOT NULL DEFAULT gen_random_uuid(),
    site_id BIGINT REFERENCES sites(id) ON DELETE SET NULL,
    source_ip INET NOT NULL,
    source_country CHAR(2),
    source_country_name VARCHAR(64),
    source_province VARCHAR(32),
    country_code CHAR(2),
    method VARCHAR(16) NOT NULL,
    host VARCHAR(255),
    path TEXT NOT NULL,
    query_string TEXT,
    headers JSONB NOT NULL DEFAULT '{}'::jsonb,
    request_body TEXT,
    matched_rule_id BIGINT REFERENCES rules(id) ON DELETE SET NULL,
    ai_model VARCHAR(128),
    ai_score NUMERIC(5, 4),
    ai_prompt TEXT,
    ai_raw_response TEXT,
    ai_cache_hit BOOLEAN NOT NULL DEFAULT FALSE,
    ai_response_ms INT,
    attack_type VARCHAR(64),
    action VARCHAR(16) NOT NULL,
    detection_method VARCHAR(16),
    reason TEXT,
    status_code INT,
    latency_ms INT,
    is_false_positive BOOLEAN NOT NULL DEFAULT FALSE,
    false_positive_by BIGINT,
    false_positive_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_attack_logs_created_at ON attack_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_attack_logs_source_ip ON attack_logs(source_ip);
CREATE INDEX IF NOT EXISTS idx_attack_logs_site_id_created_at ON attack_logs(site_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_attack_logs_attack_type ON attack_logs(attack_type);
CREATE INDEX IF NOT EXISTS idx_attack_logs_action ON attack_logs(action);
CREATE INDEX IF NOT EXISTS idx_attack_logs_request_id ON attack_logs(request_id);

CREATE TABLE IF NOT EXISTS access_logs (
    id BIGSERIAL PRIMARY KEY,
    request_id UUID NOT NULL DEFAULT gen_random_uuid(),
    site_id BIGINT REFERENCES sites(id) ON DELETE SET NULL,
    source_ip INET NOT NULL,
    source_country CHAR(2),
    source_country_name VARCHAR(64),
    source_province VARCHAR(32),
    method VARCHAR(16) NOT NULL,
    host VARCHAR(255),
    path TEXT NOT NULL,
    query_string TEXT,
    headers JSONB,
    request_body TEXT,
    status_code INT,
    bytes_sent BIGINT,
    upstream_time_ms INT,
    total_time_ms INT,
    user_agent TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_access_logs_created_at ON access_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_access_logs_site_id_created_at ON access_logs(site_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_access_logs_source_ip ON access_logs(source_ip);

CREATE TABLE IF NOT EXISTS response_detection_rules (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(128) NOT NULL UNIQUE,
    description TEXT,
    pattern TEXT NOT NULL,
    data_type VARCHAR(32) NOT NULL DEFAULT 'custom',
    level VARCHAR(16) NOT NULL DEFAULT 'high',
    action VARCHAR(16) NOT NULL DEFAULT 'mask',
    mask_char VARCHAR(32) NOT NULL DEFAULT '***',
    is_builtin BOOLEAN NOT NULL DEFAULT FALSE,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    priority INT NOT NULL DEFAULT 100,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bot_protection_config (
    id BIGSERIAL PRIMARY KEY,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    challenge_type VARCHAR(32) NOT NULL DEFAULT 'js_challenge',
    challenge_ttl_seconds INT NOT NULL DEFAULT 1800,
    difficulty INT NOT NULL DEFAULT 3,
    skip_whitelist BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notification_channels (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    channel_type VARCHAR(32) NOT NULL,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS alert_rules (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    severity VARCHAR(16) NOT NULL DEFAULT 'high',
    threshold_count INT NOT NULL DEFAULT 10,
    window_seconds INT NOT NULL DEFAULT 60,
    cooldown_seconds INT NOT NULL DEFAULT 300,
    channel_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    last_triggered_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS block_page_config (
    id BIGSERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    html_content TEXT NOT NULL,
    support_email VARCHAR(255),
    support_phone VARCHAR(64),
    status_code INT NOT NULL DEFAULT 403,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS system_settings (
    id BIGSERIAL PRIMARY KEY,
    setting_key VARCHAR(128) NOT NULL UNIQUE,
    setting_value TEXT NOT NULL,
    value_type VARCHAR(16) NOT NULL DEFAULT 'string',
    description VARCHAR(255),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO system_settings (setting_key, setting_value, value_type, description)
VALUES
    ('log_retention_days', '90', 'int', '日志保留天数'),
    ('access_log_enabled', 'true', 'bool', '是否开启访问日志'),
    ('attack_log_enabled', 'true', 'bool', '是否开启攻击日志'),
    ('auto_ban_enabled', 'true', 'bool', '是否自动封禁高风险IP'),
    ('auto_ban_threshold', '20', 'int', '自动封禁阈值（次/分钟）'),
    ('auto_ban_duration_seconds', '3600', 'int', '自动封禁时长（秒）'),
    ('timezone', 'Asia/Shanghai', 'string', '系统时区'),
    ('maintenance_mode', 'false', 'bool', '维护模式开关'),
    ('security_level', 'balanced', 'string', '安全等级'),
    ('response_detect_max_size', '1048576', 'int', '响应体检测最大字节数'),
    ('response_5xx_alert_threshold', '100', 'int', '5xx错误告警阈值（每分钟）'),
    ('hide_server_header', 'true', 'bool', '是否隐藏Server等响应头'),
    ('admin_session_ttl', '86400', 'int', '管理员会话有效期（秒）'),
    ('login_fail_threshold', '5', 'int', '登录失败锁定次数'),
    ('login_fail_lock_seconds', '900', 'int', '登录失败锁定时长（秒）')
ON CONFLICT (setting_key) DO NOTHING;

INSERT INTO ai_config (
    id,
    analysis_mode,
    model_work_mode,
    decision_strategy,
    confidence_threshold,
    cache_enabled,
    cache_ttl,
    health_check_interval,
    prompt_template,
    updated_at
)
VALUES (
    1,
    'assist',
    'single',
    'confidence',
    0.70,
    TRUE,
    300,
    1800,
    $$Classify this HTTP request. Detect: SQLi, XSS, CMDi, CodeInject, PathTraversal, LFI/RFI, SSRF, XXE, SSTI, NoSQLi, Deserialization, WebShell, SensitiveFile, Scanner.

Rules:
- Judge by parameter VALUES, not URL path names
- Normal values (id=1, page=2) are benign
- Check URL/Base64/Hex encoded payloads
- If rule_engine flagged suspicious, scrutinize carefully
- When uncertain, prefer block over allow

Output JSON:
{"is_malicious":bool,"threat_type":"威胁类型/无","confidence":0.0-1.0,"reason":"中文原因","suggested_action":"block/allow/monitor"}

Request:
{method} {url}
Headers:{headers}
Body:{body}
Rule:{rule_engine_result}
5minReqs:{request_count_5min}$$,
    NOW()
)
ON CONFLICT (id) DO UPDATE SET
    analysis_mode = EXCLUDED.analysis_mode,
    model_work_mode = EXCLUDED.model_work_mode,
    decision_strategy = EXCLUDED.decision_strategy,
    confidence_threshold = EXCLUDED.confidence_threshold,
    cache_enabled = EXCLUDED.cache_enabled,
    cache_ttl = EXCLUDED.cache_ttl,
    health_check_interval = EXCLUDED.health_check_interval,
    prompt_template = EXCLUDED.prompt_template,
    updated_at = NOW();

INSERT INTO block_page_config (id, title, html_content, support_email, support_phone, status_code, updated_at)
VALUES (
    1,
    '请求已被AI-WAF拦截',
    '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>访问受限</title><style>body{margin:0;font-family:Arial,\"Microsoft YaHei\",sans-serif;background:linear-gradient(135deg,#6d28d9,#9333ea,#c084fc);color:#fff;display:flex;align-items:center;justify-content:center;min-height:100vh}.card{background:rgba(255,255,255,.12);backdrop-filter:blur(8px);padding:36px;border-radius:16px;max-width:640px;text-align:center;box-shadow:0 18px 40px rgba(0,0,0,.25)}.shield{font-size:56px;line-height:1;margin-bottom:12px}.hint{opacity:.92;line-height:1.8}</style></head><body><div class="card"><div class="shield">🛡️</div><h1>请求已被安全策略拦截</h1><p class="hint">系统检测到当前请求存在潜在风险，为保护站点安全已终止访问。</p><p class="hint">如需申诉，请联系管理员并提供请求时间与来源IP。</p></div></body></html>',
    'security@example.com',
    '400-800-1234',
    403,
    NOW()
)
ON CONFLICT (id) DO UPDATE SET
    title = EXCLUDED.title,
    html_content = EXCLUDED.html_content,
    support_email = EXCLUDED.support_email,
    support_phone = EXCLUDED.support_phone,
    status_code = EXCLUDED.status_code,
    updated_at = NOW();

INSERT INTO bot_protection_config (
    id,
    enabled,
    challenge_type,
    challenge_ttl_seconds,
    difficulty,
    skip_whitelist,
    updated_at
)
VALUES (
    1,
    TRUE,
    'js_challenge',
    1800,
    3,
    TRUE,
    NOW()
)
ON CONFLICT (id) DO UPDATE SET
    enabled = EXCLUDED.enabled,
    challenge_type = EXCLUDED.challenge_type,
    challenge_ttl_seconds = EXCLUDED.challenge_ttl_seconds,
    difficulty = EXCLUDED.difficulty,
    skip_whitelist = EXCLUDED.skip_whitelist,
    updated_at = NOW();

INSERT INTO response_detection_rules (name, description, pattern, data_type, level, action, mask_char, is_builtin, enabled, priority)
VALUES
    ('身份证号检测', '检测可能泄露的中国居民身份证号码', '(?<!\\d)(?:\\d{17}[\\dXx]|\\d{15})(?!\\d)', 'id_card', 'high', 'mask', '*', TRUE, TRUE, 10),
    ('手机号检测', '检测可能泄露的中国大陆手机号', '(?<!\\d)(?:1[3-9]\\d{9})(?!\\d)', 'phone', 'high', 'mask', '*', TRUE, TRUE, 20),
    ('银行卡号检测', '检测可能泄露的银行卡号', '(?<!\\d)(?:\\d{16}|\\d{19})(?!\\d)', 'bank_card', 'high', 'mask', '*', TRUE, TRUE, 30),
    ('邮箱检测', '检测邮箱地址信息', '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}', 'email', 'medium', 'mask', '*', TRUE, TRUE, 40),
    ('数据库错误检测', '检测数据库报错信息', '(?i)(sql syntax|mysql_fetch|postgresql|odbc|sqlite error|ORA-\\d{5})', 'db_error', 'high', 'block', '*', TRUE, TRUE, 50),
    ('服务器路径检测', '检测服务器路径泄露', '(?i)([A-Z]:\\\\[^\\s\"\'']+|/var/www/|/etc/passwd|/usr/local/)', 'server_path', 'high', 'mask', '*', TRUE, TRUE, 60),
    ('堆栈跟踪检测', '检测应用堆栈跟踪信息', '(?i)(traceback\\s*\\(most recent call last\\)|at\\s+[\\w.$]+\\([\\w.:]+:\\d+\\)|Exception in thread)', 'stack_trace', 'high', 'mask', '*', TRUE, TRUE, 70)
ON CONFLICT (name) DO NOTHING;

-- 自动封禁策略表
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
);

CREATE INDEX IF NOT EXISTS idx_auto_ban_policies_enabled ON auto_ban_policies(enabled);
