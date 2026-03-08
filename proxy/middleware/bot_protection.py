# 文件路径: proxy/middleware/bot_protection.py
import asyncio
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import urlparse

import asyncpg
import redis.asyncio as redis
from aiohttp import web

from config import settings
from middleware import BaseMiddleware
from models import RequestContext, ResponseContext


class BotProtectionMiddleware(BaseMiddleware):
    def __init__(self, db_pool: asyncpg.Pool):
        self.db_pool = db_pool
        self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
        self.cached_config = {
            "enabled": True,
            "challenge_type": "js_challenge",
            "token_ttl": 1800,
            "difficulty": 3,
        }
        self.cached_at = 0.0

    async def startup(self) -> None:
        await self.reload_config(force=True)

    async def shutdown(self) -> None:
        await self.redis_client.close()

    async def reload_config(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self.cached_at < 10:
            return

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT COALESCE(enabled, true) AS enabled,
                       COALESCE(challenge_type, 'js_challenge') AS challenge_type,
                       COALESCE(challenge_ttl_seconds, 1800) AS challenge_ttl_seconds,
                       COALESCE(difficulty, 3) AS difficulty
                FROM bot_protection_config
                WHERE id = 1
                """
            )

        if row is not None:
            self.cached_config = {
                "enabled": bool(row["enabled"]),
                "challenge_type": str(row["challenge_type"]),
                "token_ttl": int(row["challenge_ttl_seconds"]),
                "difficulty": max(1, min(5, int(row["difficulty"]))),
            }
        self.cached_at = now

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _compute_pow(value: str, loops: int) -> str:
        """在线程池中执行的 CPU 密集型 PoW 计算，避免阻塞 event loop"""
        for _ in range(max(1, loops)):
            value = hashlib.sha256(value.encode("utf-8")).hexdigest()
        return value

    @staticmethod
    def _safe_return_url(raw: object) -> str:
        """校验return_url防止开放重定向，只保留路径+查询部分"""
        url = str(raw or "/")
        parsed = urlparse(url)
        if parsed.scheme or parsed.netloc:
            # 有 scheme 或 netloc 时提取路径部分，防止开放重定向
            path = parsed.path or "/"
            if parsed.query:
                path = f"{path}?{parsed.query}"
            return path
        if url.startswith("//"):
            return "/"
        return url

    async def _is_verified(self, request: RequestContext) -> bool:
        cookie = request.headers.get("Cookie", "")
        token = None
        for part in cookie.split(";"):
            if "=" not in part:
                continue
            key, value = part.strip().split("=", 1)
            if key == "waf_verified":
                token = value
                break

        if not token:
            return False

        token_hash = self._hash_token(token)
        stored_ip = await self.redis_client.get(f"bot_token:{token_hash}")
        if not stored_ip:
            return False
        return hmac.compare_digest(stored_ip, request.client_ip)

    async def _create_challenge(self, request: RequestContext, challenge_type: str) -> dict:
        challenge_id = secrets.token_urlsafe(18)
        a = secrets.randbelow(8) + 2
        b = secrets.randbelow(8) + 2
        answer = a + b

        difficulty = int(self.cached_config.get("difficulty", 3))
        loops = 20000 * difficulty
        return_url = request.url

        challenge_data = {
            "type": challenge_type,
            "answer": str(answer),
            "ip": request.client_ip,
            "return_url": return_url,
            "difficulty": difficulty,
            "loops": loops,
            "created_at": int(time.time()),
            "site_id": request.site.id,
        }
        await self.redis_client.setex(
            f"bot_challenge:{challenge_id}",
            300,
            json.dumps(challenge_data, ensure_ascii=False),
        )

        return {
            "challenge_id": challenge_id,
            "a": a,
            "b": b,
            "loops": loops,
            "return_url": return_url,
            "difficulty": difficulty,
        }

    @staticmethod
    def _response_html(content: str) -> ResponseContext:
        return ResponseContext(
            status=200,
            headers={"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"},
            body=content.encode("utf-8"),
        )

    async def _build_js_challenge_page(self, request: RequestContext) -> ResponseContext:
        challenge = await self._create_challenge(request, "js_challenge")
        html = f"""
<!doctype html>
<html lang=\"zh-CN\">
<head>
  <meta charset=\"UTF-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
  <title>浏览器验证中</title>
  <style>
    body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; background:linear-gradient(135deg,#111827,#1f2937,#374151); color:#fff; font-family:Arial,"Microsoft YaHei",sans-serif; }}
    .card {{ width:min(92vw,560px); padding:28px; border-radius:14px; background:rgba(255,255,255,.08); backdrop-filter:blur(8px); box-shadow:0 12px 30px rgba(0,0,0,.35); }}
    .spinner {{ width:42px; height:42px; border:4px solid rgba(255,255,255,.35); border-top-color:#60a5fa; border-radius:50%; animation:spin 1s linear infinite; margin:0 auto 14px; }}
    @keyframes spin {{ to {{ transform:rotate(360deg); }} }}
    .tip {{ color:#d1d5db; line-height:1.8; text-align:center; }}
  </style>
</head>
<body>
  <div class=\"card\">
    <div class=\"spinner\"></div>
    <h2 style=\"text-align:center;margin:0 0 8px\">正在验证您的浏览器，请稍候...</h2>
    <p class=\"tip\">挑战难度：{challenge['difficulty']}，请勿关闭页面。</p>
    <p id=\"status\" class=\"tip\">验证中...</p>
  </div>
<script>
(async () => {{
  const challengeId = {json.dumps(challenge['challenge_id'])};
  const returnUrl = {json.dumps(challenge['return_url'])};
  const loops = {challenge['loops']};
  const answer = String({challenge['a']} + {challenge['b']});

  async function sha256Hex(text) {{
    const data = new TextEncoder().encode(text);
    const hash = await crypto.subtle.digest('SHA-256', data);
    return Array.from(new Uint8Array(hash)).map((b) => b.toString(16).padStart(2, '0')).join('');
  }}

  try {{
    let value = challengeId + ':' + answer;
    for (let i = 0; i < loops; i++) {{
      value = await sha256Hex(value);
    }}

    const resp = await fetch('/_waf/verify/js', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ challenge_id: challengeId, result_hash: value, return_url: returnUrl }})
    }});

    const data = await resp.json();
    if (data && data.code === 0) {{
      location.href = data.data.redirect || returnUrl;
      return;
    }}
    document.getElementById('status').innerText = data.message || '验证失败，请刷新重试';
  }} catch (err) {{
    document.getElementById('status').innerText = '验证异常，请刷新重试';
  }}
}})();
</script>
</body>
</html>
"""
        return self._response_html(html)

    async def _build_captcha_page(self, request: RequestContext) -> ResponseContext:
        challenge = await self._create_challenge(request, "captcha")
        html = f"""
<!doctype html>
<html lang=\"zh-CN\">
<head>
  <meta charset=\"UTF-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
  <title>验证码验证</title>
  <style>
    body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; background:#111827; color:#fff; font-family:Arial,"Microsoft YaHei",sans-serif; }}
    .card {{ width:min(92vw,520px); padding:24px; border-radius:14px; background:#1f2937; }}
    input {{ width:100%; margin-top:10px; padding:10px; border-radius:8px; border:1px solid #374151; background:#0b1220; color:#fff; }}
    button {{ margin-top:12px; padding:10px 16px; border-radius:8px; border:0; background:#2563eb; color:#fff; cursor:pointer; }}
  </style>
</head>
<body>
  <div class=\"card\">
    <h2 style=\"margin-top:0\">请完成验证码验证</h2>
    <p>请计算：<strong>{challenge['a']} + {challenge['b']} = ?</strong></p>
    <input id=\"answer\" placeholder=\"请输入答案\" />
    <button id=\"submitBtn\">提交验证</button>
    <p id=\"status\" style=\"color:#fca5a5\"></p>
  </div>
<script>
const challengeId = {json.dumps(challenge['challenge_id'])};
const returnUrl = {json.dumps(challenge['return_url'])};
document.getElementById('submitBtn').onclick = async () => {{
  const answer = document.getElementById('answer').value.trim();
  const resp = await fetch('/_waf/verify/captcha', {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json' }},
    body: JSON.stringify({{ challenge_id: challengeId, answer, return_url: returnUrl }})
  }});
  const data = await resp.json();
  if (data && data.code === 0) {{
    location.href = data.data.redirect || returnUrl;
    return;
  }}
  document.getElementById('status').innerText = data.message || '验证失败';
}};
</script>
</body>
</html>
"""
        return self._response_html(html)

    async def _build_auth_page(self, request: RequestContext) -> ResponseContext:
        challenge = await self._create_challenge(request, "auth")
        html = f"""
<!doctype html>
<html lang=\"zh-CN\">
<head>
  <meta charset=\"UTF-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
  <title>认证挑战</title>
  <style>
    body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; background:#0f172a; color:#fff; font-family:Arial,"Microsoft YaHei",sans-serif; }}
    .card {{ width:min(92vw,520px); padding:24px; border-radius:14px; background:#1e293b; }}
    input {{ width:100%; margin-top:10px; padding:10px; border-radius:8px; border:1px solid #334155; background:#0b1220; color:#fff; }}
    button {{ margin-top:12px; padding:10px 16px; border-radius:8px; border:0; background:#7c3aed; color:#fff; cursor:pointer; }}
  </style>
</head>
<body>
  <div class=\"card\">
    <h2 style=\"margin-top:0\">请输入访问认证密码</h2>
    <input id=\"password\" type=\"password\" placeholder=\"请输入密码\" />
    <button id=\"submitBtn\">验证并继续</button>
    <p id=\"status\" style=\"color:#fca5a5\"></p>
  </div>
<script>
const challengeId = {json.dumps(challenge['challenge_id'])};
const returnUrl = {json.dumps(challenge['return_url'])};
document.getElementById('submitBtn').onclick = async () => {{
  const password = document.getElementById('password').value;
  const resp = await fetch('/_waf/verify/auth', {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json' }},
    body: JSON.stringify({{ challenge_id: challengeId, password, return_url: returnUrl }})
  }});
  const data = await resp.json();
  if (data && data.code === 0) {{
    location.href = data.data.redirect || returnUrl;
    return;
  }}
  document.getElementById('status').innerText = data.message || '验证失败';
}};
</script>
</body>
</html>
"""
        return self._response_html(html)

    async def _issue_token_response(self, ip: str, return_url: str, ttl: int, *, is_https: bool = False) -> web.Response:
        token = secrets.token_urlsafe(32)
        token_hash = self._hash_token(token)
        await self.redis_client.setex(f"bot_token:{token_hash}", ttl, ip)

        response = web.json_response(
            {
                "code": 0,
                "message": "success",
                "data": {"verified": True, "redirect": return_url},
                "timestamp": int(time.time()),
            }
        )
        response.set_cookie(
            "waf_verified",
            token,
            max_age=ttl,
            path="/",
            secure=is_https,
            httponly=True,
            samesite="Lax",
        )
        return response

    async def _read_challenge(self, challenge_id: str) -> dict | None:
        raw = await self.redis_client.get(f"bot_challenge:{challenge_id}")
        if not raw:
            return None
        try:
            return json.loads(raw)
        except Exception:
            return None

    async def handle_verify(self, request: web.Request) -> web.Response:
        await self.reload_config()

        if request.path == "/_waf/verify/js":
            return await self._handle_verify_js(request)
        if request.path == "/_waf/verify/captcha":
            return await self._handle_verify_captcha(request)
        if request.path == "/_waf/verify/auth":
            return await self._handle_verify_auth(request)

        return web.json_response({"code": 404, "message": "not found", "data": {}}, status=404)

    def _resolve_verify_ip(self, request: web.Request) -> str:
        """从验证请求中提取客户端IP，与代理Handler的_resolve_client_ip保持一致"""
        ip = request.remote or "0.0.0.0"
        if settings.trust_xff:
            xff = request.headers.get("X-Forwarded-For", "")
            if xff:
                ip = xff.split(",")[0].strip()
        return ip

    async def _handle_verify_js(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"code": 40295, "message": "请求格式错误", "data": {}}, status=400)
        challenge_id = str(data.get("challenge_id", ""))
        result_hash = str(data.get("result_hash", ""))
        return_url = self._safe_return_url(data.get("return_url", "/"))

        challenge = await self._read_challenge(challenge_id)
        if not challenge or challenge.get("type") != "js_challenge":
            return web.json_response({"code": 40296, "message": "挑战已失效", "data": {}}, status=400)

        ip = self._resolve_verify_ip(request)
        if challenge.get("ip") != ip:
            return web.json_response({"code": 40297, "message": "IP不匹配", "data": {}}, status=400)

        answer = str(challenge.get("answer", ""))
        value = f"{challenge_id}:{answer}"
        loops = int(challenge.get("loops", 60000))
        loop = asyncio.get_event_loop()
        value = await loop.run_in_executor(None, self._compute_pow, value, loops)

        if not hmac.compare_digest(value, result_hash):
            return web.json_response({"code": 40298, "message": "JS验证失败", "data": {}}, status=400)

        await self.redis_client.delete(f"bot_challenge:{challenge_id}")
        ttl = int(self.cached_config.get("token_ttl", 1800))
        return await self._issue_token_response(ip=ip, return_url=return_url, ttl=ttl, is_https=request.secure)

    async def _handle_verify_captcha(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"code": 40295, "message": "请求格式错误", "data": {}}, status=400)
        challenge_id = str(data.get("challenge_id", ""))
        answer = str(data.get("answer", "")).strip()
        return_url = self._safe_return_url(data.get("return_url", "/"))

        challenge = await self._read_challenge(challenge_id)
        if not challenge or challenge.get("type") != "captcha":
            return web.json_response({"code": 40296, "message": "挑战已失效", "data": {}}, status=400)

        ip = self._resolve_verify_ip(request)
        if challenge.get("ip") != ip:
            return web.json_response({"code": 40297, "message": "IP不匹配", "data": {}}, status=400)

        if not hmac.compare_digest(str(challenge.get("answer", "")), answer):
            return web.json_response({"code": 40299, "message": "验证码错误", "data": {}}, status=400)

        await self.redis_client.delete(f"bot_challenge:{challenge_id}")
        # 标记该IP近期已通过人机验证(用于频率限制captcha独立判断)
        await self.redis_client.setex(f"rl_captcha_passed:{ip}", 120, "1")
        ttl = int(self.cached_config.get("token_ttl", 1800))
        return await self._issue_token_response(ip=ip, return_url=return_url, ttl=ttl, is_https=request.secure)

    async def _handle_verify_auth(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"code": 40295, "message": "请求格式错误", "data": {}}, status=400)
        challenge_id = str(data.get("challenge_id", ""))
        password = str(data.get("password", ""))
        return_url = self._safe_return_url(data.get("return_url", "/"))

        challenge = await self._read_challenge(challenge_id)
        if not challenge or challenge.get("type") != "auth":
            return web.json_response({"code": 40296, "message": "挑战已失效", "data": {}}, status=400)

        ip = self._resolve_verify_ip(request)
        if challenge.get("ip") != ip:
            return web.json_response({"code": 40297, "message": "IP不匹配", "data": {}}, status=400)

        site_id = int(challenge.get("site_id") or 0)
        expected_password = ""
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow("SELECT auth_challenge_password FROM sites WHERE id = $1", site_id)
            if row and row.get("auth_challenge_password"):
                expected_password = str(row["auth_challenge_password"])

        if not expected_password or not hmac.compare_digest(expected_password, password):
            return web.json_response({"code": 40310, "message": "认证挑战密码错误", "data": {}}, status=403)

        await self.redis_client.delete(f"bot_challenge:{challenge_id}")
        ttl = int(self.cached_config.get("token_ttl", 1800))
        return await self._issue_token_response(ip=ip, return_url=return_url, ttl=ttl, is_https=request.secure)

    async def process_request(self, request: RequestContext) -> ResponseContext | None:
        if request.action == "allow":
            return None

        await self.reload_config()

        trigger_by_global = bool(self.cached_config.get("enabled", True) and request.site.bot_protection_enabled)
        trigger_by_captcha = request.action == "captcha"
        trigger_by_auth = bool(request.site.auth_challenge_enabled)

        if not (trigger_by_global or trigger_by_captcha or trigger_by_auth):
            return None

        is_verified = await self._is_verified(request)

        # 频率限制触发的 captcha：使用独立的 Redis key 判断，不依赖全局 bot protection cookie
        if trigger_by_captcha:
            rl_passed = await self.redis_client.exists(f"rl_captcha_passed:{request.client_ip}")
            if rl_passed:
                request.action = "pending"  # 近期已通过人机验证，放行
                return None
            return await self._build_captcha_page(request)

        if is_verified:
            return None

        if trigger_by_auth:
            return await self._build_auth_page(request)

        challenge_type = str(self.cached_config.get("challenge_type", "js_challenge"))
        if challenge_type == "captcha":
            return await self._build_captcha_page(request)
        return await self._build_js_challenge_page(request)

    async def process_response(self, request: RequestContext, response: ResponseContext) -> ResponseContext:
        return response
