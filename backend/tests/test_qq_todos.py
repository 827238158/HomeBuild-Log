import asyncio
import datetime as dt
import json
from threading import Event

import httpx

from app import qq_bot_commands
from app.core.config import AIConfig, AIProviderConfig
from app.db import create_session_factory
from app.qq_todos import _dates, todo_reply
from app.weekly_todo_push import BEIJING, MAX_BYTES
from tests.test_weekly_todos import URL, _client

NOW = dt.datetime(2026, 12, 24, 15, tzinfo=BEIJING)
AI = AIConfig(True, ("mimo",), 12, 0, {
    "mimo": AIProviderConfig("mimo", "https://mimo.invalid/v1", "mimo-test", "api-key", "test-key"),
})


def _provider(draft, calls=None):
    def respond(request):
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["api-key"] == "test-key"
        assert draft is not None, "This instruction should be rejected before invoking MiMo"
        if calls is not None:
            calls.append(json.loads(request.content)["messages"])
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(draft)}}]})

    return httpx.Client(transport=httpx.MockTransport(respond))


def _run(app_client, command, draft, key="app:1", *, active=lambda: True):
    sessions = create_session_factory(app_client.app.state.engine)
    with _provider(draft) as mimo:
        return todo_reply(sessions, AI, mimo, command, key, active, now=NOW)


def test_qq_todos_dates_resolve_across_new_year():
    today = dt.date(2026, 12, 31)
    assert _dates("12月30日、1月2日、2026年1月2号、下下周一", today) == [
        ("12月30日", dt.date(2026, 12, 30)),
        ("1月2日", dt.date(2027, 1, 2)),
        ("2026年1月2号", dt.date(2026, 1, 2)),
        ("下下周一", dt.date(2027, 1, 11)),
    ]


def test_qq_todos_share_web_rows_and_keep_message_idempotency():
    client = _client()
    week = f"{URL}?start=2026-12-24"
    draft = {"action": "add", "plan": 1, "new_text": "量窗户"}
    pages = _run(client, "明天新增量窗户", draft)
    assert "已新增待办 · 量窗户" in pages[0] and "2026-12-25" in pages[0]
    assert "已经处理过" in _run(client, "明天新增量窗户", draft)[0]
    (row,) = client.get(week).json()
    assert row["text"] == "量窗户" and row["version"] == 1

    pages = _run(client, "把周五的量窗户改到下周一并改名为复尺", {
        "action": "edit", "plan": 1, "target": "量窗户", "move_to": 2, "new_text": "复尺",
    }, "app:2")
    assert all(day in "\n".join(pages) for day in ("2026-12-25", "2026-12-28"))
    assert "未完成 · 复尺" in pages[0]
    (moved,) = client.get(week).json()
    assert moved == {**row, "text": "复尺", "date": "2026-12-28", "version": 2}
    stale = client.patch(f"{URL}/{row['id']}", json={"version": 1, "text": "过时修改"})
    assert stale.status_code == 409

    pages = _run(client, "昨天完成了下周一的复尺", {
        "action": "complete", "plan": 2, "target": "复尺", "completed_on": 1,
    }, "app:3")
    assert "已完成 · 复尺" in pages[0]
    (checked,) = client.get(week).json()
    assert checked["done"] and checked["version"] == 3
    checked_at = dt.datetime.fromisoformat(checked["completed_at"]).astimezone(BEIJING)
    assert checked_at.date() == dt.date(2026, 12, 23)

    _run(client, "把下周一的复尺取消勾选", {
        "action": "reopen", "plan": 1, "target": "复尺",
    }, "app:4")
    (unchecked,) = client.get(week).json()
    assert not unchecked["done"] and unchecked["completed_at"] is None
    audits = client.get(f"/api/v1/audit?target_table=weekly_todos&target_id={row['id']}").json()
    assert len(audits) == 4


