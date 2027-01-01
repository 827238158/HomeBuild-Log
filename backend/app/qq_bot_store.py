from __future__ import annotations

import datetime as dt
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass, field, replace
from pathlib import Path

from app.weekly_todo_push import claim_attempt

STATE_FILENAME = "qq-bot.sqlite3"


@dataclass(frozen=True)
class BotConfig:
    app_id: str
    app_secret: str = field(repr=False)
    recipient_kind: str | None = None
    recipient: str | None = None
    enabled: bool = False
    commands_enabled: bool = False
    natural_queries_enabled: bool = False


def valid_app_id(value: str) -> bool:
    return value.isascii() and value.isdecimal() and len(value) <= 32


class BotStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def initialize(self) -> None:
        # 在连接 SQLite 前创建文件，避免在支持 POSIX 权限的主机上公开密钥。
        with suppress(FileExistsError):
            os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with self._transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS bot ("
                "id INTEGER PRIMARY KEY CHECK (id = 1), app_id TEXT NOT NULL, "
                "app_secret TEXT NOT NULL, recipient_kind TEXT, recipient TEXT, "
                "enabled INTEGER NOT NULL DEFAULT 0)"
            )
            # 原地升级旧版配置，新功能由用户单独开启。
            columns = {row[1] for row in db.execute("PRAGMA table_info(bot)")}
            if "commands_enabled" not in columns:
                db.execute("ALTER TABLE bot ADD COLUMN commands_enabled INTEGER NOT NULL DEFAULT 0")
            if "natural_queries_enabled" not in columns:
                db.execute(
                    "ALTER TABLE bot ADD COLUMN natural_queries_enabled INTEGER NOT NULL DEFAULT 0"
                )
            db.execute("CREATE TABLE IF NOT EXISTS attempts (slot TEXT PRIMARY KEY)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS weekly_result (slot TEXT PRIMARY KEY, detail TEXT)"
            )

    @contextmanager
    def _transaction(self, *, write: bool = True) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as db, db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _read(db: sqlite3.Connection) -> BotConfig | None:
        row = db.execute(
            "SELECT app_id, app_secret, recipient_kind, recipient, "
            "enabled, commands_enabled, natural_queries_enabled "
            "FROM bot WHERE id = 1"
        ).fetchone()
        return BotConfig(*row[:4], bool(row[4]), bool(row[5]), bool(row[6])) if row else None

    def read(self) -> BotConfig | None:
        with self._transaction(write=False) as db:
            return self._read(db)

    def save_credentials(self, app_id: str, app_secret: str | None) -> BotConfig:
        with self._transaction() as db:
            current = self._read(db)
            same_bot = current is not None and current.app_id == app_id
            if not app_secret:
                if same_bot and current is not None:
                    return current
                raise ValueError("请填写这个 Bot 的密钥。")
            if current is not None and same_bot:
                db.execute("UPDATE bot SET app_secret = ? WHERE id = 1", (app_secret,))
                return replace(current, app_secret=app_secret)
            db.execute("DELETE FROM weekly_result")
            db.execute(
                "INSERT OR REPLACE INTO bot (id, app_id, app_secret) VALUES (1, ?, ?)",
                (app_id, app_secret),
            )
            return BotConfig(app_id, app_secret)

    def set_recipient(self, config: BotConfig, kind: str, recipient: str) -> None:
        with self._transaction() as db:
            current = self._read(db)
            if not current or (current.app_id, current.app_secret) != (
                config.app_id, config.app_secret
            ):
                raise ValueError("Bot 凭据已更换，请重新绑定。")
            if (current.recipient_kind, current.recipient) == (kind, recipient):
                return
            db.execute(
                "UPDATE bot SET recipient_kind = ?, recipient = ?, "
                "enabled = 0, commands_enabled = 0, natural_queries_enabled = 0 WHERE id = 1",
                (kind, recipient),
            )
            db.execute("DELETE FROM weekly_result")

    def last_push(self) -> dict | None:
        with self._transaction(write=False) as db:
            row = db.execute("SELECT slot, detail FROM weekly_result").fetchone()
            return {"slot": row[0], "detail": row[1]} if row else None

    def set_enabled(self, enabled: bool, *, commands: bool = False) -> None:
        with self._transaction() as db:
            current = self._read(db)
            if enabled and (current is None or not current.recipient):
                raise ValueError("请先绑定 QQ 接收目标。")
            column = "commands_enabled" if commands else "enabled"
            db.execute(f"UPDATE bot SET {column} = ? WHERE id = 1", (enabled,))

    def set_natural_queries_enabled(self, enabled: bool) -> None:
        with self._transaction() as db:
            current = self._read(db)
            if enabled:
                if current is None or not current.recipient:
                    raise ValueError("请先绑定 QQ 接收目标。")
                if not current.commands_enabled:
                    raise ValueError("请先开启 QQ 指令。")
            db.execute("UPDATE bot SET natural_queries_enabled = ? WHERE id = 1", (enabled,))

    def claim_weekly(self, slot: dt.datetime) -> BotConfig | None:
        with self._transaction() as db:
            config = self._read(db)
            if config is None or not config.enabled or not config.recipient:
                return None
            return config if claim_attempt(db, slot) else None
