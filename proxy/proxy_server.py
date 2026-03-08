# 文件路径: proxy/proxy_server.py
import asyncio
import contextlib
import json
import os
import re
import ssl
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from time import perf_counter
from urllib.parse import urlparse

import asyncpg
import httpx
from aiohttp import ClientSession, WSMsgType, web

from config import settings
from middleware import BaseMiddleware
from middleware.ai_engine import AIDetectionMiddleware
from middleware.bot_protection import BotProtectionMiddleware
from middleware.ip_filter import IPFilterMiddleware
from middleware.rate_limiter import RateLimitMiddleware
from middleware.response_filter import ResponseFilterMiddleware
from middleware.rule_engine import RuleEngineMiddleware
from middleware.url_whitelist import URLWhitelistMiddleware
from models import BackendServer, CertificateConfig, RequestContext, ResponseContext, SiteConfig
from utils.logger import AsyncDBLogWriter, mask_sensitive_headers, setup_proxy_logger

_LOCALHOST_RE = re.compile(r"^(localhost|127\.0\.0\.1)$", re.IGNORECASE)
_IN_DOCKER = os.path.exists("/.dockerenv")


def _resolve_host(host: str) -> str:
    """在 Docker 容器内将 localhost/127.0.0.1 替换为 host.docker.internal"""
    if _IN_DOCKER and _LOCALHOST_RE.match(host):
        return "host.docker.internal"
    return host


def _normalize_domain(raw: str) -> str:
    """从可能包含协议/端口/路径的字符串中提取纯域名"""
    raw = raw.strip()
    if "://" in raw:
        parsed = urlparse(raw)
        return (parsed.hostname or raw).lower()
    # 去掉端口和路径
    return raw.split(":")[0].split("/")[0].lower()


