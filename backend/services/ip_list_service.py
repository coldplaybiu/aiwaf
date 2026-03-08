# 文件路径: backend/services/ip_list_service.py
import ipaddress
import json
import time
from datetime import datetime, timezone

from fastapi import HTTPException
from redis.asyncio import Redis
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.ip_list import IPBlacklist, IPWhitelist
from schemas.ip_list import IPBlacklistCreate, IPWhitelistCreate


def normalize_ip_or_cidr(ip_address: str, cidr: str | None = None) -> str:
    value = cidr or ip_address
    try:
        return str(ipaddress.ip_network(value, strict=False))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": 40260, "message": "IP/CIDR格式不合法"}) from exc


async def publish_reload(redis_client: Redis | None, config_type: str = "ip_url_list", action: str = "update") -> None:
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


async def add_blacklist(db: AsyncSession, payload: IPBlacklistCreate) -> IPBlacklist:
    ip_cidr = normalize_ip_or_cidr(payload.ip_address, payload.cidr)
    exists = await db.execute(select(IPBlacklist).where(IPBlacklist.ip_cidr == ip_cidr))
    if exists.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail={"code": 40261, "message": "黑名单记录已存在"})

    item = IPBlacklist(
        ip_cidr=ip_cidr,
        reason=payload.reason,
        expires_at=payload.expire_at,
        source=payload.source,
        auto_reason=payload.auto_reason,
        auto_rule_id=payload.auto_rule_id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def add_whitelist(db: AsyncSession, payload: IPWhitelistCreate) -> IPWhitelist:
    ip_cidr = normalize_ip_or_cidr(payload.ip_address, payload.cidr)
    exists = await db.execute(select(IPWhitelist).where(IPWhitelist.ip_cidr == ip_cidr))
    if exists.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail={"code": 40262, "message": "白名单记录已存在"})

    item = IPWhitelist(ip_cidr=ip_cidr, remark=payload.remark)
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def list_blacklist(
    db: AsyncSession,
    page: int,
    page_size: int,
    ip_keyword: str | None,
    source: str | None,
) -> tuple[list[IPBlacklist], int]:
    conditions = []
    if ip_keyword:
        conditions.append(IPBlacklist.ip_cidr.ilike(f"%{ip_keyword}%"))
    if source:
        conditions.append(IPBlacklist.source == source)

    query = select(IPBlacklist)
    count_query = select(IPBlacklist)
    if conditions:
        query = query.where(and_(*conditions))
        count_query = count_query.where(and_(*conditions))

    query = query.order_by(IPBlacklist.id.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()

    total_result = await db.execute(count_query)
    total = len(total_result.scalars().all())
    return items, total


async def list_whitelist(db: AsyncSession, page: int, page_size: int, keyword: str | None) -> tuple[list[IPWhitelist], int]:
    query = select(IPWhitelist)
    count_query = select(IPWhitelist)
    if keyword:
        query = query.where(IPWhitelist.ip_cidr.ilike(f"%{keyword}%"))
        count_query = count_query.where(IPWhitelist.ip_cidr.ilike(f"%{keyword}%"))

    query = query.order_by(IPWhitelist.id.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()

    total_result = await db.execute(count_query)
    total = len(total_result.scalars().all())
    return items, total


async def cleanup_expired_blacklist(db: AsyncSession, redis_client: Redis | None = None) -> int:
    now = datetime.now(timezone.utc)
    query = select(IPBlacklist).where(IPBlacklist.expires_at.is_not(None), IPBlacklist.expires_at <= now)
    result = await db.execute(query)
    expired_items = result.scalars().all()
    deleted = 0
    for item in expired_items:
        if redis_client and item.ip_cidr:
            bare_ip = str(item.ip_cidr).split("/")[0]
            await redis_client.delete(f"temp_ban:{bare_ip}")
        await db.delete(item)
        deleted += 1
    if deleted:
        await db.commit()
        await publish_reload(redis_client)
    return deleted
