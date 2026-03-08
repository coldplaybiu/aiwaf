# 文件路径: backend/services/site_service.py
from datetime import datetime
import json
import time

from fastapi import HTTPException
from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from models.site import Site
from schemas.site import SiteCreate, SiteUpdate


async def publish_proxy_reload(redis_client: Redis | None, config_type: str = "site", action: str = "update") -> None:
    if redis_client is not None:
        await redis_client.publish("proxy:config:reload", config_type)
        await redis_client.publish(
            "waf:config_change",
            json.dumps(
                {
                    "type": config_type,
                    "action": action,
                    "timestamp": time.time(),
                },
                ensure_ascii=False,
            ),
        )


async def ensure_domain_unique(db: AsyncSession, domains: list[str], exclude_site_id: int | None = None) -> None:
    primary_domain = domains[0]
    query = select(Site).where(Site.domain == primary_domain)
    if exclude_site_id is not None:
        query = query.where(Site.id != exclude_site_id)
    exists = await db.execute(query)
    if exists.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail={"code": 40220, "message": "域名已存在"})


async def ensure_port_unique(db: AsyncSession, domain: str, listen_port: int, exclude_site_id: int | None = None) -> None:
    query = select(Site).where(Site.listen_port == listen_port, Site.domain == domain)
    if exclude_site_id is not None:
        query = query.where(Site.id != exclude_site_id)
    exists = await db.execute(query)
    if exists.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail={"code": 40221, "message": "监听端口冲突"})


async def create_site(db: AsyncSession, payload: SiteCreate) -> Site:
    if payload.protection_mode not in {"block", "monitor", "learning"}:
        raise HTTPException(status_code=400, detail={"code": 40222, "message": "防护模式不合法"})

    await ensure_domain_unique(db, payload.domains)
    await ensure_port_unique(db, payload.domains[0], payload.listen_port)

    upstream = payload.upstream_servers[0]
    upstream_url = f"http://{upstream.host}:{upstream.port}"

    site = Site(
        name=payload.name,
        domain=payload.domains[0],
        domains_json=payload.domains,
        listen_port=payload.listen_port,
        upstream_url=upstream_url,
        upstream_servers_json=[item.model_dump() for item in payload.upstream_servers],
        ssl_enabled=payload.ssl_enabled,
        force_https=payload.force_https,
        certificate_id=payload.certificate_id,
        protection_mode=payload.protection_mode,
        ai_enabled=payload.ai_enabled,
        ai_mode=payload.ai_mode or "assist",
        custom_headers_json=payload.custom_headers or [],
        bot_protection_enabled=payload.bot_protection_enabled,
        auth_challenge_enabled=payload.auth_challenge_enabled,
        auth_challenge_password=payload.auth_challenge_password,
        request_timeout_seconds=payload.request_timeout_seconds,
        read_timeout_seconds=payload.read_timeout_seconds,
        write_timeout_seconds=payload.write_timeout_seconds,
        max_request_body_size=payload.max_request_body_size,
        http2_enabled=payload.http2_enabled,
        description=payload.description,
        enabled=True,
    )
    db.add(site)
    await db.commit()
    await db.refresh(site)
    return site


async def update_site(db: AsyncSession, site: Site, payload: SiteUpdate) -> Site:
    if payload.protection_mode is not None and payload.protection_mode not in {"block", "monitor", "learning"}:
        raise HTTPException(status_code=400, detail={"code": 40222, "message": "防护模式不合法"})

    if payload.domains is not None and len(payload.domains) > 0:
        await ensure_domain_unique(db, payload.domains, exclude_site_id=site.id)
        site.domains_json = payload.domains
        site.domain = payload.domains[0]

    if payload.listen_port is not None:
        await ensure_port_unique(db, site.domain, payload.listen_port, exclude_site_id=site.id)
        site.listen_port = payload.listen_port

    if payload.name is not None:
        site.name = payload.name

    if payload.upstream_servers is not None:
        site.upstream_servers_json = [item.model_dump() for item in payload.upstream_servers]
        first = payload.upstream_servers[0]
        site.upstream_url = f"http://{first.host}:{first.port}"

    for field in [
        "ssl_enabled",
        "force_https",
        "certificate_id",
        "protection_mode",
        "ai_enabled",
        "ai_mode",
        "bot_protection_enabled",
        "auth_challenge_enabled",
        "auth_challenge_password",
        "request_timeout_seconds",
        "read_timeout_seconds",
        "write_timeout_seconds",
        "max_request_body_size",
        "http2_enabled",
        "description",
    ]:
        value = getattr(payload, field)
        if value is not None:
            setattr(site, field, value)

    if payload.custom_headers is not None:
        site.custom_headers_json = payload.custom_headers

    site.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(site)
    return site


async def get_site_stats(db: AsyncSession, site_id: int) -> dict:
    query = """
    SELECT
      (SELECT COUNT(1) FROM attack_logs WHERE site_id = :site_id) AS attack_count,
      (SELECT COUNT(1) FROM access_logs WHERE site_id = :site_id) AS access_count,
      (SELECT COUNT(1) FROM attack_logs WHERE site_id = :site_id AND created_at > NOW() - INTERVAL '24 hours') AS attack_24h,
      (SELECT COUNT(1) FROM access_logs WHERE site_id = :site_id AND created_at > NOW() - INTERVAL '24 hours') AS access_24h
    """
    result = await db.execute(text(query), {"site_id": site_id})
    row = result.first()
    if row is None:
        return {"attack_count": 0, "access_count": 0, "attack_24h": 0, "access_24h": 0}
    return {
        "attack_count": int(row.attack_count or 0),
        "access_count": int(row.access_count or 0),
        "attack_24h": int(row.attack_24h or 0),
        "access_24h": int(row.access_24h or 0),
    }