class ProxyServer:
    def __init__(self) -> None:
        self.db_pool: asyncpg.Pool | None = None
        self.http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_connections=settings.connection_pool_size, max_keepalive_connections=20),
            http2=False,
            follow_redirects=False,
        )
        self.ws_client = ClientSession()
        self.site_map: dict[str, SiteConfig] = {}
        self.certificate_map: dict[int, CertificateConfig] = {}
        self.ip_filter_middleware: IPFilterMiddleware | None = None
        self.rule_engine_middleware: RuleEngineMiddleware | None = None
        self.url_whitelist_middleware: URLWhitelistMiddleware | None = None
        self.rate_limit_middleware: RateLimitMiddleware | None = None
        self.ai_detection_middleware: AIDetectionMiddleware | None = None
        self.bot_protection_middleware: BotProtectionMiddleware | None = None
        self.response_filter_middleware: ResponseFilterMiddleware | None = None
        self.log_writer: AsyncDBLogWriter | None = None
        self.logger = setup_proxy_logger()
        self.request_middlewares: list[BaseMiddleware] = []
        self.response_middlewares: list[BaseMiddleware] = []
        self.health_task: asyncio.Task | None = None
        self.reload_task: asyncio.Task | None = None
        self._cert_temp_files: list[Path] = []
        self.block_page_cache: dict[str, object] = {
            "title": "请求已被AI-WAF拦截",
            "html_content": "",
            "status_code": 403,
            "updated_at": None,
        }

    async def startup(self) -> None:
        self.logger.info("WAF Proxy 正在启动...")
        self.db_pool = await asyncpg.create_pool(settings.database_url, min_size=1, max_size=10)
        self.logger.info("数据库连接池已创建")
        self.log_writer = AsyncDBLogWriter(self.db_pool)
        await self.log_writer.startup()
        self.ip_filter_middleware = IPFilterMiddleware(self.db_pool)
        await self.ip_filter_middleware.startup()
        self.url_whitelist_middleware = URLWhitelistMiddleware(self.db_pool)
        await self.url_whitelist_middleware.startup()
        self.rate_limit_middleware = RateLimitMiddleware(self.db_pool)
        await self.rate_limit_middleware.startup()
        self.bot_protection_middleware = BotProtectionMiddleware(self.db_pool)
        await self.bot_protection_middleware.startup()
        self.rule_engine_middleware = RuleEngineMiddleware(self.db_pool)
        await self.rule_engine_middleware.startup()
        self.ai_detection_middleware = AIDetectionMiddleware(self.db_pool, settings.redis_url)
        await self.ai_detection_middleware.startup()
        self.response_filter_middleware = ResponseFilterMiddleware(self.db_pool)
        await self.response_filter_middleware.startup()
        self.request_middlewares = [
            self.ip_filter_middleware,
            self.url_whitelist_middleware,
            self.rate_limit_middleware,
            self.bot_protection_middleware,
            self.rule_engine_middleware,
            self.ai_detection_middleware,
        ]
        self.response_middlewares = [
            self.response_filter_middleware,
        ]
        await self.reload_configs()
        self.health_task = asyncio.create_task(self.health_check_loop())
        self.logger.info("WAF Proxy 启动完成，所有中间件已加载")

    async def shutdown(self) -> None:
        if self.health_task:
            self.health_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.health_task
        if self.reload_task:
            self.reload_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.reload_task

        if self.rule_engine_middleware is not None:
            await self.rule_engine_middleware.shutdown()
        if self.url_whitelist_middleware is not None:
            await self.url_whitelist_middleware.shutdown()
        if self.rate_limit_middleware is not None:
            await self.rate_limit_middleware.shutdown()
        if self.ai_detection_middleware is not None:
            await self.ai_detection_middleware.shutdown()
        if self.bot_protection_middleware is not None:
            await self.bot_protection_middleware.shutdown()
        if self.response_filter_middleware is not None:
            await self.response_filter_middleware.shutdown()
        if self.ip_filter_middleware is not None:
            await self.ip_filter_middleware.shutdown()
        if self.log_writer is not None:
            await self.log_writer.shutdown()

        await self.http_client.aclose()
        await self.ws_client.close()
        if self.db_pool:
            await self.db_pool.close()

        for temp_file in self._cert_temp_files:
            if temp_file.exists():
                temp_file.unlink(missing_ok=True)

    async def reload_configs(self) -> None:
        if self.db_pool is None:
            return
        async with self.db_pool.acquire() as conn:
            site_rows = await conn.fetch(
                """
                SELECT id, name, domain, upstream_url, enabled, force_https, certificate_id,
                       COALESCE(domains_json, '[]'::jsonb) AS domains_json,
                       COALESCE(upstream_servers_json, '[]'::jsonb) AS upstream_servers_json,
                       COALESCE(ssl_enabled, false) AS ssl_enabled,
                      COALESCE(protection_mode, 'block') AS protection_mode,
                       COALESCE(request_timeout_seconds, 15) AS request_timeout_seconds,
                       COALESCE(read_timeout_seconds, 30) AS read_timeout_seconds,
                       COALESCE(write_timeout_seconds, 30) AS write_timeout_seconds,
                       COALESCE(max_request_body_size, 10485760) AS max_request_body_size,
                      COALESCE(http2_enabled, true) AS http2_enabled,
                      COALESCE(bot_protection_enabled, false) AS bot_protection_enabled,
                      COALESCE(auth_challenge_enabled, false) AS auth_challenge_enabled,
                      auth_challenge_password
                FROM sites
                WHERE enabled = true
                """
            )
            cert_rows = await conn.fetch(
                "SELECT id, domain, cert_pem, key_pem FROM certificates WHERE status = 'active'"
            )
            block_page_row = await conn.fetchrow(
                """
                SELECT title, html_content, COALESCE(status_code, 403) AS status_code, updated_at
                FROM block_page_config
                WHERE id = 1
                """
            )

        new_site_map: dict[str, SiteConfig] = {}
        for row in site_rows:
            servers = []
            upstream_servers = row["upstream_servers_json"] or []
            if isinstance(upstream_servers, str):
                upstream_servers = json.loads(upstream_servers)
            if upstream_servers:
                for item in upstream_servers:
                    servers.append(
                        BackendServer(
                            host=_resolve_host(item.get("host", "127.0.0.1")),
                            port=int(item.get("port", 80)),
                            weight=max(1, int(item.get("weight", 1))),
                        )
                    )
            else:
                parsed = httpx.URL(row["upstream_url"])
                servers.append(
                    BackendServer(
                        host=_resolve_host(parsed.host or "127.0.0.1"),
                        port=parsed.port or (443 if parsed.scheme == "https" else 80),
                        weight=1,
                    )
                )

            raw_domains_json = row["domains_json"] or []
            if isinstance(raw_domains_json, str):
                raw_domains_json = json.loads(raw_domains_json)
            raw_domains = list(set(raw_domains_json + [row["domain"]]))
            domains = [_normalize_domain(d) for d in raw_domains]
            site = SiteConfig(
                id=row["id"],
                name=row["name"],
                domain=row["domain"],
                domains=domains,
                upstream_url=row["upstream_url"],
                upstream_servers=servers,
                enabled=bool(row["enabled"]),
                force_https=bool(row["force_https"]),
                ssl_enabled=bool(row["ssl_enabled"]),
                protection_mode=str(row["protection_mode"]),
                certificate_id=row["certificate_id"],
                request_timeout_seconds=int(row["request_timeout_seconds"]),
                read_timeout_seconds=int(row["read_timeout_seconds"]),
                write_timeout_seconds=int(row["write_timeout_seconds"]),
                max_request_body_size=int(row["max_request_body_size"]),
                http2_enabled=bool(row["http2_enabled"]),
                bot_protection_enabled=bool(row["bot_protection_enabled"]),
                auth_challenge_enabled=bool(row["auth_challenge_enabled"]),
                auth_challenge_password=row["auth_challenge_password"],
            )

            for domain in domains:
                new_site_map[domain.lower()] = site

        self.site_map = new_site_map
        self.certificate_map = {
            row["id"]: CertificateConfig(
                id=row["id"],
                domain=row["domain"],
                cert_pem=row["cert_pem"],
                key_pem=row["key_pem"],
            )
            for row in cert_rows
        }

        if block_page_row is not None:
            self.block_page_cache = {
                "title": block_page_row["title"],
                "html_content": block_page_row["html_content"],
                "status_code": int(block_page_row["status_code"] or 403),
                "updated_at": block_page_row["updated_at"],
            }

        if self.rule_engine_middleware is not None:
            await self.rule_engine_middleware.reload_rules(force=True)
        if self.url_whitelist_middleware is not None:
            await self.url_whitelist_middleware.reload_cache()
        if self.rate_limit_middleware is not None:
            await self.rate_limit_middleware.reload_rules()
        if self.ip_filter_middleware is not None:
            await self.ip_filter_middleware.reload_cache()
        if self.response_filter_middleware is not None:
            await self.response_filter_middleware.reload_rules()

    async def reload_config_by_type(self, config_type: str) -> None:
        normalized = str(config_type or "all").lower()
        if normalized in {"all", "site"}:
            await self.reload_configs()
            return

        if normalized in {"rule"} and self.rule_engine_middleware is not None:
            await self.rule_engine_middleware.reload_rules(force=True)
        if normalized in {"blacklist", "whitelist", "geo", "ip_url_list"} and self.ip_filter_middleware is not None:
            await self.ip_filter_middleware.reload_cache()
        if normalized in {"whitelist", "url_whitelist", "ip_url_list"} and self.url_whitelist_middleware is not None:
            await self.url_whitelist_middleware.reload_cache()
        if normalized in {"rate_limit"} and self.rate_limit_middleware is not None:
            await self.rate_limit_middleware.reload_rules()
        if normalized in {"response_detection"} and self.response_filter_middleware is not None:
            await self.response_filter_middleware.reload_rules()
        if normalized in {"auto_ban"} and self.rule_engine_middleware is not None:
            self.rule_engine_middleware._auto_ban_policies_ts = 0
        if normalized in {"ai_config", "ai_model"} and self.ai_detection_middleware is not None:
            await self.ai_detection_middleware.health_checker.run_once()
        if normalized in {"block_page", "system"}:
            await self.reload_configs()

    async def subscribe_reload(self) -> None:
        import redis.asyncio as redis

        while True:
            try:
                client = redis.from_url(settings.redis_url, decode_responses=True)
                pubsub = client.pubsub()
                await pubsub.subscribe("proxy:config:reload", "waf:config_change")
                try:
                    async for message in pubsub.listen():
                        if message.get("type") == "message":
                            channel = str(message.get("channel") or "")
                            payload = message.get("data")
                            config_type = "all"

                            if channel == "waf:config_change" and isinstance(payload, str):
                                try:
                                    data = json.loads(payload)
                                    config_type = str(data.get("type") or "all")
                                except Exception:
                                    config_type = "all"

                            await self.reload_config_by_type(config_type)
                finally:
                    await pubsub.unsubscribe("proxy:config:reload", "waf:config_change")
                    await pubsub.close()
                    await client.close()
            except asyncio.CancelledError:
                raise
            except Exception:
                self.logger.exception("Redis订阅断开，5秒后重连")
                await asyncio.sleep(5)

    async def health_check_loop(self) -> None:
        while True:
            try:
                await self.run_health_check_once()
            except Exception:
                self.logger.warning("健康检查异常", exc_info=True)
            await asyncio.sleep(settings.health_check_interval)

    async def run_health_check_once(self) -> None:
        unique_sites = {site.id: site for site in self.site_map.values()}.values()
        for site in unique_sites:
            for backend in site.upstream_servers:
                url = f"http://{backend.host}:{backend.port}/"
                healthy = await self._check_backend(url)
                if healthy:
                    backend.fail_count = 0
                    backend.healthy = True
                else:
                    backend.fail_count += 1
                    if backend.fail_count >= 3:
                        backend.healthy = False

    async def _check_backend(self, url: str) -> bool:
        try:
            resp = await self.http_client.head(url)
            return 200 <= resp.status_code < 400
        except Exception:
            return False

    def get_site_by_host(self, host: str) -> SiteConfig | None:
        host = host.split(":")[0].lower()
        return self.site_map.get(host)

    def _resolve_client_ip(self, request: web.Request) -> str:
        """从请求中提取客户端 IP。启用 TRUST_XFF 时优先使用 X-Forwarded-For。"""
        ip = request.remote or "0.0.0.0"
        if settings.trust_xff:
            xff = request.headers.get("X-Forwarded-For", "")
            if xff:
                ip = xff.split(",")[0].strip()
        return ip

    def choose_backend(self, site: SiteConfig) -> BackendServer | None:
        pool = [item for item in site.upstream_servers if item.healthy]
        if not pool:
            return None

        weighted = []
        for item in pool:
            weighted.extend([item] * item.weight)

        idx = site.lb_cursor % len(weighted)
        site.lb_cursor = idx + 1
        return weighted[idx]

    async def handle_request(self, request: web.Request) -> web.Response:
        started = perf_counter()

        if request.path.startswith("/_waf/"):
            if self.bot_protection_middleware is None:
                return self.error_page(503, "验证模块不可用", str(uuid.uuid4()))
            return await self.bot_protection_middleware.handle_verify(request)

        if request.headers.get("Upgrade", "").lower() == "websocket":
            return await self._proxy_websocket(request, started)

        request_id = str(uuid.uuid4())
        host = request.headers.get("Host", "")
        site = self.get_site_by_host(host)
        if site is None:
            self.logger.warning("站点未配置 host=%s request_id=%s", host, request_id)
            response = self.error_page(404, "站点未配置", request_id)
            await self._record_access_only(request_id, request, None, response, started)
            return response

        if site.force_https and request.scheme == "http":
            location = f"https://{host}{request.rel_url}"
            response = web.Response(status=301, headers={"Location": location})
            await self._record_access_only(request_id, request, site, response, started)
            return response

        body = await request.read()
        if len(body) > site.max_request_body_size:
            response = self.error_page(413, "请求体过大", request_id)
            await self._record_access_only(request_id, request, site, response, started)
            return response

        context = RequestContext(
            request_id=request_id,
            client_ip=self._resolve_client_ip(request),
            method=request.method,
            url=str(request.url),
            path=request.path,
            query_string=request.query_string,
            headers=dict(request.headers),
            body=body,
            site=site,
            timestamp=datetime.now(),
        )

        for middleware in self.request_middlewares:
            try:
                maybe_response = await middleware.process_request(context)
            except Exception as exc:
                self.logger.exception(
                    "请求中间件异常，按fail-open放行 middleware=%s request_id=%s error=%s",
                    middleware.__class__.__name__,
                    request_id,
                    exc,
                )
                continue

            if maybe_response is not None:
                if context.action == "block":
                    self.logger.info("请求被拦截 middleware=%s request_id=%s client_ip=%s path=%s attack_type=%s",
                                     middleware.__class__.__name__, request_id, context.client_ip, context.path,
                                     getattr(context, 'attack_type', '-'))
                    response = self.block_page_response(request_id)
                else:
                    response = self.to_web_response(maybe_response)
                response.headers["X-Request-ID"] = request_id
                await self._record_logs(context, response, started)
                return response

        if context.action == "block":
            response = self.block_page_response(request_id)
            response.headers["X-Request-ID"] = request_id
            await self._record_logs(context, response, started)
            return response

        if context.action == "captcha" and self.bot_protection_middleware is not None:
            try:
                challenge_ctx = await self.bot_protection_middleware.process_request(context)
            except Exception as exc:
                self.logger.exception("人机验证构建异常，按fail-open放行 request_id=%s error=%s", request_id, exc)
                challenge_ctx = None
            if challenge_ctx is not None:
                response = self.to_web_response(challenge_ctx)
                response.headers["X-Request-ID"] = request_id
                await self._record_logs(context, response, started)
                return response

        if context.action == "pending":
            context.action = "allow"

        backend = self.choose_backend(site)
        if backend is None:
            response = self.error_page(503, "后端服务暂不可用", request_id)
            response.headers["X-Request-ID"] = request_id
            await self._record_logs(context, response, started)
            return response

        target_url = f"http://{backend.host}:{backend.port}{request.rel_url}"
        headers = dict(request.headers)
        headers["X-Request-ID"] = request_id
        headers["X-Real-IP"] = context.client_ip
        xff = headers.get("X-Forwarded-For")
        headers["X-Forwarded-For"] = f"{xff}, {context.client_ip}" if xff else context.client_ip
        headers["X-Forwarded-Proto"] = request.scheme
        headers["X-Forwarded-Host"] = headers.get("Host", "")
        headers["Host"] = f"{backend.host}:{backend.port}"

        try:
            timeout = httpx.Timeout(
                connect=site.request_timeout_seconds,
                read=site.read_timeout_seconds,
                write=site.write_timeout_seconds,
                pool=site.request_timeout_seconds,
            )
            response = await self.http_client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body,
                timeout=timeout,
            )
        except httpx.TimeoutException:
            self.logger.warning("后端响应超时 request_id=%s target=%s", request_id, target_url)
            response = self.error_page(504, "后端响应超时", request_id)
            response.headers["X-Request-ID"] = request_id
            await self._record_logs(context, response, started)
            return response
        except Exception as exc:
            self.logger.error("后端连接失败 request_id=%s target=%s error=%s", request_id, target_url, exc)
            response = self.error_page(502, "后端连接失败", request_id)
            response.headers["X-Request-ID"] = request_id
            await self._record_logs(context, response, started)
            return response

        # httpx 多值头(Set-Cookie)在 dict() 转换时只保留最后一个，需单独提取
        raw_headers = {}
        set_cookies = []
        for k, v in response.headers.multi_items():
            if k.lower() == "set-cookie":
                set_cookies.append(v)
            else:
                raw_headers[k] = v
        response_context = ResponseContext(
            status=response.status_code,
            headers=raw_headers,
            body=response.content,
            set_cookies=set_cookies,
        )
        for middleware in self.response_middlewares:
            try:
                response_context = await middleware.process_response(context, response_context)
            except Exception as exc:
                self.logger.exception(
                    "响应中间件异常，按fail-open跳过 middleware=%s request_id=%s error=%s",
                    middleware.__class__.__name__,
                    request_id,
                    exc,
                )
                continue

        response = self.to_web_response(response_context)
        response.headers["X-Request-ID"] = request_id
        await self._record_logs(context, response, started)
        return response

    async def _record_access_only(
        self,
        request_id: str,
        request: web.Request,
        site: SiteConfig | None,
        response: web.Response,
        started: float,
    ) -> None:
        if self.log_writer is None:
            return
        latency_ms = int((perf_counter() - started) * 1000)
        try:
            raw_body = await request.read()
            body_text = raw_body.decode("utf-8", errors="ignore") if raw_body else ""
            if len(body_text) > 4096:
                body_text = body_text[:4096] + "...[已截断]"
        except Exception:
            body_text = ""
        await self.log_writer.enqueue_access(
            {
                "request_id": request_id,
                "site_id": site.id if site else None,
                "source_ip": request.remote or "0.0.0.0",
                "source_country": None,
                "source_country_name": None,
                "source_province": None,
                "method": request.method,
                "host": request.host,
                "path": request.path,
                "query_string": request.query_string,
                "headers": mask_sensitive_headers(dict(request.headers)),
                "request_body": body_text or None,
                "status_code": response.status,
                "bytes_sent": len(response.body or b""),
                "upstream_time_ms": 0,
                "total_time_ms": latency_ms,
                "user_agent": request.headers.get("User-Agent", ""),
            }
        )

    async def _record_logs(self, context: RequestContext, response: web.Response, started: float) -> None:
        if self.log_writer is None:
            return

        latency_ms = int((perf_counter() - started) * 1000)
        masked_headers = mask_sensitive_headers(context.headers)
        host = context.headers.get("Host", "")

        ai_payload = context.ai_result if isinstance(context.ai_result, dict) else {}
        has_ai_decision = bool(ai_payload and (ai_payload.get("is_malicious") is not None or ai_payload.get("model_name")))

        if context.action in {"block", "log"} and context.block_reason not in ("ip_blacklist", "ip_temp_ban"):
            first_rule = context.matched_rules[0] if context.matched_rules else {}

            if context.matched_rules and has_ai_decision:
                detection_method = "both"
            elif context.matched_rules:
                detection_method = "rule"
            elif has_ai_decision:
                detection_method = "ai"
            else:
                detection_method = "runtime"

            await self.log_writer.enqueue_attack(
                {
                    "request_id": context.request_id,
                    "site_id": context.site.id,
                    "source_ip": context.client_ip,
                    "source_country": context.source_country,
                    "source_country_name": context.source_country_name,
                    "source_province": context.source_province,
                    "method": context.method,
                    "host": host,
                    "path": context.path,
                    "query_string": context.query_string,
                    "headers": masked_headers,
                    "request_body": context.body.decode("utf-8", errors="ignore")[:4096] if context.body else "",
                    "matched_rule_id": first_rule.get("rule_id"),
                    "ai_model": ai_payload.get("model_name"),
                    "ai_score": ai_payload.get("confidence"),
                    "attack_type": context.attack_type or ai_payload.get("threat_type") or first_rule.get("rule_name"),
                    "action": context.action,
                    "reason": json.dumps({"rules": context.matched_rules, "ai": ai_payload}, ensure_ascii=False),
                    "detection_method": detection_method,
                    "ai_prompt": ai_payload.get("prompt_sent"),
                    "ai_raw_response": ai_payload.get("raw_response"),
                    "ai_cache_hit": bool(ai_payload.get("cache_hit", False)) if has_ai_decision else False,
                    "ai_response_ms": ai_payload.get("response_time_ms"),
                    "status_code": response.status,
                    "latency_ms": latency_ms,
                }
            )

        body_text = context.body.decode("utf-8", errors="ignore") if context.body else ""
        if len(body_text) > 4096:
            body_text = body_text[:4096] + "...[已截断]"

        await self.log_writer.enqueue_access(
            {
                "request_id": context.request_id,
                "site_id": context.site.id,
                "source_ip": context.client_ip,
                "source_country": context.source_country,
                "source_country_name": context.source_country_name,
                "source_province": context.source_province,
                "method": context.method,
                "host": host,
                "path": context.path,
                "query_string": context.query_string,
                "headers": masked_headers,
                "request_body": body_text or None,
                "status_code": response.status,
                "bytes_sent": len(response.body or b""),
                "upstream_time_ms": latency_ms,
                "total_time_ms": latency_ms,
                "user_agent": context.headers.get("User-Agent", ""),
            }
        )

        # 实时统计计数器（失败不影响主链路）
        if self.ip_filter_middleware is not None and self.ip_filter_middleware.redis_client is not None:
            redis_client = self.ip_filter_middleware.redis_client
            try:
                now = datetime.now()
                tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                ttl = int((tomorrow - now).total_seconds())

                await redis_client.incr("stats:today:requests")
                await redis_client.expire("stats:today:requests", ttl)

                if context.action == "block":
                    await redis_client.incr("stats:today:blocked")
                    await redis_client.expire("stats:today:blocked", ttl)
                    # 仅真正的攻击拦截计入攻击类型和 top_ips 统计
                    if context.block_reason not in ("ip_blacklist", "ip_temp_ban"):
                        attack_type = context.attack_type or "unknown"
                        await redis_client.hincrby("stats:today:attack_type", attack_type, 1)
                        await redis_client.expire("stats:today:attack_type", ttl)
                        await redis_client.zincrby("stats:today:top_ips", 1, context.client_ip)
                        await redis_client.expire("stats:today:top_ips", ttl)

                if isinstance(context.ai_result, dict) and context.ai_result.get("model_name"):
                    await redis_client.incr("stats:today:ai_calls")
                    await redis_client.expire("stats:today:ai_calls", ttl)
            except Exception as exc:
                self.logger.warning("统计计数写入失败，已忽略 request_id=%s error=%s", context.request_id, exc)

    async def _proxy_websocket(self, request: web.Request, started: float | None = None) -> web.Response:
        request_id = str(uuid.uuid4())
        host = request.headers.get("Host", "")
        site = self.get_site_by_host(host)
        if site is None:
            return self.error_page(404, "站点未配置", request_id)

        # WebSocket 也需要经过 IP 过滤和速率限制检查
        context = RequestContext(
            request_id=request_id,
            client_ip=self._resolve_client_ip(request),
            method=request.method,
            url=str(request.url),
            path=request.path,
            query_string=request.query_string,
            headers=dict(request.headers),
            body=b"",
            site=site,
            timestamp=datetime.now(),
        )
        ws_security_middlewares = [m for m in [self.ip_filter_middleware, self.rate_limit_middleware] if m is not None]
        for middleware in ws_security_middlewares:
            try:
                maybe_response = await middleware.process_request(context)
            except Exception as exc:
                self.logger.warning("WebSocket安全中间件异常 middleware=%s error=%s", middleware.__class__.__name__, exc)
                continue
            if maybe_response is not None and context.action == "block":
                self.logger.info("WebSocket请求被拦截 middleware=%s request_id=%s client_ip=%s", middleware.__class__.__name__, request_id, context.client_ip)
                return self.block_page_response(request_id)

        backend = self.choose_backend(site)
        if backend is None:
            return self.error_page(503, "后端服务暂不可用", request_id)

        ws_server = web.WebSocketResponse()
        await ws_server.prepare(request)

        backend_ws_url = f"ws://{backend.host}:{backend.port}{request.rel_url}"
        async with self.ws_client.ws_connect(backend_ws_url) as ws_client:
            async def client_to_backend() -> None:
                async for msg in ws_server:
                    if msg.type == WSMsgType.TEXT:
                        await ws_client.send_str(msg.data)
                    elif msg.type == WSMsgType.BINARY:
                        await ws_client.send_bytes(msg.data)
                    elif msg.type == WSMsgType.CLOSE:
                        await ws_client.close()

            async def backend_to_client() -> None:
                async for msg in ws_client:
                    if msg.type == WSMsgType.TEXT:
                        await ws_server.send_str(msg.data)
                    elif msg.type == WSMsgType.BINARY:
                        await ws_server.send_bytes(msg.data)
                    elif msg.type == WSMsgType.CLOSE:
                        await ws_server.close()

            await asyncio.gather(client_to_backend(), backend_to_client())

        return ws_server

    def to_web_response(self, ctx: ResponseContext) -> web.Response:
        headers = {k: v for k, v in ctx.headers.items() if k.lower() not in {"server", "transfer-encoding", "content-encoding", "content-length", "set-cookie"}}
        headers["Server"] = "AI-WAF"
        if "X-Request-ID" not in headers:
            headers["X-Request-ID"] = "-"
        resp = web.Response(status=ctx.status, body=ctx.body, headers=headers)
        # 逐条添加 Set-Cookie，避免多值被合并
        for cookie_val in ctx.set_cookies:
            resp.headers.add("Set-Cookie", cookie_val)
        return resp

    def block_page_response(self, request_id: str) -> web.Response:
        html_template = str(self.block_page_cache.get("html_content") or "")
        status_code = int(self.block_page_cache.get("status_code") or 403)

        if not html_template.strip():
            return self.error_page(status_code, "请求已被安全策略拦截", request_id)

        rendered = html_template.replace("{event_id}", request_id)
        return web.Response(
            status=status_code,
            body=rendered.encode("utf-8"),
            headers={
                "Content-Type": "text/html; charset=utf-8",
                "Server": "AI-WAF",
                "X-Request-ID": request_id,
            },
        )

    def error_page(self, status: int, message: str, request_id: str) -> web.Response:
        body = f"""
<!DOCTYPE html>
<html lang=\"zh-CN\">
<head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\"><title>AI-WAF</title>
<style>body{{margin:0;font-family:Arial,'Microsoft YaHei';background:#0f172a;color:#fff;display:flex;align-items:center;justify-content:center;min-height:100vh}}.card{{background:#1e293b;padding:28px;border-radius:12px;max-width:560px}}h1{{margin:0 0 8px}}p{{line-height:1.8;color:#cbd5e1}}</style>
</head>
<body><div class=\"card\"><h1>请求处理失败 ({status})</h1><p>{message}</p><p>请求ID：{request_id}</p></div></body>
</html>
""".encode("utf-8")
        return web.Response(status=status, body=body, headers={"Content-Type": "text/html; charset=utf-8", "Server": "AI-WAF"})

    def build_ssl_context(self) -> ssl.SSLContext | None:
        if not self.certificate_map:
            return None

        default_cert = next(iter(self.certificate_map.values()))
        base_context = self._build_single_cert_context(default_cert)
        cert_contexts = {cfg.domain: self._build_single_cert_context(cfg) for cfg in self.certificate_map.values()}

        def sni_callback(ssl_sock: ssl.SSLObject, server_name: str, _: ssl.SSLContext) -> None:
            if server_name in cert_contexts:
                ssl_sock.context = cert_contexts[server_name]

        base_context.set_servername_callback(sni_callback)
        return base_context

    def _build_single_cert_context(self, cert_cfg: CertificateConfig) -> ssl.SSLContext:
        # 清理该方法之前创建的旧临时文件
        for old_file in self._cert_temp_files:
            with contextlib.suppress(OSError):
                old_file.unlink()
        self._cert_temp_files.clear()

        cert_file = tempfile.NamedTemporaryFile(delete=False, suffix='.crt', mode='w')
        key_file = tempfile.NamedTemporaryFile(delete=False, suffix='.key', mode='w')
        try:
            os.chmod(cert_file.name, 0o600)
            os.chmod(key_file.name, 0o600)
        except OSError:
            pass  # Windows 不支持 POSIX 权限
        cert_file.write(cert_cfg.cert_pem)
        key_file.write(cert_cfg.key_pem)
        cert_file.close()
        key_file.close()
        self._cert_temp_files.append(Path(cert_file.name))
        self._cert_temp_files.append(Path(key_file.name))

        context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        context.load_cert_chain(certfile=cert_file.name, keyfile=key_file.name)
        return context
