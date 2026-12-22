from __future__ import annotations

import asyncio
import datetime as dt
import json
import sqlite3
import time
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app import qq_bot_commands, qq_bot_gateway, qq_bot_migrate, weekly_todo_push
from app.api import qq_bot
from app.core.config import CONFIG_FILE_NAME, SecretsConfig, _hash_password
from app.core.paths import build_storage_paths
from app.main import create_app
from app.qq_bot_client import send_messages
from app.qq_bot_gateway import target_from_event
from app.qq_bot_store import STATE_FILENAME, BotStore
from app.weekly_todo_push import BEIJING

PREFIX = "/api/v1/qq-bot"


def _login(client: TestClient, password: str) -> None:
    token = client.post("/api/v1/auth/login", json={"password": password}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"


def test_bind_confirm_send_and_persist(tmp_path, monkeypatch):
    paths = build_storage_paths(tmp_path)
    secrets = SecretsConfig(paths.config)
    password = "test-password"
    paths.config.mkdir()
    (paths.config / CONFIG_FILE_NAME).write_text(json.dumps({
        "admin_password_hash": _hash_password(password), "jwt_secret": "a" * 64,
    }), encoding="utf-8")
    received = []
    sent = []

    async def receive(app_id, secret, kind, code, timeout, *, on_ready):
        on_ready()
        received.append((app_id, kind, code, timeout))
        return "GROUP123LAST01"

    monkeypatch.setattr(qq_bot, "receive_target", receive)
    def send(pages, *config):
        sent.append((pages, config))

    monkeypatch.setattr(qq_bot, "send_messages", send)
    listening = []

    async def listen(*args):
        listening.append(args[3])
        await asyncio.Event().wait()

    monkeypatch.setattr(qq_bot_commands, "listen_commands", listen)

    with TestClient(create_app(storage_paths=paths, secrets=secrets)) as client:
        assert client.get(PREFIX).status_code == 401
        # 覆盖正常启动及鉴权，而不是绕过中间件直接调用配置路由。
        _login(client, password)
        assert client.put(PREFIX + "/commands", json={"enabled": True}).status_code == 409
        assert client.put(PREFIX + "/weekly-todo", json={"enabled": True}).status_code == 409
        credentials = {"app_id": "1001", "app_secret": "test-secret"}
        assert "test-secret" not in client.put(PREFIX + "/credentials", json=credentials).text
        invalid = client.put(PREFIX + "/credentials", json={
            "app_id": "1001", "app_secret": {"raw": "test-secret"},
        })
        assert invalid.status_code == 422
        assert "test-secret" not in invalid.text

        started = client.post(PREFIX + "/binding", json={"kind": "group"}).json()
        binding_path = PREFIX + "/binding/" + started["id"]
        for _ in range(30):
            candidate = client.get(binding_path).json()
            if candidate["status"] == "found":
                break
            time.sleep(0.01)
        assert candidate["status"] == "found"
        assert received[0][2] == started["code"]
        assert "GROUP123LAST01" not in str(candidate)
        assert client.get(PREFIX).json()["recipient_kind"] is None
        assert client.post(binding_path + "/confirm").json()["recipient_kind"] == "group"
        assert client.post(binding_path + "/confirm").status_code == 404
        assert client.post(PREFIX + "/test-message").status_code == 200
        assert sent == [(["HomeBuild Log · QQ Bot 测试消息"], ("1001", "test-secret",
                                                             "group", "GROUP123LAST01"))]
        switched = client.put(PREFIX + "/weekly-todo", json={"enabled": True}).json()
        assert switched["weekly_todo_enabled"] and switched["next_push_at"]
        assert not switched["commands_enabled"]
        assert client.put(PREFIX + "/commands", json={"enabled": True}).json()["commands_enabled"]

    with TestClient(create_app(storage_paths=paths, secrets=secrets)) as client:
        _login(client, password)
        assert client.get(PREFIX).json()["weekly_todo_enabled"]
        assert client.get(PREFIX).json()["commands_enabled"]
        assert listening == ["GROUP123LAST01"] * 2
        disabled = client.put(PREFIX + "/commands", json={"enabled": False}).json()
        assert disabled["weekly_todo_enabled"] and not disabled["commands_enabled"]
        changed = client.put(PREFIX + "/credentials", json={
            "app_id": "1002", "app_secret": "another-secret",
        }).json()
        assert not changed["weekly_todo_enabled"] and changed["recipient_kind"] is None


def test_commands_upgrade_and_reply(tmp_path, monkeypatch):
    store = BotStore(tmp_path / STATE_FILENAME)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("CREATE TABLE bot(id PRIMARY KEY, app_id, app_secret, recipient_kind, "
                   "recipient, enabled)")
        db.execute("INSERT INTO bot VALUES(1, '1001', 'secret', 'private', 'user', 1)")
    store.initialize()
    assert store.read().enabled and not store.read().commands_enabled
    store.set_enabled(True, commands=True)
    store.set_enabled(False)
    database = tmp_path / "todos.db"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE weekly_todos(id, date, text, done, completed_at, created_at)")
        db.execute("INSERT INTO weekly_todos VALUES(1,'2026-01-01','量尺寸',0,NULL,1)")
    replies = []

    async def listen(app_id, secret, kind, recipient, handle):
        await handle("/待办详情", "other")
        await handle("/待办", "one")
        await handle("/待办", "one")
        await handle("/扩展", "two")
        store.set_enabled(False, commands=True)
        await handle("/待办", "three")

    monkeypatch.setitem(qq_bot_commands.COMMANDS, "/扩展", lambda db, now: ["扩展回复"])
    monkeypatch.setattr(qq_bot_commands, "listen_commands", listen)
    monkeypatch.setattr(qq_bot_commands, "send_reply", lambda *args: replies.append(args))

    async def exercise():
        listener = qq_bot_commands.CommandListener(store, database)
        listener.refresh()
        async with asyncio.timeout(5):
            while store.read().commands_enabled:
                await asyncio.sleep(0.01)
        listener.stop()
        await asyncio.gather(listener.task, return_exceptions=True)

    asyncio.run(exercise())
    assert len(replies) == 2
    assert "量尺寸" in replies[0][0][0] and "本周已解决" not in replies[0][0][0]
    assert replies[0][-3:] == ("private", "user", "one")
    assert replies[1][0] == ["扩展回复"]
    store.set_enabled(True)
    assert store.claim_weekly(dt.datetime.now(BEIJING))


def test_import_and_restart_cannot_repeat_the_same_slot(tmp_path):
    path = tmp_path / STATE_FILENAME
    store = BotStore(path)
    store.initialize()
    slot = dt.datetime(2026, 12, 21, 9, 30, tzinfo=BEIJING)
    source = ("1001", "test-secret", "group", "GROUP1", [slot.isoformat()])
    store.import_legacy(*source)
    store.import_legacy(*source)
    assert not store.read().enabled
    store.set_enabled(True)
    assert BotStore(path).claim_weekly(slot) is None
    later = slot.replace(hour=19)
    assert BotStore(path).claim_weekly(later).recipient == "GROUP1"
    assert BotStore(path).claim_weekly(later) is None
    store.set_enabled(False)
    assert store.claim_weekly(slot + dt.timedelta(days=1)) is None


def test_group_and_private_binding_require_matching_type_and_text():
    group = {
        "op": 0, "t": "GROUP_AT_MESSAGE_CREATE",
        "d": {"content": " ab23cd45 ", "group_openid": "GROUP1"},
    }
    private = {
        "op": 0, "t": "C2C_MESSAGE_CREATE",
        "d": {"content": "AB23CD45", "author": {"user_openid": "USER1"}},
    }
    assert target_from_event(group, "group", "AB23CD45") == "GROUP1"
    assert target_from_event(private, "private", "AB23CD45") == "USER1"
    assert target_from_event(group, "private", "AB23CD45") is None
    assert target_from_event(group, "group", "CD45") is None


def test_gateway_identifies_and_waits_until_ready(monkeypatch):
    events = iter([
        {"op": 10, "d": {"heartbeat_interval": 45000}},
        {"op": 0, "t": "C2C_MESSAGE_CREATE", "d": {
            "content": "AB23CD45", "author": {"user_openid": "TOOEARLY"},
        }},
        {"op": 0, "t": "READY", "s": 1},
        {"op": 0, "t": "C2C_MESSAGE_CREATE", "s": 2, "d": {
            "content": "AB23CD45", "author": {"user_openid": "TESTUSER"},
        }},
    ])
    sent = []
    ready = []

    class Socket:
        def __init__(self, url, **options):
            assert url == "wss://api.bot.qq.com/websocket/"
            assert options["proxy"] is None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def recv(self):
            return json.dumps(next(events))

        async def send(self, packet):
            sent.append(json.loads(packet))

    async def gateway(headers):
        assert headers["Authorization"] == "QQBot placeholder"
        return "wss://api.bot.qq.com/websocket/"

    monkeypatch.setattr(qq_bot_gateway, "QQConnect", Socket)
    monkeypatch.setattr(qq_bot_gateway, "_gateway", gateway)
    monkeypatch.setattr(
        qq_bot_gateway, "access_headers", lambda *_: {"Authorization": "QQBot placeholder"},
    )
    recipient = asyncio.run(qq_bot_gateway.receive_target(
        "1001", "secret", "private", "AB23CD45", 5, on_ready=lambda: ready.append(True),
    ))
    assert recipient == "TESTUSER" and ready == [True]
    assert [event["op"] for event in sent] == [2]
    assert sent[0]["d"]["intents"] == 1 << 25


def test_cli_import_uses_existing_credentials_and_attempts(tmp_path, monkeypatch, capsys):
    credentials = tmp_path / "credentials.json"
    credentials.write_text(json.dumps({
        "appId": "1001", "appSecret": "migration-secret", "recipientKind": "group",
        "recipient": "GROUP1",
    }), encoding="utf-8")
    legacy = tmp_path / "sends.sqlite3"
    slot = dt.datetime(2026, 12, 21, 9, 30, tzinfo=BEIJING)
    from app.weekly_todo_push import claim_slot
    assert claim_slot(legacy, slot)
    destination = tmp_path / STATE_FILENAME
    args = [
        "qq_bot_migrate", "--credentials", str(credentials), "--state", str(legacy),
        "--destination", str(destination),
    ]
    monkeypatch.setattr("sys.argv", args + ["--check"])
    qq_bot_migrate.main()
    assert not destination.exists()
    monkeypatch.setattr("sys.argv", args)
    qq_bot_migrate.main()
    assert "migration-secret" not in capsys.readouterr().out
    store = BotStore(destination)
    assert store.read().recipient == "GROUP1"
    monkeypatch.setattr("sys.argv", args + ["--check"])
    qq_bot_migrate.main()
    store.set_enabled(True, commands=True)
    for flags in (["--check"], []):
        monkeypatch.setattr("sys.argv", args + flags)
        with pytest.raises(SystemExit):
            qq_bot_migrate.main()
    store.set_enabled(False, commands=True)
    assert not store.read().enabled
    store.set_enabled(True)
    assert store.claim_weekly(slot) is None
    store.save_credentials("2002", "different-secret")
    before = destination.read_bytes()
    monkeypatch.setattr("sys.argv", args + ["--check"])
    with pytest.raises(SystemExit):
        qq_bot_migrate.main()
    assert destination.read_bytes() == before


def test_legacy_volume_can_be_empty_before_the_first_scheduled_send(tmp_path):
    assert qq_bot_migrate.scheduled_attempts(tmp_path / "sends.sqlite3") == []


def test_rebinding_resets_permissions_only_when_target_changes(tmp_path):
    store = BotStore(tmp_path / STATE_FILENAME)
    store.initialize()
    config = store.save_credentials("1001", "secret")
    store.set_recipient(config, "group", "old")
    store.set_enabled(True)
    store.set_enabled(True, commands=True)
    store.set_recipient(config, "group", "old")
    assert store.read().enabled and store.read().commands_enabled
    slot = dt.datetime.now(BEIJING)
    assert store.claim_weekly(slot)
    store.set_recipient(config, "group", "new")
    assert not store.read().enabled and not store.read().commands_enabled
    assert not store.last_push()
    store.set_enabled(True)
    assert not store.claim_weekly(slot)
    store.set_recipient(config, "private", "new")
    assert not store.read().enabled


def test_weekly_read_failure_and_partial_delivery_are_not_retried(tmp_path, monkeypatch):
    store = BotStore(tmp_path / STATE_FILENAME)
    store.initialize()
    store.import_legacy("1001", "secret", "group", "target", [])
    store.set_enabled(True)
    service = qq_bot.BotService(store, tmp_path / "missing.db")
    slot = dt.datetime.now(BEIJING)
    calls = []

    def request(path, payload, stage, headers=None):
        if not headers:
            return {"access_token": "token"}
        calls.append(stage)
        return {"id": "ok"} if len(calls) == 1 else {}

    def deliver(*args):
        send_messages(*args, request=request)

    monkeypatch.setattr(qq_bot, "send_messages", deliver)
    service.send_weekly(slot, slot)
    assert "读取清单失败" in service.status()["last_push"]["detail"]
    monkeypatch.setattr(weekly_todo_push, "read_lists", lambda *_: (["长" * 500] * 2, []))
    service.send_weekly(slot, slot)
    assert not calls
    later = weekly_todo_push.next_slot(slot)
    service.send_weekly(later, later)
    service.send_weekly(later, later)
    assert len(calls) == 2
    assert "1/2" in BotStore(store.path).last_push()["detail"]
