"""把账本的实际查询结果格式化为一条 QQ 回复。"""

from collections.abc import Callable
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.views import _ledger_totals, execute_ledger_query, run_ledger_query
from app.core.config import AIConfig
from app.ledger_query import QUESTION_MAX_LENGTH, interpret_qq_ledger_question
from app.qq_conversation import History, answer_from_records
from app.weekly_todo_push import MAX_BYTES

_DIRECTIONS = {"expense": "付款", "refund": "退款", "income": "收入"}
_SORT_LABELS = {
    "date_desc": "最新优先",
    "date_asc": "最早优先",
    "amount_desc": "金额从高到低",
    "amount_asc": "金额从低到高",
}
_PREVIEW_LIMIT = 4


def _money(minor: int) -> str:
    yuan, cents = divmod(abs(minor), 100)
    return f"{'−' if minor < 0 else ''}¥{yuan:,}.{cents:02d}"


def _short_text(value: str, limit: int) -> str:
    cleaned = " ".join(value.split())
    return cleaned if len(cleaned) <= limit else cleaned[:limit - 1] + "…"


def format_ledger_reply(result: dict[str, Any]) -> str:
    scope = result["scope"]
    start, end = scope.date_from, scope.date_to
    if start and end:
        period = str(start) if start == end else f"{start} 至 {end}"
    elif start or end:
        period = f"{start} 起" if start else f"截至 {end}"
    else:
        period = "全部账目"
    filters = [
        f"{label} {_short_text(value, 20)}"
        for label, value in (
            ("交易对象", scope.vendor_name), ("空间", scope.space_name),
            ("阶段", scope.stage_name), ("标题含", scope.keyword),
        )
        if value
    ]
    amount_min = scope.amount_min_minor
    amount_max = scope.amount_max_minor
    if amount_min is not None and amount_max is not None:
        amount_filter = (
            f"金额 {_money(amount_min)}"
            if amount_min == amount_max
            else f"金额 {_money(amount_min)} 至 {_money(amount_max)}"
        )
    elif amount_min is not None:
        amount_filter = f"金额 ≥ {_money(amount_min)}"
    elif amount_max is not None:
        amount_filter = f"金额 ≤ {_money(amount_max)}"
    else:
        amount_filter = ""
    if amount_filter:
        filters.append(amount_filter)
    totals = result["totals"]
    lines = [f"净支出 {_money(totals['net_expense_minor'])}", f"装修账本 · {period}"]
    if filters:
        lines.append(" · ".join(filters))
    sort = result.get("sort", "date_desc")
    limit = result.get("limit")
    if sort != "date_desc" or limit is not None:
        ordering = [_SORT_LABELS.get(sort, sort)]
        if limit is not None:
            ordering.append(f"取前 {limit} 笔")
        lines.append("结果顺序 · " + " · ".join(ordering))
    lines.extend([
        " · ".join(
            f"{label} {_money(totals[f'{key}_minor'])}" for key, label in _DIRECTIONS.items()
        ),
        "",
    ])
    entries = result["ledger_entries"]
    matched_count = int(result.get("matched_count", len(entries)))
    label = _DIRECTIONS.get(result["metric"], "") + "流水"
    if not entries:
        return "\n".join([*lines, f"没有匹配的{label}。"])
    shown = entries[:_PREVIEW_LIMIT]
    if matched_count > len(entries):
        if len(entries) > _PREVIEW_LIMIT:
            lines.append(
                f"【{label} · 共 {matched_count} 笔，按条件取前 {len(entries)} 笔，"
                f"此处列前 {len(shown)} 笔】"
            )
        else:
            lines.append(f"【{label} · 共 {matched_count} 笔，按条件取前 {len(entries)} 笔】")
    elif len(entries) > _PREVIEW_LIMIT:
        lines.append(f"【{label} · 共 {matched_count} 笔，此处列前 {len(shown)} 笔】")
    else:
        lines.append(f"【{label} · {matched_count} 笔】")
    for entry in shown:
        date = entry.get("occurred_date") or "日期待补充"
        vendor = (entry.get("vendor") or {}).get("name") or "未填写交易对象"
        detail = f"{_short_text(entry['title'], 40)}｜{_short_text(vendor, 24)}"
        direction = _DIRECTIONS[entry["direction"]]
        lines.append(f"• {date} {direction} {_money(entry['amount_minor'])}｜{detail}")
    if matched_count > len(shown):
        lines.append("完整流水见 HomeBuild Log 账本。")
    return "\n".join(lines)


