import base64
import hashlib
import hmac
import json
import urllib.parse
from datetime import datetime
from email.message import EmailMessage

import aiosmtplib
import httpx
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.notification import NotificationChannel
from utils.crypto import decrypt_text, encrypt_text

SENSITIVE_KEYS = {"password", "secret", "token", "api_key", "authorization", "sign_secret", "smtp_password"}


def mask_sensitive_value(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 6:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


def encrypt_sensitive_config(config: dict) -> dict:
    result = {}
    for key, value in (config or {}).items():
        if isinstance(value, dict):
            result[key] = encrypt_sensitive_config(value)
        elif isinstance(value, list):
            result[key] = [encrypt_sensitive_config(item) if isinstance(item, dict) else item for item in value]
        elif key.lower() in SENSITIVE_KEYS and isinstance(value, str) and value and not value.startswith("enc:"):
            result[key] = f"enc:{encrypt_text(value)}"
        else:
            result[key] = value
    return result


def decrypt_sensitive_config(config: dict) -> dict:
    result = {}
    for key, value in (config or {}).items():
        if isinstance(value, dict):
            result[key] = decrypt_sensitive_config(value)
        elif isinstance(value, list):
            result[key] = [decrypt_sensitive_config(item) if isinstance(item, dict) else item for item in value]
        elif isinstance(value, str) and value.startswith("enc:"):
            try:
                result[key] = decrypt_text(value[4:])
            except Exception:
                result[key] = ""
        else:
            result[key] = value
    return result


def mask_config_for_view(config: dict) -> dict:
    plain = decrypt_sensitive_config(config)
    result = {}
    for key, value in plain.items():
        if key.lower() in SENSITIVE_KEYS and isinstance(value, str):
            result[key] = mask_sensitive_value(value)
        else:
            result[key] = value
    return result


class NotificationService:
    def __init__(self, db: AsyncSession, redis_client: Redis | None = None) -> None:
        self.db = db
        self.redis_client = redis_client

    async def get_enabled_channels(self, channel_ids: list[int] | None = None) -> list[NotificationChannel]:
        query = select(NotificationChannel).where(NotificationChannel.enabled.is_(True))
        if channel_ids:
            query = query.where(NotificationChannel.id.in_(channel_ids))
        rows = (await self.db.execute(query)).scalars().all()
        return rows

    async def send_test(self, channel: NotificationChannel) -> dict:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        payload = {
            "title": "AI-WAF 测试通知",
            "event_type": "test",
            "time": now,
            "detail": "这是一条测试通知，用于验证告警渠道是否可用。",
        }
        ok, error = await self._send(channel, payload)
        return {"success": ok, "error": error}

    async def send_alert(
        self,
        rule_id: int,
        channel_ids: list[int],
        payload: dict,
        cooldown_seconds: int = 300,
    ) -> dict:
        cooldown_key = f"alert_cooldown:{rule_id}"
        if self.redis_client is not None:
            exists = await self.redis_client.exists(cooldown_key)
            if exists:
                return {"sent": 0, "skipped": True, "reason": "cooldown"}

        channels = await self.get_enabled_channels(channel_ids)
        sent = 0
        errors: list[str] = []
        for channel in channels:
            ok, error = await self._send(channel, payload)
            if ok:
                sent += 1
            elif error:
                errors.append(f"{channel.name}: {error}")

        if sent > 0 and self.redis_client is not None:
            await self.redis_client.setex(cooldown_key, cooldown_seconds, "1")

        return {"sent": sent, "skipped": False, "errors": errors}

    async def _send(self, channel: NotificationChannel, payload: dict) -> tuple[bool, str | None]:
        try:
            channel_type = channel.channel_type.lower()
            config = decrypt_sensitive_config(channel.config or {})
            if channel_type == "email":
                await self._send_email(config, payload)
            elif channel_type == "webhook":
                await self._send_webhook(config, payload)
            elif channel_type == "wecom":
                await self._send_wecom(config, payload)
            elif channel_type == "dingtalk":
                await self._send_dingtalk(config, payload)
            else:
                return False, f"不支持的渠道类型: {channel.channel_type}"
            return True, None
        except Exception as exc:
            return False, str(exc)

    async def _send_email(self, config: dict, payload: dict) -> None:
        smtp_host = str(config.get("smtp_host") or "")
        smtp_port = int(config.get("smtp_port") or 465)
        username = str(config.get("username") or "")
        password = str(config.get("password") or "")
        sender = str(config.get("sender") or username)
        recipients = config.get("recipients") or []
        use_ssl = bool(config.get("use_ssl", True))

        if isinstance(recipients, str):
            recipients = [item.strip() for item in recipients.splitlines() if item.strip()]

        message = EmailMessage()
        message["From"] = sender
        message["To"] = ", ".join(recipients)
        message["Subject"] = str(payload.get("title") or "AI-WAF 告警")
        message.set_content(str(payload.get("detail") or ""))
        message.add_alternative(
            f"""
            <html><body>
            <h3>{payload.get('title', 'AI-WAF 告警')}</h3>
            <p><b>类型：</b>{payload.get('event_type', '-')}</p>
            <p><b>时间：</b>{payload.get('time', '-')}</p>
            <p><b>详情：</b>{payload.get('detail', '-')}</p>
            </body></html>
            """,
            subtype="html",
        )

        await aiosmtplib.send(
            message,
            hostname=smtp_host,
            port=smtp_port,
            username=username or None,
            password=password or None,
            use_tls=use_ssl,
            timeout=15,
        )

    async def _send_webhook(self, config: dict, payload: dict) -> None:
        url = str(config.get("url") or "")
        method = str(config.get("method") or "POST").upper()
        headers = config.get("headers") or {}
        template = config.get("body_template") or {
            "event_type": "{event_type}",
            "time": "{time}",
            "detail": "{detail}",
            "title": "{title}",
        }
        body_json = json.dumps(template, ensure_ascii=False)
        for key, value in payload.items():
            body_json = body_json.replace("{" + key + "}", str(value))
        data = json.loads(body_json)

        async with httpx.AsyncClient(timeout=10) as client:
            if method == "GET":
                await client.get(url, params=data, headers=headers)
            else:
                await client.post(url, json=data, headers=headers)

    async def _send_wecom(self, config: dict, payload: dict) -> None:
        url = str(config.get("webhook_url") or "")
        markdown = (
            f"**{payload.get('title', 'AI-WAF 告警')}**\n"
            f"> 类型：{payload.get('event_type', '-')}\n"
            f"> 时间：{payload.get('time', '-')}\n"
            f"> 详情：{payload.get('detail', '-') }"
        )
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(url, json={"msgtype": "markdown", "markdown": {"content": markdown}})

    async def _send_dingtalk(self, config: dict, payload: dict) -> None:
        webhook_url = str(config.get("webhook_url") or "")
        secret = str(config.get("sign_secret") or "")
        final_url = webhook_url
        if secret:
            timestamp = str(int(datetime.now().timestamp() * 1000))
            sign_raw = f"{timestamp}\n{secret}".encode("utf-8")
            signature = hmac.new(secret.encode("utf-8"), sign_raw, digestmod=hashlib.sha256).digest()
            sign = urllib.parse.quote_plus(base64.b64encode(signature))
            connector = "&" if "?" in webhook_url else "?"
            final_url = f"{webhook_url}{connector}timestamp={timestamp}&sign={sign}"

        markdown = (
            f"### {payload.get('title', 'AI-WAF 告警')}\n"
            f"- 类型：{payload.get('event_type', '-')}\n"
            f"- 时间：{payload.get('time', '-')}\n"
            f"- 详情：{payload.get('detail', '-') }"
        )
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(final_url, json={"msgtype": "markdown", "markdown": {"title": "AI-WAF 告警", "text": markdown}})
