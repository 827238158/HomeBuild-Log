"""只读周待办清单，经 QQ 官方接口定时发送。"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from zoneinfo import ZoneInfo

BEIJING = ZoneInfo("Asia/Shanghai")
SEND_TIMES = (dt.time(9, 30), dt.time(19, 30))
QQ_API = "https://api.bot.qq.com"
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


def render_pages(pending: list[str], completed: list[str], now: dt.datetime) -> list[str]:
    today = now.astimezone(BEIJING).date()
    monday = today - dt.timedelta(days=today.weekday())
    sunday = monday + dt.timedelta(days=6)
    header = f"装修周待办 · 本周 {monday:%m-%d} 至 {sunday:%m-%d}"
    # 预留页码与章节标题，每条事项独占一行。
    page_budget = MAX_BYTES - len(header.encode()) - 40
    pages: list[str] = []
    current = ""
    for label, lines in (("未解决待办", pending), ("本周已解决", completed)):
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


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post(path: str, payload: dict, stage: str, headers: dict | None = None) -> dict:
    request = Request(
        QQ_API + path,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=15) as response:
            result = json.load(response)
    except HTTPError as exc:
        try:
            code = json.load(exc).get("code")
        except (OSError, ValueError, AttributeError):
            code = None
        suffix = f" QQ {code}" if type(code) is int else ""
        raise RuntimeError(f"{stage} HTTP {exc.code}{suffix}") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError(f"{stage} 响应未确认") from None
    if not isinstance(result, dict):
        raise RuntimeError(f"{stage} 响应未确认")
    return result


def send(pages: list[str], config: dict) -> None:
    recipient_kind = config.get("recipientKind", "private")
    if recipient_kind not in {"private", "group"}:
        raise ValueError("无效的 QQ 收件类型")
    endpoint = "groups" if recipient_kind == "group" else "users"
    app_id = config["appId"]
    auth = post(
        "/app/getAppAccessToken", {"appId": app_id, "clientSecret": config["appSecret"]}, "QQ 鉴权"
    )
    token = auth.get("access_token")
    if not token or not isinstance(token, str):
        code = auth.get("code")
        suffix = f" QQ {code}" if type(code) is int else ""
        raise RuntimeError(f"QQ 鉴权未取得令牌{suffix}")
    target = quote(config["recipient"], safe="")
    headers = {"Authorization": f"QQBot {token}", "X-Union-Appid": app_id}
    for index, page in enumerate(pages, 1):
        # QQ 的主动私聊请求不携带入站消息标识。
        result = post(f"/v2/{endpoint}/{target}/messages", {"msg_type": 0, "content": page},
                      f"QQ 第 {index}/{len(pages)} 页", headers)
        if not result.get("id"):
            raise RuntimeError(f"QQ 第 {index}/{len(pages)} 页受理未确认")
        LOG.info("QQ 已受理第 %d/%d 页", index, len(pages))


def claim_slot(state: Path, slot: dt.datetime) -> bool:
    # 发送前登记，超时或重启时不重复提交结果未知的消息。
    with closing(sqlite3.connect(state)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS attempts (slot TEXT PRIMARY KEY)")
        cutoff = (slot - dt.timedelta(days=7)).isoformat()
        db.execute("DELETE FROM attempts WHERE slot < ?", (cutoff,))
        result = db.execute("INSERT OR IGNORE INTO attempts VALUES (?)", (slot.isoformat(),))
        return result.rowcount == 1


def run(database: Path, config_path: Path, state: Path) -> None:
    now = dt.datetime.now(BEIJING)
    counts = tuple(map(len, read_lists(database, now)))
    LOG.info("周待办只读查询通过，未解决 %d 项、本周已解决 %d 项", *counts)
    slot = next_slot(now)
    while True:
        LOG.info("下次计划 %s", slot.isoformat(timespec="minutes"))
        while (now := dt.datetime.now(BEIJING)) < slot:
            time.sleep(min(30.0, (slot - now).total_seconds()))
        # 熄机或时钟跃进时跳过过期档次。
        if now < slot + dt.timedelta(minutes=1):
            try:
                if claim_slot(state, slot):
                    config = json.loads(config_path.read_text(encoding="utf-8"))
                    send(render_pages(*read_lists(database, now), now), config)
            except RuntimeError as exc:
                LOG.error("本次推送失败：%s", exc)
            except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
                LOG.error("本次推送失败：%s", type(exc).__name__)
        slot = next_slot(max(now, slot))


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
