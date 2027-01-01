from __future__ import annotations

import asyncio
import datetime as dt
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field

from app.qq_bot_client import send_messages
from app.qq_bot_commands import CommandListener, LedgerReply, RouteQuestion, TodoReply
from app.qq_bot_gateway import receive_target
from app.qq_bot_store import BotConfig, BotStore, valid_app_id
from app.weekly_todo_push import BEIJING, deliver_weekly, next_slot, run_schedule

BIND_SECONDS = 180
TargetKind = Literal["group", "private"]


class BotRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            try:
                return await handler(request)
            except RequestValidationError:
                # 默认校验响应会回显原始输入，此处请求可能包含 Bot 密钥。
                raise HTTPException(422, "QQ Bot 配置格式不正确，请检查后重试。") from None

        return handle


router = APIRouter(prefix="/qq-bot", route_class=BotRoute)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(max_length=64)
    app_secret: str | None = Field(default=None, min_length=1, max_length=512, repr=False)


class Target(BaseModel):
    kind: TargetKind


class FeatureSwitch(BaseModel):
    enabled: bool = Field(strict=True)


def recipient_hint(recipient: str | None) -> str | None:
    if recipient is None:
        return None
    return "••••" + recipient[-6:] if len(recipient) > 6 else "••••"


@dataclass
class Binding:
    id: str
    code: str
    kind: TargetKind
    expires_at: dt.datetime
    config: BotConfig = field(repr=False)
    status: str = "connecting"
    recipient: str | None = field(default=None, repr=False)
    detail: str | None = None

    def view(self) -> dict:
        active = self.status in {"connecting", "waiting", "found"}
        if active and dt.datetime.now(dt.UTC) >= self.expires_at:
            self.status = "expired"
            self.recipient = None
        return {
            "id": self.id, "code": self.code, "kind": self.kind, "status": self.status,
            "expires_at": self.expires_at.isoformat(),
            "recipient_hint": recipient_hint(self.recipient), "detail": self.detail,
        }


class BotService:
    def __init__(
        self, store: BotStore, database: Path, *, ledger_reply: LedgerReply | None = None,
        todo_reply: TodoReply | None = None, route_question: RouteQuestion | None = None,
    ) -> None:
        self.store = store
        self.database = database
        self.commands = CommandListener(
            store, database, ledger_reply=ledger_reply, todo_reply=todo_reply,
            route_question=route_question,
        )
        self.binding: Binding | None = None
        self.task: asyncio.Task | None = None

    def status(self) -> dict:
        config = self.store.read()
        enabled = bool(config and config.enabled)
        return {
            "app_id": config.app_id if config else None,
            "has_secret": bool(config),
            "recipient_kind": config.recipient_kind if config else None,
            "recipient_hint": recipient_hint(config.recipient) if config else None,
            "weekly_todo_enabled": enabled,
            "commands_enabled": bool(config and config.commands_enabled),
            "natural_queries_enabled": bool(config and config.natural_queries_enabled),
            "last_push": self.store.last_push(),
            "next_push_at": next_slot(dt.datetime.now(BEIJING)).isoformat() if enabled else None,
        }

    def cancel_binding(self) -> None:
        self.binding = None
        if self.task:
            self.task.cancel()

    def start_binding(self, kind: TargetKind) -> Binding:
        config = self.store.read()
        if config is None:
            raise HTTPException(409, "请先保存 Bot 凭据。")
        self.cancel_binding()
        self.commands.stop()
        alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
        binding = Binding(
            secrets.token_urlsafe(16), "".join(secrets.choice(alphabet) for _ in range(8)), kind,
            dt.datetime.now(dt.UTC) + dt.timedelta(seconds=BIND_SECONDS), config,
        )
        self.binding = binding
        self.task = asyncio.create_task(self.listen(binding))
        return binding

    async def listen(self, binding: Binding) -> None:
        def connected() -> None:
            if binding.status == "connecting":
                binding.status = "waiting"

        try:
            target = await receive_target(
                binding.config.app_id, binding.config.app_secret, binding.kind, binding.code,
                BIND_SECONDS, on_ready=connected,
            )
        except RuntimeError as exc:
            binding.status, binding.detail = "failed", str(exc)
            return
        finally:
            # 绑定临时占用网关，退出时恢复原目标的指令监听。
            if self.binding is binding:
                self.commands.refresh()
        if target is None or dt.datetime.now(dt.UTC) >= binding.expires_at:
            binding.status = "expired"
        else:
            binding.status, binding.recipient = "found", target

    def get_binding(self, binding_id: str) -> Binding:
        if self.binding is None or self.binding.id != binding_id:
            raise HTTPException(404, "这次绑定已结束，请重新开始。")
        return self.binding

    @staticmethod
    def send(config: BotConfig, pages: list[str]) -> None:
        if not config.recipient or not config.recipient_kind:
            raise ValueError("请先绑定 QQ 接收目标。")
        send_messages(
            pages, config.app_id, config.app_secret, config.recipient_kind, config.recipient,
        )

    def send_weekly(self, slot: dt.datetime, now: dt.datetime) -> None:
        config = self.store.claim_weekly(slot)
        if config is not None:
            deliver_weekly(
                self.database, self.store.path, slot, now, lambda pages: self.send(config, pages)
            )

    async def run_schedule(self) -> None:
        await run_schedule(self.send_weekly)