def ledger_reply(question: str, query: Callable[[str], dict[str, Any]]) -> str:
    try:
        return format_ledger_reply(query(question.strip()))
    except HTTPException as exc:
        return str(exc.detail)


def _ledger_evidence(result: dict[str, Any], group_by: str | None) -> dict[str, Any]:
    entries = result["ledger_entries"]
    preview = [{
        "date": entry.get("occurred_date"),
        "title": _short_text(entry["title"], 100),
        "note": _short_text(entry.get("description") or "", 140),
        "vendor": (entry.get("vendor") or {}).get("name"),
        "direction": entry["direction"],
        "amount_minor": entry["amount_minor"],
    } for entry in entries[:12]]
    evidence = {
        "scope": result["scope"].model_dump(mode="json"),
        "metric": result["metric"], "sort": result["sort"], "limit": result["limit"],
        "totals_minor": result["totals"],
        "matched_count": result["matched_count"],
        "entries": preview,
    }
    if group_by is not None:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for entry in entries:
            label = (
                (entry.get("vendor") or {}).get("name") or "未填写交易对象"
                if group_by == "vendor" else (entry.get("occurred_date") or "日期待补充")[:7]
            )
            grouped.setdefault(label, []).append(entry)
        groups = [
            {"name": label, "count": len(rows), **_ledger_totals(rows)[0]}
            for label, rows in grouped.items()
        ]
        metric = result["metric"]
        key = f"{metric}_minor" if metric in _DIRECTIONS else "net_expense_minor"
        groups.sort(key=lambda row: (-row[key], row["name"]))
        evidence.update(
            group_by=group_by, group_count=len(groups), groups=groups[:16], group_sort_metric=key,
        )
    return evidence


def conversational_ledger_reply(
    session_factory: Callable[[], Session], config: AIConfig, client: httpx.Client,
    question: str, *, history: History = (),
) -> str:
    if len(question) > QUESTION_MAX_LENGTH:
        return f"查账问题最多 {QUESTION_MAX_LENGTH} 字。"
    try:
        if not question:
            return format_ledger_reply(run_ledger_query(session_factory, config, client, ""))
        plan = interpret_qq_ledger_question(config, client, question, history=history)
        filter_text = "\n".join([*(prior_question for prior_question, _ in history), question])
        queries = plan.queries
        if plan.group_by:
            queries = [query.model_copy(update={"limit": None}) for query in queries]
        with session_factory() as db:
            db.execute(text("BEGIN"))
            results = [execute_ledger_query(db, filter_text, query) for query in queries]
        reports = [_ledger_evidence(result, plan.group_by) for result in results]
        evidence = {"queries": reports}
        if len(results) == 2:
            first, second = (result["totals"] for result in results)
            evidence["first_minus_second_minor"] = {
                key: value - second[key] for key, value in first.items()
            }
        fallback_sections = [format_ledger_reply(result) for result in results]
        if len(results) > 1:
            fallback_sections = [
                "\n".join(section.splitlines()[:3]) for section in fallback_sections
            ]
        fallback = "\n\n".join(fallback_sections)
        if len(fallback.encode()) > MAX_BYTES:
            fallback = fallback.encode()[:MAX_BYTES - 3].decode(errors="ignore") + "…"
        return answer_from_records(
            config, client, question, evidence, fallback, history=history,
        )
    except HTTPException as exc:
        return str(exc.detail)
    except SQLAlchemyError:
        return "账本暂时读不到，请稍后再试。"
