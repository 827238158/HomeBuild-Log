"""已绑定会话的 QQ 指令。"""

import asyncio
import datetime as dt
import logging
import sqlite3
from collections import deque
from collections.abc import Callable
from pathlib import Path
from threading import Event

from app.qq_bot_client import PageError, send_reply
from app.qq_bot_gateway import listen_commands
from app.qq_bot_store import BotConfig, BotStore
from app.weekly_todo_push import BEIJING, read_lists, render_pages

LOG = logging.getLogger("uvicorn.error.qq_bot_commands")
TodoReply = Callable[[str, str, Callable[[], bool]], list[str]]


def pending_todos(database: Path, now: dt.datetime) -> list[str]:
    return render_pages(*read_lists(database, now, pending_only=True), now)


COMMANDS: dict[str, Callable[[Path, dt.datetime], list[str]]] = {
    "/待办": pending_todos,
}


class CommandListener:
    def __init__(
        self, store: BotStore, database: Path, *, ledger_reply: Callable[[str], str] | None = None,
        todo_reply: TodoReply | None = None,
    ):
        self.store = store
        self.database = database
        self.ledger_reply = ledger_reply
        self.todo_reply = todo_reply
        self.task: asyncio.Task | None = None
        self.stopped = Event()
        self.recent: deque[tuple[str, str]] = deque(maxlen=512)

    def stop(self):
        self.stopped.set()
        if self.task:
            self.task.cancel()

    def refresh(self):
        self.stop()
        config = self.store.read()
        if config and config.commands_enabled and config.recipient and config.recipient_kind:
            self.stopped = Event()
            self.task = asyncio.create_task(self.run(config, self.stopped))

    async def run(self, config: BotConfig, stopped: Event):
        def accepts_command(text: str) -> bool:
            parts = text.split(maxsplit=1)
            return (
                text in COMMANDS
                or (parts[:1] == ["/查账"] and self.ledger_reply is not None)
                or (len(parts) == 2 and parts[0] == "/待办" and self.todo_reply is not None)
            )

        def active() -> bool:
            if stopped.is_set():
                return False
            current = self.store.read()
            return bool(current and current.commands_enabled and (
                current.app_id, current.app_secret, current.recipient_kind, current.recipient
            ) == (config.app_id, config.app_secret, config.recipient_kind, config.recipient))

        async def handle(text: str, msg_id: str):
            text = text.strip()
            if not msg_id or not accepts_command(text):
                return
            args = text.split(maxsplit=1)
            handler = COMMANDS.get(text)
            key = (config.app_id, msg_id)
            if key in self.recent:
                return
            self.recent.append(key)
            try:
                if handler:
                    pages = await asyncio.to_thread(
                        handler, self.database, dt.datetime.now(BEIJING),
                    )
                elif args[0] == "/待办" and self.todo_reply is not None:
                    pages = await asyncio.to_thread(
                        self.todo_reply, args[1], f"{config.app_id}:{msg_id}", active,
                    )
                elif self.ledger_reply is not None:
                    question = args[1] if len(args) == 2 else ""
                    pages = [await asyncio.to_thread(self.ledger_reply, question)]
                else:
                    return
                # 处理期间可能已关闭指令或切换目标。
                if not pages or not active():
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
