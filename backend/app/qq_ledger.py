"""把账本的实际查询结果格式化为一条 QQ 回复。"""

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException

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
