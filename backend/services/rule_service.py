# 文件路径: backend/services/rule_service.py
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.rule import Rule
from schemas.rule import RuleCreate, RuleUpdate


def _default_rules_path() -> Path:
    return Path(__file__).resolve().parents[2] / "proxy" / "rules" / "default_rules.json"


def _validate_rule_pattern(match_type: str, pattern: str) -> None:
    if match_type == "regex":
        try:
            re.compile(pattern, re.IGNORECASE)
        except re.error as exc:
            raise HTTPException(status_code=400, detail={"code": 40250, "message": f"正则表达式无效: {exc}"}) from exc


def _validate_rule_payload(payload: RuleCreate) -> None:
    if payload.match_type not in {"regex", "contains", "equals", "starts_with"}:
        raise HTTPException(status_code=400, detail={"code": 40251, "message": "match_type不合法"})
    if payload.action not in {"block", "allow", "log", "captcha"}:
        raise HTTPException(status_code=400, detail={"code": 40252, "message": "action不合法"})
    if payload.severity not in {"critical", "high", "medium", "low", "info"}:
        raise HTTPException(status_code=400, detail={"code": 40253, "message": "severity不合法"})
    _validate_rule_pattern(payload.match_type, payload.pattern)


async def import_default_rules_if_empty(db: AsyncSession) -> int:
    count_result = await db.execute(select(Rule.id))
    if count_result.first() is not None:
        return 0

    rules_path = _default_rules_path()
    if not rules_path.exists():
        import logging
        logging.getLogger(__name__).warning("默认规则文件不存在: %s，跳过导入", rules_path)
        return 0

    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    created = 0
    for item in rules:
        match_type = item.get("match_type", "regex")
        pattern = item.get("pattern", "")
        _validate_rule_pattern(match_type, pattern)

        rule = Rule(
            rule_code=item.get("rule_code"),
            name=item.get("name", "未命名规则"),
            description=item.get("description"),
            category="builtin",
            pattern=pattern,
            action=item.get("action", "block"),
            severity=item.get("severity", "medium"),
            enabled=bool(item.get("enabled", True)),
            priority=int(item.get("priority", 100)),
            detection_target_json=item.get("detection_target", ["all"]),
            match_type=match_type,
            tags_json=item.get("tags", []),
            is_builtin=bool(item.get("is_builtin", True)),
        )
        db.add(rule)
        created += 1

    await db.commit()
    return created