def _service(request: Request) -> BotService:
    return request.app.state.qq_bot


@router.get("")
async def settings(request: Request):
    return _service(request).status()


@router.put("/credentials")
async def save_credentials(request: Request, body: Credentials):
    service = _service(request)
    app_id = body.app_id.strip()
    secret = body.app_secret.strip() if body.app_secret else None
    if not valid_app_id(app_id):
        raise HTTPException(422, "请填写 QQ 开放平台的数字 App ID。")
    if body.app_secret is not None and not secret:
        raise HTTPException(422, "Bot 密钥不能为空。")
    previous = service.store.read()
    try:
        updated = service.store.save_credentials(app_id, secret)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if updated != previous:
        service.cancel_binding()
        service.commands.refresh()
    return service.status()


@router.put("/weekly-todo")
async def update_weekly_todo(request: Request, body: FeatureSwitch):
    service = _service(request)
    try:
        service.store.set_enabled(body.enabled)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    return service.status()


@router.put("/commands")
async def update_commands(request: Request, body: FeatureSwitch):
    service = _service(request)
    try:
        service.store.set_enabled(body.enabled, commands=True)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    if not service.task or service.task.done():
        service.commands.refresh()
    return service.status()


@router.put("/natural-queries")
async def update_natural_queries(request: Request, body: FeatureSwitch):
    service = _service(request)
    try:
        service.store.set_natural_queries_enabled(body.enabled)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    if not service.task or service.task.done():
        service.commands.refresh()
    return service.status()


@router.post("/binding")
async def start_binding(request: Request, body: Target):
    return _service(request).start_binding(body.kind).view()


@router.get("/binding/{binding_id}")
async def read_binding(request: Request, binding_id: str):
    return _service(request).get_binding(binding_id).view()


@router.post("/binding/{binding_id}/confirm")
async def confirm_binding(request: Request, binding_id: str):
    service = _service(request)
    binding = service.get_binding(binding_id)
    if binding.view()["status"] != "found" or not binding.recipient:
        raise HTTPException(409, "还没有可确认的目标，或绑定码已过期。")
    try:
        service.store.set_recipient(binding.config, binding.kind, binding.recipient)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    service.cancel_binding()
    service.commands.refresh()
    return service.status()


@router.delete("/binding/{binding_id}", status_code=204)
async def cancel_binding(request: Request, binding_id: str):
    service = _service(request)
    service.get_binding(binding_id)
    service.cancel_binding()
    service.commands.refresh()
    return Response(status_code=204)


@router.post("/test-message")
async def test_message(request: Request):
    service = _service(request)
    config = service.store.read()
    if config is None or not config.recipient:
        raise HTTPException(409, "请先绑定 QQ 接收目标。")
    try:
        await asyncio.to_thread(service.send, config, ["HomeBuild Log · QQ Bot 测试消息"])
    except RuntimeError as exc:
        raise HTTPException(502, f"{exc}。请核对 Bot 凭据和目标的主动发言权限。") from None
    return {"message": "QQ 已受理测试消息，请在目标会话确认实收。"}
