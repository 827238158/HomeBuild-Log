"""已绑定会话的只读 QQ 指令。"""

import asyncio
import datetime as dt
import logging
import sqlite3
from collections import deque
from collections.abc import Callable
from pathlib import Path

from app.qq_bot_client import PageError, send_reply
from app.qq_bot_gateway import listen_commands
from app.qq_bot_store import BotConfig, BotStore
from app.weekly_todo_push import BEIJING, read_lists, render_pages

LOG = logging.getLogger("uvicorn.error.qq_bot_commands")


def pending_todos(database: Path, now: dt.datetime) -> list[str]:
    return render_pages(*read_lists(database, now, pending_only=True), now)


COMMANDS: dict[str, Callable[[Path, dt.datetime], list[str]]] = {
    "/待办": pending_todos,
}


class CommandListener:
    def __init__(
        self, store: BotStore, database: Path, *, ledger_reply: Callable[[str], str] | None = None,
    ):
        self.store = store
        self.database = database
        self.ledger_reply = ledger_reply
        self.task: asyncio.Task | None = None
        self.recent: deque[tuple[str, str]] = deque(maxlen=512)

    def stop(self):
        if self.task:
            self.task.cancel()

    def refresh(self):
        self.stop()
        config = self.store.read()
        if config and config.commands_enabled and config.recipient and config.recipient_kind:
            self.task = asyncio.create_task(self.run(config))

    async def run(self, config: BotConfig):
        def accepts_command(text: str) -> bool:
            return text in COMMANDS or (
                self.ledger_reply is not None and text.split(maxsplit=1)[:1] == ["/查账"]
            )

        async def handle(text: str, msg_id: str):
            text = text.strip()
            args = text.split(maxsplit=1)
            handler = COMMANDS.get(text)
            ledger = self.ledger_reply if args[:1] == ["/查账"] else None
            key = (config.app_id, msg_id)
            if not (handler or ledger) or not msg_id or key in self.recent:
                return
            self.recent.append(key)
            try:
                if handler:
                    pages = await asyncio.to_thread(
                        handler, self.database, dt.datetime.now(BEIJING),
                    )
                else:
                    assert ledger is not None
                    question = args[1] if len(args) == 2 else ""
                    pages = [await asyncio.to_thread(ledger, question)]
                # 查询期间可能已关闭指令或切换目标。
                current = self.store.read()
                if not current or not current.commands_enabled or (
                    current.app_id, current.recipient_kind, current.recipient
                ) != (config.app_id, config.recipient_kind, config.recipient):
                    return
                limit = 4 if config.recipient_kind == "private" else 5
                if len(pages) > limit:
                    pages = pages[:limit - 1] + ["内容较多，请打开 HomeBuild Log 查看完整清单。"]
                await asyncio.to_thread(
                    send_reply, pages, config.app_id, config.app_secret,
                    config.recipient_kind, config.recipient, msg_id,
                )
                LOG.info("QQ 指令回复已受理，指令 %s，会话类型 %s", args[0], config.recipient_kind)
            except PageError as exc:
                LOG.warning("QQ 指令回复失败：%s", exc)
            except (RuntimeError, ValueError, OSError, sqlite3.Error) as exc:
                LOG.warning("QQ 指令处理失败：%s", type(exc).__name__)

        delay = 2
        while True:
            started = asyncio.get_running_loop().time()
            try:
                await listen_commands(
                    config.app_id, config.app_secret, config.recipient_kind,
                    config.recipient, handle, accepts_command=accepts_command,
                )
            except (RuntimeError, OSError, ValueError) as exc:
                LOG.warning("QQ 指令连接中断：%s", type(exc).__name__)
            if asyncio.get_running_loop().time() - started > 60:
                delay = 2
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
