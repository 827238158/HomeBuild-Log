"""已绑定会话的只读 QQ 指令。"""

import asyncio
import datetime as dt
import logging
import sqlite3
from collections import deque
from collections.abc import Callable
from pathlib import Path

from app.qq_bot_client import send_reply
from app.qq_bot_gateway import listen_commands
from app.qq_bot_store import BotConfig, BotStore
from app.weekly_todo_push import BEIJING, read_lists, render_pages

LOG = logging.getLogger(__name__)


def pending_todos(database: Path, now: dt.datetime) -> list[str]:
    pending, _ = read_lists(database, now)
    return render_pages(pending, None, now)


COMMANDS: dict[str, Callable[[Path, dt.datetime], list[str]]] = {
    "/待办": pending_todos,
}


class CommandListener:
    def __init__(self, store: BotStore, database: Path):
        self.store = store
        self.database = database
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
        async def handle(text: str, msg_id: str):
            handler = COMMANDS.get(text.strip())
            key = (config.app_id, msg_id)
            if not handler or not msg_id or key in self.recent:
                return
            self.recent.append(key)
            try:
                pages = await asyncio.to_thread(handler, self.database, dt.datetime.now(BEIJING))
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
            except (RuntimeError, ValueError, OSError, sqlite3.Error) as exc:
                LOG.warning("QQ 指令处理失败：%s", type(exc).__name__)

        delay = 2
        while True:
            started = asyncio.get_running_loop().time()
            try:
                await listen_commands(
                    config.app_id, config.app_secret, config.recipient_kind,
                    config.recipient, handle,
                )
            except (RuntimeError, OSError, ValueError) as exc:
                LOG.warning("QQ 指令连接中断：%s", type(exc).__name__)
            if asyncio.get_running_loop().time() - started > 60:
                delay = 2
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
