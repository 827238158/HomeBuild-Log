from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from app.qq_bot_client import QQ_API, access_headers

GROUP_AND_C2C = 1 << 25
GATEWAY_HOSTS = {"api.bot.qq.com", "api.sgroup.qq.com", "sandbox.api.sgroup.qq.com"}
LOG = logging.getLogger("uvicorn.error.qq_bot_gateway")
# 一次匹配吃掉 @ 前缀及其两侧空白，避免先 lstrip 再 sub 产生多份中间字符串。
GROUP_MENTION_PREFIX = re.compile(r"^\s*<@!?[^<>\s]+>\s*")


class QQConnect(connect):
    def process_redirect(self, exc: Exception) -> Exception:
        # 官方网关地址经过校验，重定向不能改变信任范围。
        return exc


def _message(packet: dict, kind: str) -> tuple[str, str] | None:
    """按会话类型筛选消息；全量群消息必须先确认真实 @ 了本机器人。"""
    event_type = packet.get("t")
    if kind == "group":
        if event_type == "GROUP_MESSAGE_CREATE":
            data = packet.get("d")
            if packet.get("op") != 0 or not isinstance(data, dict):
                return None
            # 全量模式会推送群里每一条消息，非 @ 消息先在这里直接丢弃。
            mentions = data.get("mentions")
            if not mentions or not isinstance(mentions, list):
                return None
            for mention in mentions:
                if isinstance(mention, dict) and mention.get("is_you") is True:
                    break
            else:
                return None
            author = data.get("author")
            if isinstance(author, dict) and author.get("bot") is True:
                return None
            content = data.get("content")
            if not isinstance(content, str):
                return None
            matched = GROUP_MENTION_PREFIX.match(content)
            # 一次去掉首尾空白和开头的一个 @ 标记，避免多次生成中间字符串。
            content = content[matched.end():].rstrip() if matched else content.strip()
            recipient = data.get("group_openid")
            if (
                isinstance(recipient, str)
                and 0 < len(recipient) <= 256
                and recipient.strip() == recipient
            ):
                return recipient, content
            return None
        if event_type != "GROUP_AT_MESSAGE_CREATE":
            return None
        data = packet.get("d")
        if packet.get("op") != 0 or not isinstance(data, dict):
            return None
        content = data.get("content")
        if not isinstance(content, str):
            return None
        recipient = data.get("group_openid")
        if (
            isinstance(recipient, str)
            and 0 < len(recipient) <= 256
            and recipient.strip() == recipient
        ):
            return recipient, content.strip()
        return None
    if kind == "private":
        if event_type != "C2C_MESSAGE_CREATE":
            return None
        data = packet.get("d")
        if packet.get("op") != 0 or not isinstance(data, dict):
            return None
        content = data.get("content")
        if not isinstance(content, str):
            return None
        author = data.get("author")
        if not isinstance(author, dict):
            return None
        recipient = author.get("user_openid")
        if (
            isinstance(recipient, str)
            and 0 < len(recipient) <= 256
            and recipient.strip() == recipient
        ):
            return recipient, content.strip()
        return None
    return None


def target_from_event(packet: dict, kind: str, code: str) -> str | None:
    message = _message(packet, kind)
    if message and message[1].upper() == code:
        return message[0]
    return None


async def _gateway(headers: dict[str, str]) -> str:
    async with httpx.AsyncClient(trust_env=False, timeout=12) as client:
        response = await client.get(f"{QQ_API}/gateway", headers=headers)
        response.raise_for_status()
        data = response.json()
    address = data.get("url") if isinstance(data, dict) else None
    if not isinstance(address, str):
        raise RuntimeError("QQ 未返回事件网关地址，请检查 Bot 的事件权限。")
    url = urlsplit(address)
    if (
        url.scheme != "wss" or url.hostname not in GATEWAY_HOSTS or url.port not in (None, 443)
        or url.username is not None or url.password is not None or url.fragment
    ):
        raise RuntimeError("QQ 返回了无法使用的事件网关地址。")
    return address


def _packet(message: str | bytes) -> dict:
    value = json.loads(message)
    if not isinstance(value, dict):
        raise ValueError("QQ packet must be an object")
    return value


async def receive_target(
    app_id: str, app_secret: str, kind: str, code: str, timeout: float,
    *, on_ready: Callable[[], None],
) -> str | None:
    async def match(event: dict) -> str | None:
        return target_from_event(event, kind, code)

    return await _listen(app_id, app_secret, match, timeout, on_ready)


