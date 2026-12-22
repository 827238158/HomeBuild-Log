"""在停用旧推送后导入凭据、接收目标和已登记的发送档次。"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from app.core.paths import get_storage_paths
from app.qq_bot_store import STATE_FILENAME, BotConfig, BotStore, valid_app_id
from app.weekly_todo_push import BEIJING, SEND_TIMES


def legacy_configuration(path: Path) -> tuple[str, str, str, str]:
    content = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(content, dict):
        raise ValueError("旧 QQ 凭据文件格式无效。")
    app_id, secret, kind, target = (
        content.get("appId"), content.get("appSecret"), content.get("recipientKind", "private"),
        content.get("recipient"),
    )
    if (
        not isinstance(app_id, str) or not valid_app_id(app_id)
        or not isinstance(secret, str) or not secret.strip() or len(secret) > 512
        or kind not in ("private", "group")
        or not isinstance(target, str) or not target.strip() or len(target) > 256
    ):
        raise ValueError("旧 QQ 凭据文件缺少有效的 Bot 凭据或接收目标。")
    return app_id, secret, kind, target


def scheduled_attempts(path: Path) -> list[str]:
    # 旧进程在首次计划发送时才创建去重文件，空卷也是合法初始状态。
    if path.name == "sends.sqlite3" and path.parent.is_dir() and not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT slot FROM attempts").fetchall()
    slots = []
    for (raw,) in rows:
        slot = dt.datetime.fromisoformat(raw)
        if slot.utcoffset() is None or slot.astimezone(BEIJING).time() not in SEND_TIMES:
            raise ValueError("旧去重记录包含无法识别的发送档次。")
        slots.append(slot.astimezone(BEIJING).isoformat())
    return slots


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument(
        "--destination", type=Path, default=get_storage_paths().config / STATE_FILENAME,
    )
    parser.add_argument("--check", action="store_true", help="仅验证并报告，不写入配置。")
    args = parser.parse_args()
    try:
        if args.destination.resolve() in (args.state.resolve(), args.credentials.resolve()):
            raise ValueError("新配置与旧文件必须位于不同路径。")
        app_id, secret, kind, target = legacy_configuration(args.credentials)
        slots = scheduled_attempts(args.state)
        store = BotStore(args.destination)
        if args.check:
            store.check_import(BotConfig(app_id, secret, kind, target))
        else:
            store.initialize()
            store.import_legacy(app_id, secret, kind, target, slots)
    except (OSError, ValueError, TypeError, sqlite3.Error):
        # 解析异常、文件名或数据行可能包含密钥，不直接输出异常正文。
        raise SystemExit(
            "迁移未完成。请核对旧配置与去重文件，以及新 Bot 配置是否一致且推送和指令都已关闭。"
        ) from None
    if args.check:
        print(f"新旧配置预检通过，包含 {len(slots)} 个发送档次。")
    else:
        print(f"导入完成，共检查 {len(slots)} 个发送档次。确认旧服务已停后，在软件内开启推送。")


if __name__ == "__main__":
    main()
