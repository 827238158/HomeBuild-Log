"""已绑定会话的 QQ 指令。"""

import asyncio
import datetime as dt
import logging
import sqlite3
from collections import deque
from collections.abc import Callable
from pathlib import Path
from threading import Event

from fastapi import HTTPException

from app.qq_bot_client import PageError, send_reply
from app.qq_bot_gateway import listen_commands
from app.qq_bot_store import BotConfig, BotStore
from app.qq_conversation import MANUAL_LEDGER, MANUAL_TODO, History, QuestionRoute
from app.qq_todos import TodoChangePlan, TodoClarification
from app.weekly_todo_push import BEIJING, read_lists, render_pages

LOG = logging.getLogger("uvicorn.error.qq_bot_commands")
TodoReply = Callable[
    [str, str, Callable[[], bool], History, TodoChangePlan | None, bool],
    list[str] | TodoClarification,
]
LedgerReply = Callable[[str, History], str]
RouteQuestion = Callable[[str, History], QuestionRoute]
_TODO_COMMANDS = {"/待办", "/代办"}
_NATURAL_LOOKUPS = {"todo": ("/待办",), "ledger": ("/查账",), "both": ("/待办", "/查账")}
_MANUAL_REPLIES = {"manual_todo": MANUAL_TODO, "manual_ledger": MANUAL_LEDGER}
_HISTORY_IDLE_SECONDS = 15 * 60
_HISTORY_LIMIT = 8


def pending_todos(database: Path, now: dt.datetime) -> list[str]:
    return render_pages(*read_lists(database, now, pending_only=True), now)


COMMANDS: dict[str, Callable[[Path, dt.datetime], list[str]]] = {
    command: pending_todos for command in _TODO_COMMANDS
}


class CommandListener:
    def __init__(
        self, store: BotStore, database: Path, *, ledger_reply: LedgerReply | None = None,
        todo_reply: TodoReply | None = None, route_question: RouteQuestion | None = None,
    ):
        self.store = store
        self.database = database
        self.ledger_reply = ledger_reply
        self.todo_reply = todo_reply
        self.route_question = route_question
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
        loop = asyncio.get_running_loop()
        turns: deque[tuple[str, str]] = deque(maxlen=_HISTORY_LIMIT)
        expiry: asyncio.TimerHandle | None = None
        pending: TodoChangePlan | None = None
        route_question = self.route_question if config.natural_queries_enabled else None

        def clear_history():
            nonlocal pending
            turns.clear()
            pending = None

        def refresh_history_timeout():
            nonlocal expiry
            if expiry is not None:
                expiry.cancel()
            expiry = loop.call_later(_HISTORY_IDLE_SECONDS, clear_history)

        def accepts_command(text: str) -> bool:
            parts = text.split(maxsplit=1)
            ongoing = (pending or turns) and expiry and loop.time() < expiry.when()
            return (
                text in COMMANDS
                or (parts[:1] == ["/查账"] and self.ledger_reply is not None)
                or (len(parts) == 2 and parts[0] in _TODO_COMMANDS and self.todo_reply is not None)
                or bool(parts and not text.startswith("/") and (route_question or ongoing))
            )

        def active() -> bool:
            if stopped.is_set():
                return False
            current = self.store.read()
            return bool(current and current.commands_enabled and (
                current.app_id, current.app_secret, current.recipient_kind, current.recipient,
                current.natural_queries_enabled,
            ) == (
                config.app_id, config.app_secret, config.recipient_kind, config.recipient,
                config.natural_queries_enabled,
            ))

        async def handle(text: str, msg_id: str):
            nonlocal pending
            text = text.strip()
            if not msg_id or not accepts_command(text):
                return
            args = text.split(maxsplit=1)
            handler = COMMANDS.get(text)
            followup = not text.startswith("/")
            question = text if followup else (args[1] if len(args) == 2 else "")
            key = (config.app_id, msg_id)
            if key in self.recent:
                return
            self.recent.append(key)
            try:
                if expiry is not None and loop.time() >= expiry.when():
                    clear_history()
                history = tuple(turns)
                if history:
                    refresh_history_timeout()
                pages: list[str] = []
                commands: tuple[str, ...] = ()
                lookup_only = followup and route_question is not None
                if followup and route_question is not None:
                    try:
                        route = await asyncio.to_thread(route_question, question, history)
                    except HTTPException as exc:
                        pages = [str(exc.detail)]
                    else:
                        commands = _NATURAL_LOOKUPS.get(route.action, ())
                        if route.action == "continue_todo" and pending is not None:
                            commands = ("/待办",)
                            lookup_only = False
                        elif not commands:
                            reply = (
                                route.question if route.action == "clarify"
                                else _MANUAL_REPLIES.get(route.action)
                            )
                            pages = [reply or "你想查哪一项待办，或哪一笔装修账目？"]
                elif followup:
                    previous = history[-1][0].split(maxsplit=1)[0] if history else "/待办"
                    commands = ("/待办" if pending or previous in _TODO_COMMANDS else previous,)
                else:
                    commands = ("/待办" if args[0] in _TODO_COMMANDS else args[0],)
                if handler:
                    pages = await asyncio.to_thread(
                        handler, self.database, dt.datetime.now(BEIJING),
                    )
                for command in commands if not handler else ():
                    if command == "/待办" and self.todo_reply is not None:
                        result = await asyncio.to_thread(
                            self.todo_reply, question, f"{config.app_id}:{msg_id}", active, history,
                            None if lookup_only else pending, followup,
                        )
                        if isinstance(result, TodoClarification):
                            pending = result.plan
                            pages.extend(result.pages)
                        else:
                            if not lookup_only:
                                pending = None
                            pages.extend(result)
                    elif command == "/查账" and self.ledger_reply is not None:
                        pages.append(await asyncio.to_thread(self.ledger_reply, question, history))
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
                # 同一绑定会话共用最近的问答，收到有效指令或发送回复后重新计时。
                history_text = f"{commands[0]} {text}" if followup and len(commands) == 1 else text
                answer = pages[0]
                if len(commands) == 2:
                    answer = "\n".join(page[:324] for page in pages[:2])
                turns.append((history_text[:650], answer[:650]))
                refresh_history_timeout()
                LOG.info("QQ 指令回复已受理，指令 %s，会话类型 %s",
                         "+".join(commands) or "自然查询", config.recipient_kind)
            except PageError as exc:
                LOG.warning("QQ 指令回复失败：%s", exc)
            except (RuntimeError, ValueError, OSError, sqlite3.Error) as exc:
                LOG.warning("QQ 指令处理失败：%s", type(exc).__name__)

        delay = 2
        try:
            while True:
                started = loop.time()
                try:
                    await listen_commands(
                        config.app_id, config.app_secret, config.recipient_kind,
                        config.recipient, handle, accepts_command=accepts_command,
                    )
                except (RuntimeError, OSError, ValueError) as exc:
                    LOG.warning("QQ 指令连接中断：%s", type(exc).__name__)
                if loop.time() - started > 60:
                    delay = 2
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
        finally:
            if expiry is not None:
                expiry.cancel()
