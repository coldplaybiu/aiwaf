# 文件路径: proxy/models.py
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class BackendServer:
    host: str
    port: int
    weight: int = 1
    healthy: bool = True
    fail_count: int = 0


@dataclass
class CertificateConfig:
    id: int
    domain: str
    cert_pem: str
    key_pem: str


@dataclass
class SiteConfig:
    id: int
    name: str
    domain: str
    domains: list[str]
    upstream_url: str
    upstream_servers: list[BackendServer]
    enabled: bool
    force_https: bool
    ssl_enabled: bool
    protection_mode: str = "block"
    certificate_id: int | None = None
    request_timeout_seconds: int = 15
    read_timeout_seconds: int = 30
    write_timeout_seconds: int = 30
    max_request_body_size: int = 10 * 1024 * 1024
    http2_enabled: bool = True
    bot_protection_enabled: bool = False
    auth_challenge_enabled: bool = False
    auth_challenge_password: str | None = None
    lb_cursor: int = 0


@dataclass
class ResponseContext:
    status: int
    headers: dict
    body: bytes
    set_cookies: list[str] = field(default_factory=list)


@dataclass
class RequestContext:
    request_id: str
    client_ip: str
    method: str
    url: str
    path: str
    query_string: str
    headers: dict
    body: bytes
    site: SiteConfig
    timestamp: datetime
    matched_rules: list = field(default_factory=list)
    rule_result: str = "clean"
    ai_result: dict = field(default_factory=dict)
    action: str = "pending"
    block_reason: str = ""          # "ip_blacklist" | "ip_temp_ban" | "geo_block" 等，用于区分封禁拦截和攻击拦截
    attack_type: str = ""
    source_country: str | None = None
    source_country_name: str | None = None
    source_province: str | None = None
