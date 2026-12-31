import asyncio
import json

import pytest

from app import qq_bot_gateway as gateway
from app.qq_bot_client import send_reply


@pytest.mark.parametrize(("kind", "expected"), [
    ("private", "C2C_MESSAGE_CREATE"),
    ("group", "GROUP_AT_MESSAGE_CREATE"),
    ("group", "GROUP_MESSAGE_CREATE"),
])
def test_bound_session_and_heartbeat_during_reply(monkeypatch, kind, expected):
    started = asyncio.Event()
    received = []
    events = [
        {"op": 10, "d": {"heartbeat_interval": 45000}},
        {"op": 0, "t": "READY"},
    ]
    other = "C2C_MESSAGE_CREATE" if kind == "group" else "GROUP_AT_MESSAGE_CREATE"
    command = {
        "GROUP_MESSAGE_CREATE": "/待办 明天新增量窗户",
        "GROUP_AT_MESSAGE_CREATE": "/查账 给科凡定制总共花了多少，主要花在哪？",
        "C2C_MESSAGE_CREATE": "/待办",
    }[expected]
    for event, target, msg_id, text in [
        (other, "bound", "1", command),
        ("GROUP_MESSAGE_CREATE", "bound", "2", command),
        (expected, "other", "3", command),
        (expected, "bound", "", command),
        (expected, "bound", "4", "普通消息"),
        *((expected, "bound", f"unknown-{i}", "/未知指令") for i in range(40)),
        (expected, "bound", "5", f" {command} "),
    ]:
        data = {
            "id": msg_id, "content": text, "group_openid": target,
            "author": {"user_openid": target},
        }
        if expected == "GROUP_MESSAGE_CREATE" and event == expected and msg_id not in {"", "2"}:
            data["content"] = f"  <@!bot-id>{text}"
            data["mentions"] = [{"is_you": True, "bot": True}]
        events.append({"op": 0, "t": event, "d": data})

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
            await gateway.listen_commands(
                "1", "secret", kind, "bound", reply,
                accepts_command=lambda text: text == command,
            )

    monkeypatch.setattr(gateway, "_gateway", address)
    monkeypatch.setattr(gateway, "access_headers", lambda *_: {"Authorization": "mock"})
    monkeypatch.setattr(gateway, "QQConnect", lambda *args, **kwargs: Socket())
    with pytest.raises(RuntimeError, match="heartbeat sent"):
        asyncio.run(run())
    assert received == [(command, "5")]


def test_group_message_requires_real_bot_mention_and_ignores_bot_authors():
    packet = {"op": 0, "t": "GROUP_MESSAGE_CREATE", "d": {
        "content": "@安庆小虾 /查账", "group_openid": "bound",
        "author": {"bot": False}, "mentions": [{"is_you": False}],
    }}
    assert gateway._message(packet, "group") is None

    packet["d"]["content"] = " <@!bot-id> /查账"
    packet["d"]["mentions"] = [{"is_you": True}]
    packet["d"]["author"]["bot"] = True
    assert gateway._message(packet, "group") is None


@pytest.mark.parametrize(("mentions", "author"), [
    ([{"is_you": 1}], {"bot": False}),
    ([{"is_you": "true"}], {"bot": False}),
    ([{"is_you": False}, {"is_you": 1}], {"bot": False}),
    ([{"is_you": True}], {"bot": True}),
    (None, {"bot": False}),
    ("is_you", {"bot": False}),
])
def test_full_group_message_requires_boolean_mention_and_human_author(mentions, author):
    packet = {"op": 0, "t": "GROUP_MESSAGE_CREATE", "d": {
        "content": "<@!bot-id> /待办", "group_openid": "bound",
        "author": author, "mentions": mentions,
    }}
    assert gateway._message(packet, "group") is None


@pytest.mark.parametrize(("content", "expected"), [
    (" <@OPENID> /查账 ", "/查账"),
    ("\n<@!OPENID>\t/待办\n", "/待办"),
    ("\u3000<@OPENID>\u3000/待办\u00a0", "/待办"),
    ("<@OPENID><@OTHER>/待办", "<@OTHER>/待办"),
    ("<@> /待办", "<@> /待办"),
    ("<@OPENID /待办", "<@OPENID /待办"),
    ("@安庆小虾 /查账", "@安庆小虾 /查账"),
])
def test_full_group_message_parses_bot_mention_prefix_and_whitespace(content, expected):
    packet = {"op": 0, "t": "GROUP_MESSAGE_CREATE", "d": {
        "content": content, "group_openid": "bound", "author": {"bot": False},
        "mentions": [{"is_you": True}],
    }}
    assert gateway._message(packet, "group") == ("bound", expected)


def test_group_at_and_private_events_keep_their_original_content_rules():
    group_at = {"op": 0, "t": "GROUP_AT_MESSAGE_CREATE", "d": {
        "content": " /待办 ", "group_openid": "bound",
    }}
    assert gateway._message(group_at, "group") == ("bound", "/待办")
    group_at["d"]["content"] = " <@literal> /待办 "
    assert gateway._message(group_at, "group") == ("bound", "<@literal> /待办")

    private = {"op": 0, "t": "C2C_MESSAGE_CREATE", "d": {
        "content": " /待办 ", "author": {"user_openid": "user"},
    }}
    assert gateway._message(private, "private") == ("user", "/待办")
    assert gateway._message(private, "group") is None
    assert gateway._message(group_at, "private") is None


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
