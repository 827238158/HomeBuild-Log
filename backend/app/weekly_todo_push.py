"""只读周待办清单，经 QQ 官方接口定时发送。"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo

from app.qq_bot_client import PageError, post, send_messages

BEIJING = ZoneInfo("Asia/Shanghai")
SEND_TIMES = (dt.time(9, 30), dt.time(19, 30))
MAX_BYTES = 1900
LOG = logging.getLogger("weekly-todo-push")


def next_slot(now: dt.datetime) -> dt.datetime:
    local = now.astimezone(BEIJING)
    for slot in SEND_TIMES:
        candidate = dt.datetime.combine(local.date(), slot, BEIJING)
        if candidate > local:
            return candidate
    return dt.datetime.combine(local.date() + dt.timedelta(days=1), SEND_TIMES[0], BEIJING)


def read_lists(database: Path, now: dt.datetime) -> tuple[list[str], list[str]]:
    today = now.astimezone(BEIJING).date()
    monday = today - dt.timedelta(days=today.weekday())
    start = dt.datetime.combine(monday, dt.time(), BEIJING).astimezone(dt.UTC)
    end = start + dt.timedelta(days=7)
    limits = tuple(
        value.astimezone(dt.UTC).replace(tzinfo=None).isoformat(sep=" ", timespec="microseconds")
        for value in (start, end, now)
    )
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        pending = db.execute(
            "SELECT date, text FROM weekly_todos WHERE done = 0 ORDER BY date, created_at, id"
        ).fetchall()
        completed = db.execute(
            "SELECT completed_at, text FROM weekly_todos "
            "WHERE done = 1 AND completed_at >= ? AND completed_at < ? AND completed_at <= ? "
            "ORDER BY completed_at DESC, id",
            limits,
        ).fetchall()
    open_lines = []
    for value, text in pending:
        planned = dt.date.fromisoformat(value)
        marker = "逾期 " if planned < today else "今天 " if planned == today else ""
        open_lines.append(f"• 【{marker}{planned:%m-%d}】{' '.join(text.split())}")
    done_lines = []
    for value, text in completed:
        finished = dt.datetime.fromisoformat(value).replace(tzinfo=dt.UTC).astimezone(BEIJING)
        done_lines.append(f"• ✓ {finished:%m-%d}　{' '.join(text.split())}")
    return open_lines, done_lines


def render_pages(pending: list[str], completed: list[str] | None, now: dt.datetime) -> list[str]:
    today = now.astimezone(BEIJING).date()
    monday = today - dt.timedelta(days=today.weekday())
    sunday = monday + dt.timedelta(days=6)
    header = f"装修周待办 · 本周 {monday:%m-%d} 至 {sunday:%m-%d}"
    if completed is None:
        header = "装修周待办 · 当前未完成"
    # 预留页码与章节标题，每条事项独占一行。
    page_budget = MAX_BYTES - len(header.encode()) - 40
    pages: list[str] = []
    current = ""
    sections = [("未解决待办", pending)]
    if completed is not None:
        sections.append(("本周已解决", completed))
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


def send(pages: list[str], config: dict) -> None:
    send_messages(
        pages, config["appId"], config["appSecret"], config.get("recipientKind", "private"),
        config["recipient"], request=post,
    )
    LOG.info("QQ 已受理周待办，共 %d 页", len(pages))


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


def claim_slot(state: Path, slot: dt.datetime) -> bool:
    with closing(sqlite3.connect(state)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS attempts (slot TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS weekly_result (slot TEXT PRIMARY KEY, detail TEXT)")
        return claim_attempt(db, slot)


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


def run(database: Path, config_path: Path, state: Path) -> None:
    counts = tuple(map(len, read_lists(database, dt.datetime.now(BEIJING))))
    LOG.info("周待办只读查询通过，未解决 %d 项、本周已解决 %d 项", *counts)

    def deliver(pages: list[str]) -> None:
        send(pages, json.loads(config_path.read_text(encoding="utf-8")))

    def dispatch(slot: dt.datetime, now: dt.datetime) -> None:
        if claim_slot(state, slot):
            deliver_weekly(database, state, slot, now, deliver)

    asyncio.run(run_schedule(dispatch))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("/data/homebuild-log.sqlite3"))
    parser.add_argument("--config", type=Path, default=Path("/run/homebuild-qq/credentials.json"))
    parser.add_argument("--state", type=Path, default=Path("/state/sends.sqlite3"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.check:
        now = dt.datetime.now(BEIJING)
        config = json.loads(args.config.read_text(encoding="utf-8"))
        keys = ("appId", "appSecret", "recipient")
        if not all(isinstance(config.get(key), str) and config[key] for key in keys):
            raise SystemExit("QQ 配置缺少必要字段")
        pending, completed = read_lists(args.db, now)
        pages = render_pages(pending, completed, now)
        print(f"数据与配置可读，未解决 {len(pending)}，本周已解决 {len(completed)}，"
              f"共 {len(pages)} 页，下次 {next_slot(now).isoformat(timespec='minutes')}")
        return
    run(args.db, args.config, args.state)


if __name__ == "__main__":
    main()
