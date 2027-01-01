from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.analytics import (
    STATUS_LABELS,
    TYPE_LABELS,
    base_record_analytics,
    distribution,
    money_trend,
)
from app.api.dependencies import User, open_session
from app.api.domain import _archive_text
from app.core.config import AIConfig
from app.db import create_session_factory
from app.domain_models import (
    DEFAULT_PROJECT_ID,
    Material,
    Pitfall,
    ProjectStage,
    Record,
    RecordRelation,
    ResearchEntry,
    Space,
    Vendor,
)
from app.ledger_query import (
    QUESTION_MAX_LENGTH,
    LedgerQueryDraft,
    LedgerQueryScope,
    LedgerQuestion,
    LedgerSort,
    clarify_message,
    interpret_ledger_question,
)
from app.ledger_rules import is_effective_ledger
from app.models import SourceEntry
from app.pitfall_service import pitfall_json
from app.projections import (
    effective_date,
    list_project_records,
    record_matches,
    serialize_records,
)
from app.topic_models import IssueActivity, Topic

router = APIRouter(tags=["views"])


def _relations(db: Session) -> list[RecordRelation]:
    return list(
        db.scalars(
            select(RecordRelation).where(RecordRelation.project_id == DEFAULT_PROJECT_ID)
        ).all()
    )


def _ledger_totals(records: list[dict[str, Any]]) -> tuple[dict[str, int], list[dict[str, Any]]]:
    non_cny = [item for item in records if item.get("currency", "CNY") != "CNY"]
    if non_cny:
        raise HTTPException(
            status_code=409,
            detail="检测到非人民币历史记录，请先核对数据后再查看账本。",
        )

    totals = {
        "expense_minor": 0,
        "refund_minor": 0,
        "income_minor": 0,
        "net_expense_minor": 0,
    }
    direction_fields = {
        "expense": "expense_minor",
        "refund": "refund_minor",
        "income": "income_minor",
    }
    effective = [record for record in records if is_effective_ledger(record)]
    for record in effective:
        field = direction_fields.get(record["direction"])
        if field:
            totals[field] += int(record["amount_minor"])
    totals["net_expense_minor"] = (
        totals["expense_minor"] - totals["refund_minor"] - totals["income_minor"]
    )
    return totals, effective