def test_qq_todos_reject_missing_dates_unverifiable_fields_and_ambiguous_targets():
    client = _client()
    assert "计划日期" in _run(client, "新增量窗户", None)[0]
    assert "无效" in _run(client, "2026-02-30 新增量窗户", None)[0]
    assert "计划日期" in _run(client, "明天新增量窗户", {
        "action": "add", "plan": 2, "new_text": "量窗户",
    })[0]
    assert "完整的待办名称" in _run(client, "明天新增量窗户", {
        "action": "add", "plan": 1, "new_text": "未经要求的标题",
    })[0]
    assert "晚于今天" in _run(client, "明天完成明天的量窗户", {
        "action": "complete", "plan": 2, "target": "量窗户", "completed_on": 1,
    })[0]
    assert "找不到" in _run(client, "把今天的量窗户打勾", {
        "action": "complete", "plan": 1, "target": "量窗户",
    })[0]
    assert client.get(f"{URL}?start=2026-12-24").json() == []

    for _ in range(2):
        assert client.post(URL, json={"date": "2026-12-24", "text": "量窗户"}).status_code == 201
    pages = _run(client, "今天完成了量窗户", {"action": "complete", "plan": 1, "target": "量窗户"})
    assert "多条同名" in pages[0]
    rows = client.get(f"{URL}?start=2026-12-24").json()
    assert len(rows) == 2 and all(not row["done"] and row["version"] == 1 for row in rows)


def test_qq_todos_roll_back_when_listener_stops_and_limit_reply_size():
    client = _client()
    add = {"action": "add", "plan": 1, "new_text": "量窗户"}
    states = iter([True, True, False])
    assert _run(client, "明天新增量窗户", add, active=lambda: next(states)) == []
    week = f"{URL}?start=2026-12-25"
    assert client.get(week).json() == []
    title = "量" * 500
    assert client.post(URL, json={"date": "2026-12-25", "text": title}).status_code == 201
    pages = _run(client, "明天新增量窗户", add)
    assert all(len(page.encode()) <= MAX_BYTES for page in pages)
    assert len(client.get(week).json()) == 2


def test_app_only_routes_todo_writes_from_the_slash_command(monkeypatch):
    client = _client()
    state = client.app.state
    store = state.qq_bot.store
    saved = store.save_credentials("1001", "secret")
    store.set_recipient(saved, "group", "bound")
    replies, calls = [], []
    done = Event()

    async def listen(app_id, secret, kind, recipient, handle, *, accepts_command):
        assert (kind, recipient) == ("group", "bound")
        assert accepts_command("/待办") and accepts_command("/待办 明天新增量窗户")
        assert not accepts_command("明天新增量窗户") and not accepts_command("/待办明天新增量窗户")
        await handle("明天新增量窗户", "ordinary")
        await handle("/待办明天新增量窗户", "unknown")
        await handle("/待办 明天新增量窗户", "written")
        await handle("/待办 明天新增量窗户", "written")
        await handle("/待办", "query")
        done.set()
        await asyncio.Event().wait()

    def send_reply(pages, *args):
        replies.append((pages, args))

    monkeypatch.setattr(qq_bot_commands, "listen_commands", listen)
    monkeypatch.setattr(qq_bot_commands, "send_reply", send_reply)
    monkeypatch.setattr(state.secrets, "get_ai_config", lambda: AI)
    with _provider({"action": "add", "plan": 1, "new_text": "量窗户"}, calls) as mimo:
        monkeypatch.setattr(state, "ai_http_client", mimo)
        assert client.put("/api/v1/qq-bot/commands", json={"enabled": True}).status_code == 200
        assert done.wait(5)
        assert client.put("/api/v1/qq-bot/commands", json={"enabled": False}).status_code == 200
    assert [args[-1] for _, args in replies] == ["written", "query"]
    assert len(calls) == 1 and calls[0][1] == {"role": "user", "content": "明天新增量窗户"}
    assert "已新增待办" in replies[0][0][0]
    assert "量窗户" in replies[1][0][0]
