"""只读周待办清单，经 QQ 官方接口定时发送。"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo

from app.qq_bot_client import PageError

BEIJING = ZoneInfo("Asia/Shanghai")
SEND_TIMES = (dt.time(9, 30), dt.time(19, 30))
MAX_BYTES = 1900
LOG = logging.getLogger(__name__)


def next_slot(now: dt.datetime) -> dt.datetime:
    local = now.astimezone(BEIJING)
    for slot in SEND_TIMES:
        candidate = dt.datetime.combine(local.date(), slot, BEIJING)
        if candidate > local:
            return candidate
    return dt.datetime.combine(local.date() + dt.timedelta(days=1), SEND_TIMES[0], BEIJING)


def read_lists(
    database: Path, now: dt.datetime, *, pending_only: bool = False,
) -> tuple[list[str], list[str] | None]:
    today = now.astimezone(BEIJING).date()
    monday = today - dt.timedelta(days=today.weekday())
    next_monday = monday + dt.timedelta(days=7)
    pending_query = "SELECT date, text FROM weekly_todos WHERE done = 0"
    pending_limits = ()
    if not pending_only:
        pending_query += " AND date >= ? AND date < ?"
        pending_limits = (monday.isoformat(), next_monday.isoformat())
    done_lines = None
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        pending = db.execute(
            pending_query + " ORDER BY date, created_at, id", pending_limits,
        ).fetchall()
        if not pending_only:
            midnight = dt.datetime.combine(today, dt.time(), BEIJING)
            limits = tuple(
                value.astimezone(dt.UTC).replace(tzinfo=None).isoformat(
                    sep=" ", timespec="microseconds",
                )
                for value in (midnight, now)
            )
            completed = db.execute(
                "SELECT text FROM weekly_todos "
                "WHERE done = 1 AND completed_at >= ? AND completed_at <= ? "
                "ORDER BY completed_at DESC, id",
                limits,
            ).fetchall()
            done_lines = [f"• {' '.join(text.split())}" for (text,) in completed]
    open_lines = []
    for value, text in pending:
        planned = dt.date.fromisoformat(value)
        marker = "逾期 " if planned < today else "今天 " if planned == today else ""
        open_lines.append(f"• 【{marker}{planned:%m-%d}】{' '.join(text.split())}")
    return open_lines, done_lines


def render_pages(pending: list[str], completed: list[str] | None, now: dt.datetime) -> list[str]:
    today = now.astimezone(BEIJING).date()
    monday = today - dt.timedelta(days=today.weekday())
    sunday = monday + dt.timedelta(days=6)
    header = f"装修周待办 · 本周 {monday:%m-%d} 至 {sunday:%m-%d}"
    if completed is None:
        header = "装修周待办 · 当前未完成"
    sections = [("未解决待办" if completed is None else "本周未办", pending)]
    if completed is not None:
        sections.append(("今日已办", completed))
    return render_sections(header, sections)


def render_sections(header: str, sections: list[tuple[str, list[str]]]) -> list[str]:
    # 预留页码与章节标题，每条事项独占一行。
    page_budget = MAX_BYTES - len(header.encode()) - 40
    pages: list[str] = []
    current = ""
    for label, lines in sections:
        heading = f"【{label} · {len(lines)} 项】"
        for index, line in enumerate(lines or ["无"]):
            budget = page_budget - len(heading.encode()) - 3
            if len(line.encode()) > budget:
                line = line.encode()[:budget - 3].decode(errors="ignore") + "…"
            prefix = f"\n\n{heading}\n" if index == 0 else "\n"
            if len((current + prefix + line).encode()) > page_budget:
                pages.append(current)
                current = f"\n\n{heading}\n{line}"
            else:
                current += prefix + line
    pages.append(current)
    total = len(pages)
    return [
        header + (f" · {index}/{total}" if total > 1 else "") + body
        for index, body in enumerate(pages, 1)
    ]


def claim_attempt(db: sqlite3.Connection, slot: dt.datetime) -> bool:
    # 先登记再发送，超时或重启时不重复提交结果未知的消息。
    cutoff = (slot - dt.timedelta(days=7)).isoformat()
    db.execute("DELETE FROM attempts WHERE slot < ?", (cutoff,))
    result = db.execute("INSERT OR IGNORE INTO attempts VALUES (?)", (slot.isoformat(),))
    if not result.rowcount:
        return False
    db.execute("DELETE FROM weekly_result")
    db.execute("INSERT INTO weekly_result VALUES (?, ?)", (slot.isoformat(), "已登记，结果待确认"))
    return True


def deliver_weekly(
    database: Path, state: Path, slot: dt.datetime, now: dt.datetime,
    deliver: Callable[[list[str]], None],
) -> None:
    stage = "读取清单"
    try:
        pages = render_pages(*read_lists(database, now), now)
        stage = "发送"
        deliver(pages)
        detail = f"QQ 已受理全部 {len(pages)} 页"
        LOG.info("%s %s", slot.isoformat(), detail)
    except PageError as exc:
        detail = f"QQ 已受理 {exc.accepted}/{len(pages)} 页，其余未确认"
        LOG.warning("%s %s", slot.isoformat(), detail)
    except (RuntimeError, OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        detail = f"{stage}失败，请检查配置和日志"
        LOG.warning("%s %s %s", slot.isoformat(), detail, type(exc).__name__)
    # 换群后原结果已清除，旧请求不得覆盖新目标状态。
    with closing(sqlite3.connect(state)) as db, db:
        db.execute("UPDATE weekly_result SET detail = ? WHERE slot = ?", (detail, slot.isoformat()))


async def run_schedule(dispatch: Callable[[dt.datetime, dt.datetime], None]) -> None:
    slot = next_slot(dt.datetime.now(BEIJING))
    while True:
        LOG.info("下次计划 %s", slot.isoformat(timespec="minutes"))
        while (now := dt.datetime.now(BEIJING)) < slot:
            await asyncio.sleep(min(30, (slot - now).total_seconds()))
        if now < slot + dt.timedelta(minutes=1):
            try:
                await asyncio.to_thread(dispatch, slot, now)
            except (RuntimeError, OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
                LOG.error("本次推送失败：%s", type(exc).__name__)
        slot = next_slot(now)