def _filtered_records(
    db: Session,
    *,
    keyword: str | None = None,
    record_type: str | None = None,
    space_id: str | None = None,
    stage_id: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[list[Record], dict[str, dict[str, Any]]]:
    records = list_project_records(db)
    serialized = serialize_records(db, records)
    selected = [
        record
        for record in records
        if record_matches(
            serialized[record.id],
            keyword=keyword,
            record_type=record_type,
            space_id=space_id,
            stage_id=stage_id,
            status=status,
            date_from=date_from,
            date_to=date_to,
        )
    ]
    return selected, serialized


@router.get("/timeline")
def timeline(
    request: Request,
    user: User,
    q: str | None = Query(default=None, max_length=200),
    record_type: str | None = None,
    space_id: str | None = None,
    stage_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    db = open_session(request)
    try:
        records, serialized = _filtered_records(
            db,
            keyword=q,
            record_type=record_type,
            space_id=space_id,
            stage_id=stage_id,
            date_from=date_from,
            date_to=date_to,
        )
        selected_ids = {record.id for record in records}
        related_by_event: dict[str, list[str]] = defaultdict(list)
        related_non_events: set[str] = set()
        for relation in _relations(db):
            if (
                relation.from_record_id not in selected_ids
                or relation.to_record_id not in selected_ids
            ):
                continue
            first = serialized[relation.from_record_id]
            second = serialized[relation.to_record_id]
            if first["record_type"] == "event" and second["record_type"] != "event":
                related_by_event[first["id"]].append(second["id"])
                related_non_events.add(second["id"])
            elif second["record_type"] == "event" and first["record_type"] != "event":
                related_by_event[second["id"]].append(first["id"])
                related_non_events.add(first["id"])

        items: list[dict[str, Any]] = []
        for record in records:
            summary = serialized[record.id]
            if summary["record_type"] != "event" and summary["id"] in related_non_events:
                continue
            items.append(
                {
                    "record": summary,
                    "related_records": [
                        serialized[record_id]
                        for record_id in dict.fromkeys(related_by_event.get(record.id, []))
                    ],
                }
            )

        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in items:
            item_date = effective_date(item["record"])
            date_key = item_date.isoformat() if item_date else "unknown"
            groups[date_key].append(item)
        ordered_keys = sorted((key for key in groups if key != "unknown"), reverse=True)
        if "unknown" in groups:
            ordered_keys.append("unknown")
        return {
            "groups": [
                {
                    "date_key": key,
                    "label": (
                        "时间待补充"
                        if key == "unknown"
                        else f"{key[:4]}年{int(key[5:7])}月{int(key[8:10])}日"
                    ),
                    "items": groups[key],
                }
                for key in ordered_keys
            ],
            "total": len(items),
            "analytics": base_record_analytics(
                [serialized[record.id] for record in records]
            ),
        }
    finally:
        db.close()


def _ledger_search_fields(entry: dict[str, Any]) -> tuple[str, ...]:
    return (
        entry["title"],
        entry.get("description") or "",
        (entry.get("vendor") or {}).get("name", ""),
        (entry.get("stage") or {}).get("name", ""),
        *(space["name"] for space in entry.get("spaces", ())),
        *(material["name"] for material in entry.get("materials", ())),
    )


def _ledger_entries(
    db: Session,
    *,
    vendor_id: str | None = None,
    space_id: str | None = None,
    stage_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    keyword: str | None = None,
    expanded_keywords: tuple[str, ...] | None = None,
    amount_min_minor: int | None = None,
    amount_max_minor: int | None = None,
    sort: LedgerSort = "date_desc",
) -> list[dict[str, Any]]:
    records = list_project_records(db, record_type="ledger")
    keywords = (keyword,) if expanded_keywords is None else expanded_keywords
    search_terms = tuple(filter(None, map(_archive_text, keywords)))

    def matches_keyword(entry: dict[str, Any]) -> bool:
        if not search_terms:
            return True
        values = (
            _ledger_search_fields(entry) if expanded_keywords is not None else (entry["title"],)
        )
        return any(term in _archive_text(value) for value in values for term in search_terms)

    selected = [
        entry
        for entry in serialize_records(db, records).values()
        if record_matches(
            entry,
            space_id=space_id,
            stage_id=stage_id,
            date_from=date_from,
            date_to=date_to,
        )
        and (not vendor_id or entry.get("vendor_id") == vendor_id)
        and matches_keyword(entry)
        and (
            amount_min_minor is None
            or int(entry.get("amount_minor") or 0) >= amount_min_minor
        )
        and (
            amount_max_minor is None
            or int(entry.get("amount_minor") or 0) <= amount_max_minor
        )
    ]
    # 缺失发生日期的记录始终排在日期排序之后，金额排序以日期倒序作为并列次序。
    if sort == "date_asc":
        return sorted(
            selected,
            key=lambda record: (
                not record.get("occurred_date"),
                record.get("occurred_date") or "",
                record.get("created_at") or "",
                record["id"],
            ),
        )
    by_date_desc = sorted(
        selected,
        key=lambda record: (
            record.get("occurred_date") or "",
            record.get("created_at") or "",
            record["id"],
        ),
        reverse=True,
    )
    if sort == "date_desc":
        return by_date_desc
    return sorted(
        by_date_desc,
        key=lambda record: int(record.get("amount_minor") or 0),
        reverse=sort == "amount_desc",
    )


LEDGER_ARCHIVES = (
    ("vendor_name", Vendor, "vendor_id", "商家"),
    ("space_name", Space, "space_id", "空间"),
    ("stage_name", ProjectStage, "stage_id", "装修阶段"),
)


def _validate_ledger_terms(question: str, scope: LedgerQueryScope) -> None:
    question_key = _archive_text(question)
    if any(
        value and _archive_text(value) not in question_key
        for value in (scope.vendor_name, scope.space_name, scope.stage_name, scope.keyword)
    ):
        raise HTTPException(422, "有查询条件无法从原问题确认，请用档案名称或账目标题再问一次。")


def _ledger_scope_filters(db: Session, question: str, scope: LedgerQueryScope) -> dict[str, str]:
    _validate_ledger_terms(question, scope)
    filters = {}
    for field, model, key, label in LEDGER_ARCHIVES:
        name = getattr(scope, field)
        if name is None:
            continue
        name_key = _archive_text(name)
        entities = db.execute(select(model.id, model.name).where(
            model.project_id == DEFAULT_PROJECT_ID
        )).all()
        matches = [entity for entity in entities if _archive_text(entity.name) == name_key]
        if not matches:
            raise HTTPException(422, f"找不到对应的{label}，请用档案中的完整名称重试。")
        if len(matches) > 1:
            raise HTTPException(422, f"有同名{label}，请改用日期或账目标题指定查询范围。")
        filters[key] = matches[0].id
        setattr(scope, field, matches[0].name)
    return filters


def run_ledger_query(
    session_factory: Callable[[], Session],
    ai_config: AIConfig,
    http_client: httpx.Client,
    question: str,
    *,
    today: date | None = None,
) -> dict[str, Any]:
    question = question.strip()
    if len(question) > QUESTION_MAX_LENGTH:
        raise HTTPException(422, f"查账问题最多 {QUESTION_MAX_LENGTH} 字。")
    # QQ 空指令直接查询全部账目，不需要模型推断范围。
    draft = (
        interpret_ledger_question(ai_config, http_client, question, today=today)
        if question else LedgerQueryDraft(metric="all", scope=LedgerQueryScope())
    )
    with session_factory() as db:
        return execute_ledger_query(db, question, draft)


def execute_ledger_query(
    db: Session, question: str, draft: LedgerQueryDraft, *,
    resolved_filters: dict[str, str] | None = None,
    expanded_keywords: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    scope = draft.scope
    if draft.metric == "clarify":
        raise HTTPException(422, clarify_message(draft.clarify_reason))
    if scope.date_from and scope.date_to and scope.date_from > scope.date_to:
        raise HTTPException(422, "查账的开始日期晚于结束日期，请核对后重试。")
    if (
        scope.amount_min_minor is not None
        and scope.amount_max_minor is not None
        and scope.amount_min_minor > scope.amount_max_minor
    ):
        raise HTTPException(422, "查账的金额下限高于上限，请核对后重试。")

    filters = resolved_filters
    if filters is None:
        filters = _ledger_scope_filters(db, question, scope)
    entries = _ledger_entries(
        db,
        date_from=scope.date_from,
        date_to=scope.date_to,
        keyword=scope.keyword,
        expanded_keywords=expanded_keywords,
        amount_min_minor=scope.amount_min_minor,
        amount_max_minor=scope.amount_max_minor,
        sort=draft.sort,
        **filters,
    )
    totals, effective = _ledger_totals(entries)
    if draft.metric in {"expense", "refund", "income"}:
        effective = [entry for entry in effective if entry["direction"] == draft.metric]
    matched_count = len(effective)
    if draft.limit is not None:
        effective = effective[:draft.limit]
    return {
        "metric": draft.metric,
        "scope": scope,
        "sort": draft.sort,
        "limit": draft.limit,
        "matched_count": matched_count,
        "totals": totals,
        "ledger_entries": effective,
    }


@router.post("/ledger/query")
def ledger_query(request: Request, body: LedgerQuestion, user: User) -> dict[str, Any]:
    state = request.app.state
    return run_ledger_query(
        create_session_factory(state.engine), state.secrets.get_ai_config(),
        state.ai_http_client, body.question,
    )


@router.get("/ledger/summary")
def ledger_summary(
    request: Request,
    user: User,
    vendor_id: str | None = None,
    space_id: str | None = None,
    stage_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    db = open_session(request)
    try:
        selected = _ledger_entries(
            db, vendor_id=vendor_id, space_id=space_id, stage_id=stage_id,
            date_from=date_from, date_to=date_to,
        )
        totals, effective_ledgers = _ledger_totals(selected)

        vendor_amounts: dict[str, int] = defaultdict(int)
        for ledger in effective_ledgers:
            vendor = ledger.get("vendor")
            if not vendor:
                continue
            amount = int(ledger.get("amount_minor") or 0)
            vendor_amounts[vendor["name"]] += (
                amount if ledger["direction"] == "expense" else -amount
            )

        return {
            "totals": totals,
            "ledger_entries": selected,
            "analytics": {
                "money_trend": money_trend(selected),
                "payment_composition": [
                    {"key": "expense", "label": "付款", "value": totals["expense_minor"]},
                    {
                        "key": "refund",
                        "label": "退款",
                        "value": totals["refund_minor"],
                    },
                    {
                        "key": "income",
                        "label": "收入",
                        "value": totals["income_minor"],
                    },
                ],
                "vendor_distribution": [
                    {"key": name, "label": name, "value": amount}
                    for name, amount in sorted(
                        vendor_amounts.items(), key=lambda item: (-item[1], item[0])
                    )
                ],
            },
        }
    finally:
        db.close()


@router.get("/issues/board")
def issues_board(
    request: Request,
    user: User,
    space_id: str | None = None,
    status: str | None = None,
    severity: str | None = None,
) -> dict[str, Any]:
    db = open_session(request)
    try:
        records = list_project_records(db)
        serialized = serialize_records(db, records)
        # 卡片和所有分布共用交集筛选结果，避免图表与明细口径不一致。
        issues = [
            serialized[record.id]
            for record in records
            if record.record_type == "issue"
            and record_matches(serialized[record.id], space_id=space_id)
            and (not status or serialized[record.id]["status"] == status)
            and (not severity or serialized[record.id].get("severity") == severity)
        ]
        status_meta = [
            ("pending", "待处理"),
            ("in_progress", "处理中"),
            ("done", "已完成"),
        ]
        cards_by_status: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for issue in issues:
            cards_by_status[issue["status"]].append(
                {
                    **issue,
                    "source_count": len(issue["source_refs"]),
                    "attachment_count": len(issue["attachment_ids"]),
                }
            )
        return {
            "columns": [
                {"status": status, "label": label, "items": cards_by_status.get(status, [])}
                for status, label in status_meta
            ],
            "total": len(issues),
            "analytics": {
                "status_distribution": distribution(
                    (item["status"] for item in issues), STATUS_LABELS
                ),
                "space_distribution": distribution(
                    space["name"]
                    for item in issues
                    for space in (item["spaces"] or [{"name": "未指定空间"}])
                ),
                "severity_distribution": distribution(
                    (item.get("severity") for item in issues),
                    {"low": "低", "medium": "中", "high": "高"},
                ),
            },
        }
    finally:
        db.close()


@router.get("/spaces/{space_id}/archive")
def space_archive(space_id: str, request: Request, user: User) -> dict[str, Any]:
    db = open_session(request)
    try:
        spaces = list(
            db.scalars(
                select(Space)
                .where(Space.project_id == DEFAULT_PROJECT_ID, Space.archived_at.is_(None))
                .order_by(Space.created_at)
            ).all()
        )
        by_id = {space.id: space for space in spaces}
        selected = by_id.get(space_id)
        if selected is None:
            raise HTTPException(status_code=404, detail="空间不存在。")
        child_ids: dict[str | None, list[str]] = defaultdict(list)
        for space in spaces:
            child_ids[space.parent_id].append(space.id)
        descendant_ids: set[str] = set()
        pending = [space_id]
        while pending:
            current = pending.pop()
            if current in descendant_ids:
                continue
            descendant_ids.add(current)
            pending.extend(child_ids.get(current, []))

        breadcrumbs: list[dict[str, str]] = []
        ancestor_ids: set[str] = set()
        cursor: Space | None = selected
        while cursor is not None:
            breadcrumbs.append({"id": cursor.id, "name": cursor.name})
            ancestor_ids.add(cursor.id)
            cursor = by_id.get(cursor.parent_id) if cursor.parent_id else None
        breadcrumbs.reverse()

        records = list_project_records(db)
        serialized = serialize_records(db, records)
        # 根空间代表整个项目；子空间同时继承父级公共记录并聚合全部下级记录。
        is_root = selected.kind == "house" and selected.parent_id is None
        scope_ids = ancestor_ids | descendant_ids
        matched = [
            serialized[record.id]
            for record in records
            if is_root or scope_ids.intersection(serialized[record.id]["space_ids"])
        ]
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in matched:
            grouped[record["record_type"]].append(record)
        material_map = {
            material["id"]: material
            for record in matched
            for material in record["materials"]
        }
        ledger_totals, _ = _ledger_totals(
            [record for record in matched if record["record_type"] == "ledger"]
        )
        return {
            "space": {
                "id": selected.id,
                "name": selected.name,
                "kind": selected.kind,
                "parent_id": selected.parent_id,
            },
            "breadcrumbs": breadcrumbs,
            "children": [
                {
                    "id": by_id[item_id].id,
                    "name": by_id[item_id].name,
                    "kind": by_id[item_id].kind,
                    "parent_id": by_id[item_id].parent_id,
                }
                for item_id in child_ids.get(space_id, [])
            ],
            "descendant_ids": sorted(descendant_ids),
            "summary": {
                "record_count": len(matched),
                "unclosed_issue_count": sum(
                    1
                    for record in matched
                    if record["record_type"] == "issue" and record["status"] != "done"
                ),
                "measurement_count": len(grouped.get("measurement", [])),
                "material_count": len(material_map),
            },
            "records_by_type": grouped,
            "materials": list(material_map.values()),
            "analytics": {
                "type_distribution": distribution(
                    (record["record_type"] for record in matched), TYPE_LABELS
                ),
                "issue_status_distribution": distribution(
                    (
                        record["status"]
                        for record in matched
                        if record["record_type"] == "issue"
                    ),
                    STATUS_LABELS,
                ),
                **ledger_totals,
            },
        }
    finally:
        db.close()


def _search_excerpt(text: str, query: str) -> str:
    start = max(0, text.casefold().find(query.casefold()) - 45)
    return ("…" if start else "") + text[start:start + 180] + (
        "…" if len(text) > start + 180 else ""
    )


@router.get("/search")
def search(
    request: Request,
    user: User,
    q: str | None = Query(default=None, max_length=200),
    record_type: str | None = None,
    space_id: str | None = None,
    stage_id: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    if not q and not any([record_type, space_id, stage_id, status, date_from, date_to]):
        raise HTTPException(status_code=400, detail="请输入关键词或至少选择一个筛选条件。")
    db = open_session(request)
    try:
        records, serialized = _filtered_records(
            db,
            keyword=None,
            record_type=record_type,
            space_id=space_id,
            stage_id=stage_id,
            status=status,
            date_from=date_from,
            date_to=date_to,
        )
        record_results = []
        keyword = q.casefold() if q else None

        def contains(*values: Any) -> bool:
            return bool(keyword) and any(
                keyword in str(value or "").casefold() for value in values
            )

        # 过程内容归属于父记录，批量匹配并去重，定位元数据仅携带真实命中。
        process_matches: dict[str, list[dict[str, str]]] = defaultdict(list)
        record_ids = [record.id for record in records]
        if keyword and record_ids:
            for entry in db.scalars(select(ResearchEntry).where(
                ResearchEntry.record_id.in_(record_ids),
            ).order_by(ResearchEntry.created_at, ResearchEntry.id)).all():
                values = [entry.content, *entry.sources, entry.uncertainties]
                matching = next((str(value) for value in values if contains(value)), None)
                if matching:
                    process_matches[entry.record_id].append({
                        "kind": "research_entry", "id": entry.id,
                        "excerpt": _search_excerpt(matching, q or ""),
                    })
            for activity in db.scalars(select(IssueActivity).where(
                IssueActivity.record_id.in_(record_ids),
            ).order_by(IssueActivity.created_at, IssueActivity.id)).all():
                if contains(activity.content):
                    process_matches[activity.record_id].append({
                        "kind": "issue_activity", "id": activity.id,
                        "excerpt": _search_excerpt(activity.content or "", q or ""),
                    })
        for record in records:
            row = serialized[record.id]
            if not keyword or record_matches(row, keyword=q) or process_matches[record.id]:
                record_results.append({**row, "search_matches": process_matches[record.id]})

        sources = []
        materials = []
        vendors = []
        spaces = []
        topics = []
        pitfalls = []
        if keyword:
            topics = [{key: getattr(item, key) for key in (
                "id", "name", "goal", "current_situation", "status",
            )} for item in db.scalars(select(Topic).where(
                Topic.project_id == DEFAULT_PROJECT_ID,
            ).order_by(Topic.updated_at.desc(), Topic.id)).all()
                if contains(item.name, item.goal, item.current_situation)]
            for item in db.scalars(select(Pitfall).where(
                Pitfall.project_id == DEFAULT_PROJECT_ID,
            ).order_by(Pitfall.created_at.desc(), Pitfall.id)).all():
                matches = [{"kind": "pitfall_resolution", "id": row.id,
                            "excerpt": _search_excerpt(row.content, q or "")}
                           for row in item.resolutions if contains(row.content)]
                if contains(item.description) or matches:
                    pitfalls.append({**pitfall_json(item, db), "search_matches": matches})
            sources = [
                {
                    "id": item.id,
                    "original_text": item.original_text,
                    "captured_at": item.captured_at,
                    "reported_time_text": item.reported_time_text,
                }
                for item in db.scalars(
                    select(SourceEntry).where(
                        SourceEntry.project_id == DEFAULT_PROJECT_ID,
                        or_(
                            SourceEntry.original_text.contains(q),
                            SourceEntry.reported_time_text.contains(q),
                        ),
                    )
                ).all()
            ]
            materials = [
                {"id": item.id, "name": item.name, "brand": item.brand, "model": item.model}
                for item in db.scalars(
                    select(Material).where(Material.project_id == DEFAULT_PROJECT_ID)
                ).all()
                if contains(item.name, item.notes, item.brand, item.model, item.color, item.finish)
            ]
            vendors = [
                {"id": item.id, "name": item.name, "notes": item.notes}
                for item in db.scalars(
                    select(Vendor).where(Vendor.project_id == DEFAULT_PROJECT_ID)
                ).all()
                if contains(item.name, item.notes)
            ]
            spaces = [
                {"id": item.id, "name": item.name, "kind": item.kind, "parent_id": item.parent_id}
                for item in db.scalars(
                    select(Space).where(
                        Space.project_id == DEFAULT_PROJECT_ID, Space.archived_at.is_(None)
                    )
                ).all()
                if contains(item.name, item.kind)
            ]

        groups = {
            "sources": sources,
            "records": record_results,
            "materials": materials,
            "vendors": vendors,
            "spaces": spaces,
            "topics": topics,
            "pitfalls": pitfalls,
        }
        return {
            "query": q,
            "counts": {key: len(items) for key, items in groups.items()},
            "groups": {key: items[offset : offset + limit] for key, items in groups.items()},
            "limit": limit,
            "offset": offset,
        }
    finally:
        db.close()
