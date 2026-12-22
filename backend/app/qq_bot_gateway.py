from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from app.qq_bot_client import QQ_API, access_headers

GROUP_AND_C2C = 1 << 25
GATEWAY_HOSTS = {"api.bot.qq.com", "api.sgroup.qq.com", "sandbox.api.sgroup.qq.com"}


class QQConnect(connect):
    def process_redirect(self, exc: Exception) -> Exception:
        # 官方网关地址经过校验，重定向不能改变信任范围。
        return exc


def target_from_event(packet: dict, kind: str, code: str) -> str | None:
    expected = "GROUP_AT_MESSAGE_CREATE" if kind == "group" else "C2C_MESSAGE_CREATE"
    data = packet.get("d")
    if packet.get("op") != 0 or packet.get("t") != expected or not isinstance(data, dict):
        return None
    content = data.get("content")
    if not isinstance(content, str) or content.strip().upper() != code:
        return None
    author = data.get("author")
    recipient = data.get("group_openid") if kind == "group" else (
        author.get("user_openid") if isinstance(author, dict) else None
    )
    if isinstance(recipient, str) and 0 < len(recipient) <= 256 and recipient.strip() == recipient:
        return recipient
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
                while True:
                    if loop.time() >= heartbeat:
                        if awaiting_ack:
                            raise RuntimeError("QQ 事件连接已中断，请重新绑定。")
                        await socket.send(json.dumps({"op": 1, "d": sequence}))
                        awaiting_ack = True
                        heartbeat = loop.time() + interval / 1000
                    try:
                        event = _packet(await asyncio.wait_for(
                            socket.recv(), timeout=max(0.001, heartbeat - loop.time())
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
                        on_ready()
                    if ready and (recipient := target_from_event(event, kind, code)):
                        return recipient
    except ConnectionClosed as exc:
        close_code = exc.rcvd.code if exc.rcvd else None
        if close_code == 4014:
            raise RuntimeError("Bot 缺少 QQ 群聊或私聊事件权限，请到开放平台检查订阅。") from None
        if close_code == 4914:
            raise RuntimeError("该 Bot 仅允许在 QQ 沙箱使用，请检查开放平台配置。") from None
        raise RuntimeError("QQ 事件连接已断开，请重新绑定。") from None
    except TimeoutError:
        return None
    except (httpx.HTTPError, WebSocketException, ValueError, OSError):
        raise RuntimeError("无法连接 QQ 事件网关，请检查网络及 Bot 权限后重试。") from None
