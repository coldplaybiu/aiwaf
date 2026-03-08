# 文件路径: backend/models/__init__.py
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from .access_log import AccessLog  # noqa: E402,F401
from .auto_ban_policy import AutoBanPolicy  # noqa: E402,F401
from .ai_config import AIConfig  # noqa: E402,F401
from .ai_model import AIModel  # noqa: E402,F401
from .alert_rule import AlertRule  # noqa: E402,F401
from .attack_log import AttackLog  # noqa: E402,F401
from .audit_log import AuditLog  # noqa: E402,F401
from .block_page import BlockPageConfig  # noqa: E402,F401
from .bot_protection import BotProtectionConfig  # noqa: E402,F401
from .certificate import Certificate  # noqa: E402,F401
from .geo_rule import GeoRule  # noqa: E402,F401
from .ip_list import IPBlacklist, IPWhitelist  # noqa: E402,F401
from .notification import NotificationChannel  # noqa: E402,F401
from .rate_limit import RateLimitRule  # noqa: E402,F401
from .response_detection import ResponseDetectionRule  # noqa: E402,F401
from .rule import Rule  # noqa: E402,F401
from .site import Site  # noqa: E402,F401
from .system_setting import SystemSetting  # noqa: E402,F401
from .user import User  # noqa: E402,F401
from .url_whitelist import URLWhitelist  # noqa: E402,F401
