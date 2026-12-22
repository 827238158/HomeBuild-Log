import asyncio
import json

import pytest

from app import qq_bot_gateway as gateway
from app.qq_bot_client import send_reply


@pytest.mark.parametrize("kind", ["private", "group"])
def test_bound_session_and_heartbeat_during_reply(monkeypatch, kind):
    started = asyncio.Event()
    received = []
    events = [
        {"op": 10, "d": {"heartbeat_interval": 45000}},
        {"op": 0, "t": "READY"},
    ]
    expected = "GROUP_AT_MESSAGE_CREATE" if kind == "group" else "C2C_MESSAGE_CREATE"
    other = "C2C_MESSAGE_CREATE" if kind == "group" else "GROUP_AT_MESSAGE_CREATE"
    for event, target, msg_id, text in [
        (other, "bound", "1", "/待办"),
        ("GROUP_MESSAGE_CREATE", "bound", "2", "/待办"),
        (expected, "other", "3", "/待办"),
        (expected, "bound", "", "/待办"),
        (expected, "bound", "4", "普通消息"),
        (expected, "bound", "5", " /待办 "),
    ]:
        events.append({"op": 0, "t": event, "d": {
            "id": msg_id, "content": text, "group_openid": target,
            "author": {"user_openid": target},
        }})

    class Socket:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def recv(self):
            if events:
                return json.dumps(events.pop(0))
            await started.wait()
            return json.dumps({"op": 1})

        async def send(self, packet):
            if json.loads(packet)["op"] == 1:
                raise RuntimeError("heartbeat sent")

    async def reply(text, msg_id):
        received.append((text, msg_id))
        started.set()
        await asyncio.Event().wait()

    async def address(headers):
        return "mock"

    async def run():
        async with asyncio.timeout(3):
            await gateway.listen_commands("1", "secret", kind, "bound", reply)

    monkeypatch.setattr(gateway, "_gateway", address)
    monkeypatch.setattr(gateway, "access_headers", lambda *_: {"Authorization": "mock"})
    monkeypatch.setattr(gateway, "QQConnect", lambda *args, **kwargs: Socket())
    with pytest.raises(RuntimeError, match="heartbeat sent"):
        asyncio.run(run())
    assert received == [("/待办", "5")]


@pytest.mark.parametrize(("kind", "path"), [("group", "groups"), ("private", "users")])
def test_reply_references_original_message(kind, path):
    sent = []

    def post(url, body, stage, headers=None):
        if headers is None:
            return {"access_token": "mock"}
        assert url == f"/v2/{path}/target/messages"
        sent.append(body)
        return {"id": "ok"}

    send_reply(["一", "二"], "1", "secret", kind, "target", "original", request=post)
    assert sent == [
        {"msg_type": 0, "content": "一", "msg_id": "original", "msg_seq": 1},
        {"msg_type": 0, "content": "二", "msg_id": "original", "msg_seq": 2},
    ]