async def listen_commands(
    app_id: str, app_secret: str, kind: str, recipient: str,
    on_message: Callable[[str, str], Awaitable[None]],
    *, accepts_command: Callable[[str], bool],
) -> None:
    # 回复可能涉及多次网络请求，让网关继续处理心跳，限制积压的指令数。
    messages: asyncio.Queue[tuple[str, str]] = asyncio.Queue(maxsize=32)

    async def dispatch(event: dict) -> None:
        message = _message(event, kind)
        if message is None or message[0] != recipient:
            return
        msg_id = event["d"].get("id")
        if (
            not messages.full()
            and isinstance(msg_id, str) and msg_id.strip()
            and message[1].startswith("/") and accepts_command(message[1])
        ):
            messages.put_nowait((message[1], msg_id))

    async def process() -> None:
        while True:
            text, msg_id = await messages.get()
            await on_message(text, msg_id)

    def ready() -> None:
        LOG.info("QQ 指令网关已就绪，会话类型 %s", kind)

    gateway = asyncio.create_task(_listen(app_id, app_secret, dispatch, None, ready))
    worker = asyncio.create_task(process())
    try:
        done, _ = await asyncio.wait((gateway, worker), return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        gateway.cancel()
        worker.cancel()
        await asyncio.gather(gateway, worker, return_exceptions=True)


async def _listen(
    app_id: str, app_secret: str, handle: Callable[[dict], Awaitable[str | None]],
    timeout: float | None, on_ready: Callable[[], None] | None,
) -> str | None:
    try:
        async with asyncio.timeout(timeout):
            headers = await asyncio.to_thread(access_headers, app_id, app_secret)
            address = await _gateway(headers)
            async with QQConnect(
                address, proxy=None, open_timeout=12, close_timeout=2, max_size=256 * 1024,
            ) as socket:
                first = _packet(await asyncio.wait_for(socket.recv(), timeout=12))
                data = first.get("d")
                interval = data.get("heartbeat_interval") if isinstance(data, dict) else None
                if first.get("op") != 10 or type(interval) is not int or interval <= 0:
                    raise RuntimeError("QQ 事件网关握手未完成，请重试绑定。")
                await socket.send(json.dumps({
                    "op": 2,
                    "d": {"token": headers["Authorization"], "intents": GROUP_AND_C2C,
                          "shard": [0, 1], "properties": {}},
                }))
                loop = asyncio.get_running_loop()
                heartbeat = loop.time() + interval / 1000
                sequence = None
                awaiting_ack = False
                ready = False
                ready_deadline = loop.time() + 15
                while True:
                    if not ready and loop.time() >= ready_deadline:
                        raise RuntimeError("QQ 事件网关登录超时。")
                    if loop.time() >= heartbeat:
                        if awaiting_ack:
                            raise RuntimeError("QQ 事件连接已中断，请重新绑定。")
                        await socket.send(json.dumps({"op": 1, "d": sequence}))
                        awaiting_ack = True
                        heartbeat = loop.time() + interval / 1000
                    try:
                        deadline = heartbeat if ready else min(heartbeat, ready_deadline)
                        event = _packet(await asyncio.wait_for(
                            socket.recv(), timeout=max(0.001, deadline - loop.time())
                        ))
                    except TimeoutError:
                        continue
                    if type(event.get("s")) is int:
                        sequence = event["s"]
                    if event.get("op") == 11:
                        awaiting_ack = False
                    if event.get("op") == 1:
                        await socket.send(json.dumps({"op": 1, "d": sequence}))
                    if event.get("op") in (7, 9):
                        raise RuntimeError("QQ 关闭了事件会话，请检查权限或重新绑定。")
                    if not ready and event.get("op") == 0 and event.get("t") == "READY":
                        ready = True
                        if on_ready:
                            on_ready()
                    if ready and (recipient := await handle(event)):
                        return recipient
    except ConnectionClosed as exc:
        close_code = exc.rcvd.code if exc.rcvd else None
        if close_code == 4014:
            raise RuntimeError("Bot 缺少 QQ 群聊或私聊事件权限，请到开放平台检查订阅。") from None
        if close_code == 4914:
            raise RuntimeError("该 Bot 仅允许在 QQ 沙箱使用，请检查开放平台配置。") from None
        raise RuntimeError("QQ 事件连接已断开，请重新绑定。") from None
    except TimeoutError:
        if timeout is None:
            raise RuntimeError("QQ 事件连接超时。") from None
        return None
    except (httpx.HTTPError, WebSocketException, ValueError, OSError):
        raise RuntimeError("无法连接 QQ 事件网关，请检查网络及 Bot 权限后重试。") from None
