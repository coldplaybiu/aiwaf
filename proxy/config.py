# 文件路径: proxy/config.py
import os


class Settings:
    def __init__(self) -> None:
        self.backend_api_url: str = os.getenv("BACKEND_API_URL", "http://waf-backend:8000")
        self.redis_url: str = os.getenv("REDIS_URL", "redis://waf-redis:6379/0")
        self.database_url: str = os.getenv("DATABASE_URL", "postgresql://waf:waf@waf-db:5432/ai_waf")

        self.host: str = os.getenv("PROXY_HOST", "0.0.0.0")
        self.http_port: int = int(os.getenv("PROXY_HTTP_PORT", "80"))
        self.https_port: int = int(os.getenv("PROXY_HTTPS_PORT", "443"))

        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")
        self.connection_pool_size: int = int(os.getenv("PROXY_CONNECTION_POOL_SIZE", "100"))
        self.health_check_interval: int = int(os.getenv("PROXY_HEALTH_CHECK_INTERVAL", "15"))
        self.geoip_db_path: str = os.getenv("GEOIP_DB_PATH", "./geo/GeoLite2-Country.mmdb")
        self.ip2region_db_path: str = os.getenv("IP2REGION_DB_PATH", "./geo/ip2region.xdb")
        self.trust_xff: bool = os.getenv("TRUST_XFF", "false").lower() in ("1", "true", "yes")


settings = Settings()
