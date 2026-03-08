# 文件路径: proxy/ai/prompt_builder.py
import html
import json
import re
from dataclasses import dataclass
from urllib.parse import parse_qs

import asyncpg
import redis.asyncio as redis

from models import RequestContext


DEFAULT_PROMPT_TEMPLATE = """Classify this HTTP request. Detect: SQLi, XSS, CMDi, CodeInject, PathTraversal, LFI/RFI, SSRF, XXE, SSTI, NoSQLi, Deserialization, WebShell, SensitiveFile, Scanner.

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
5minReqs:{request_count_5min}"""


class _SafeMap(dict):
    def __missing__(self, key: str) -> str:
        return ""


def _render_template(template: str, variables: dict) -> str:
    """安全渲染模板：只替换已知变量占位符，其余花括号原样保留"""
    known_keys = set(variables.keys())

    def _replacer(m: re.Match) -> str:
        key = m.group(1)
        if key in known_keys:
            return str(variables[key])
        return m.group(0)

    return re.sub(r"\{(\w+)\}", _replacer, template)


@dataclass
class PromptBuildResult:
    prompt: str
    variables: dict


class PromptBuilder:
    """Prompt构造器"""

    def __init__(self, db_pool: asyncpg.Pool, redis_client: redis.Redis):
        self.db_pool = db_pool
        self.redis_client = redis_client

    @staticmethod
    def _sanitize_text(value: str, max_len: int = 2000) -> str:
        cleaned = value.replace("```", "` ` `")
        cleaned = cleaned.replace("{", "{{").replace("}", "}}")
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", cleaned)
        escaped = html.escape(cleaned)
        if len(escaped) > max_len:
            return f"{escaped[:max_len]}...[已截断]"
        return escaped

    def _extract_headers(self, request: RequestContext) -> str:
        ua = request.headers.get("User-Agent", "")
        referer = request.headers.get("Referer", "")
        content_type = request.headers.get("Content-Type", "")
        cookie = request.headers.get("Cookie", "")
        auth_exists = "存在" if request.headers.get("Authorization") else "不存在"
        # Keep cookie names for AI analysis, mask values to prevent session leakage
        if cookie:
            parts = []
            for part in cookie.split(";"):
                part = part.strip()
                if "=" in part:
                    name, _ = part.split("=", 1)
                    parts.append(f"{name.strip()}=***")
                else:
                    parts.append(part)
            cookie_masked = "; ".join(parts)
        else:
            cookie_masked = ""

        headers = {
            "User-Agent": ua,
            "Referer": referer,
            "Content-Type": content_type,
            "Cookie": cookie_masked,
            "Authorization": auth_exists,
        }
        return self._sanitize_text(json.dumps(headers, ensure_ascii=False))

    def _extract_body(self, request: RequestContext) -> str:
        if not request.body:
            return ""

        content_type = request.headers.get("Content-Type", "").lower()
        body_text = request.body.decode("utf-8", errors="ignore")

        if "application/json" in content_type:
            try:
                obj = json.loads(body_text)
                return self._sanitize_text(json.dumps(obj, ensure_ascii=False))
            except Exception:
                return self._sanitize_text(body_text)

        if "application/x-www-form-urlencoded" in content_type:
            parsed = parse_qs(body_text, keep_blank_values=True)
            return self._sanitize_text(json.dumps(parsed, ensure_ascii=False))

        if "multipart/form-data" in content_type:
            file_names = re.findall(r'filename="([^"]+)"', body_text)
            mime_types = re.findall(r"Content-Type:\s*([^\r\n]+)", body_text, flags=re.IGNORECASE)
            info = {
                "upload_files": file_names[:20],
                "mime_types": mime_types[:20],
            }
            return self._sanitize_text(json.dumps(info, ensure_ascii=False))

        return self._sanitize_text(body_text)

    async def _get_request_count_5min(self, client_ip: str) -> int:
        keys = [
            f"rate_limit:ip:{client_ip}:5m",
            f"requests:ip:{client_ip}:5m",
            f"ip:req:{client_ip}:5m",
        ]
        for key in keys:
            value = await self.redis_client.get(key)
            if value and str(value).isdigit():
                return int(value)
        return 0

    async def _get_prompt_template(self) -> str:
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow("SELECT prompt_template FROM ai_config WHERE id = 1")
        if row and row.get("prompt_template"):
            return str(row["prompt_template"])
        return DEFAULT_PROMPT_TEMPLATE

    async def build(self, request: RequestContext) -> PromptBuildResult:
        full_url = request.url
        if request.query_string:
            full_url = f"{request.url}?{request.query_string}" if "?" not in request.url else request.url

        variables = {
            "method": self._sanitize_text(request.method),
            "url": self._sanitize_text(full_url),
            "headers": self._extract_headers(request),
            "body": self._extract_body(request),
            "client_ip": self._sanitize_text(request.client_ip),
            "rule_engine_result": self._sanitize_text(request.rule_result),
            "request_count_5min": await self._get_request_count_5min(request.client_ip),
        }

        template = await self._get_prompt_template()
        prompt = _render_template(template, variables)
        return PromptBuildResult(prompt=prompt, variables=variables)