async def list_rules(
    db: AsyncSession,
    *,
    page: int,
    page_size: int,
    is_builtin: bool | None,
    severity: str | None,
    enabled: bool | None,
    tags: list[str] | None,
) -> tuple[list[Rule], int]:
    query: Select = select(Rule)
    count_query: Select = select(Rule)

    if is_builtin is not None:
        query = query.where(Rule.is_builtin == is_builtin)
        count_query = count_query.where(Rule.is_builtin == is_builtin)
    if severity:
        query = query.where(Rule.severity == severity)
        count_query = count_query.where(Rule.severity == severity)
    if enabled is not None:
        query = query.where(Rule.enabled == enabled)
        count_query = count_query.where(Rule.enabled == enabled)
    if tags:
        for tag in tags:
            query = query.where(Rule.tags_json.contains([tag]))
            count_query = count_query.where(Rule.tags_json.contains([tag]))

    query = query.order_by(Rule.priority.asc(), Rule.id.asc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()

    count_result = await db.execute(count_query)
    total = len(count_result.scalars().all())
    return items, total


async def create_rule(db: AsyncSession, payload: RuleCreate) -> Rule:
    _validate_rule_payload(payload)

    exists = await db.execute(select(Rule).where(Rule.rule_code == payload.rule_code))
    if exists.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail={"code": 40254, "message": "rule_code重复"})

    rule = Rule(
        rule_code=payload.rule_code,
        name=payload.name,
        description=payload.description,
        category="custom",
        pattern=payload.pattern,
        action=payload.action,
        severity=payload.severity,
        enabled=payload.enabled,
        priority=payload.priority,
        detection_target_json=payload.detection_target,
        match_type=payload.match_type,
        tags_json=payload.tags,
        is_builtin=False,
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return rule


async def update_rule(db: AsyncSession, rule: Rule, payload: RuleUpdate) -> Rule:
    if rule.is_builtin:
        # 内置规则只能启用/禁用
        updatable_fields = {"enabled"}
        for field_name in payload.model_fields_set:
            if field_name not in updatable_fields:
                raise HTTPException(status_code=400, detail={"code": 40255, "message": "内置规则仅允许启用/禁用"})

    if payload.match_type is not None and payload.match_type not in {"regex", "contains", "equals", "starts_with"}:
        raise HTTPException(status_code=400, detail={"code": 40251, "message": "match_type不合法"})
    if payload.action is not None and payload.action not in {"block", "allow", "log", "captcha"}:
        raise HTTPException(status_code=400, detail={"code": 40252, "message": "action不合法"})
    if payload.severity is not None and payload.severity not in {"critical", "high", "medium", "low", "info"}:
        raise HTTPException(status_code=400, detail={"code": 40253, "message": "severity不合法"})

    match_type = payload.match_type if payload.match_type is not None else rule.match_type
    pattern = payload.pattern if payload.pattern is not None else rule.pattern
    _validate_rule_pattern(match_type, pattern)

    if payload.name is not None:
        rule.name = payload.name
    if payload.description is not None:
        rule.description = payload.description
    if payload.detection_target is not None:
        rule.detection_target_json = payload.detection_target
    if payload.match_type is not None:
        rule.match_type = payload.match_type
    if payload.pattern is not None:
        rule.pattern = payload.pattern
    if payload.action is not None:
        rule.action = payload.action
    if payload.severity is not None:
        rule.severity = payload.severity
    if payload.priority is not None:
        rule.priority = payload.priority
    if payload.tags is not None:
        rule.tags_json = payload.tags
    if payload.enabled is not None:
        rule.enabled = payload.enabled

    await db.commit()
    await db.refresh(rule)
    return rule


async def delete_rule(db: AsyncSession, rule: Rule) -> None:
    if rule.is_builtin:
        raise HTTPException(status_code=400, detail={"code": 40256, "message": "内置规则不可删除"})
    await db.delete(rule)
    await db.commit()


def _extract_targets_for_test(url: str, headers: dict, body: str, targets: list[str]) -> list[str]:
    values: list[str] = []
    parsed = urlparse(url)

    if "all" in targets:
        targets = ["url_path", "url_params", "headers", "body", "cookie"]

    if "url_path" in targets:
        values.append(parsed.path or "")
    if "url_params" in targets:
        values.append(parsed.query or "")
    if "headers" in targets:
        values.append("\n".join(f"{k}: {v}" for k, v in headers.items()))
    if "body" in targets:
        values.append(body)
    if "cookie" in targets:
        values.append(headers.get("Cookie", ""))

    return [item for item in values if item]


def _match_rule(match_type: str, pattern: str, content: str) -> str | None:
    if match_type == "regex":
        m = re.search(pattern, content, re.IGNORECASE)
        return m.group(0) if m else None
    if match_type == "contains":
        return pattern if pattern.lower() in content.lower() else None
    if match_type == "equals":
        return content if content.lower() == pattern.lower() else None
    if match_type == "starts_with":
        return pattern if content.lower().startswith(pattern.lower()) else None
    return None


async def test_rules(db: AsyncSession, *, method: str, url: str, headers: dict, body: str) -> list[dict]:
    _ = method
    result = await db.execute(select(Rule).where(Rule.enabled == True).order_by(Rule.priority.asc(), Rule.id.asc()))
    rules = result.scalars().all()
    hits: list[dict] = []

    for rule in rules:
        values = _extract_targets_for_test(url, headers, body, rule.detection_target_json or ["all"])
        matched_content = None
        for content in values:
            matched_content = _match_rule(rule.match_type, rule.pattern, content)
            if matched_content is not None:
                break

        if matched_content is not None:
            hits.append(
                {
                    "rule_id": rule.id,
                    "rule_code": rule.rule_code,
                    "name": rule.name,
                    "severity": rule.severity,
                    "action": rule.action,
                    "matched_content": matched_content,
                }
            )

    return hits


async def import_rules(db: AsyncSession, items: list[RuleCreate]) -> int:
    if not items:
        return 0

    codes = [item.rule_code for item in items]
    if len(set(codes)) != len(codes):
        raise HTTPException(status_code=400, detail={"code": 40257, "message": "导入规则中存在重复rule_code"})

    exists = await db.execute(select(Rule.rule_code).where(Rule.rule_code.in_(codes)))
    existed_codes = {row[0] for row in exists.all()}
    if existed_codes:
        raise HTTPException(status_code=400, detail={"code": 40254, "message": f"rule_code重复: {', '.join(sorted(existed_codes))}"})

    created = 0
    for item in items:
        _validate_rule_payload(item)
        rule = Rule(
            rule_code=item.rule_code,
            name=item.name,
            description=item.description,
            category="custom",
            pattern=item.pattern,
            action=item.action,
            severity=item.severity,
            enabled=item.enabled,
            priority=item.priority,
            detection_target_json=item.detection_target,
            match_type=item.match_type,
            tags_json=item.tags,
            is_builtin=False,
        )
        db.add(rule)
        created += 1

    await db.commit()
    return created
