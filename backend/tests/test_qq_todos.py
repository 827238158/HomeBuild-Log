import asyncio
import datetime as dt
import json
from dataclasses import replace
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
        result = {"items": draft if isinstance(draft, list) else [draft]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

    return httpx.Client(transport=httpx.MockTransport(respond))


def _run(app_client, command, draft, key="app:1", *, active=lambda: True, now=NOW, config=AI):
    sessions = create_session_factory(app_client.app.state.engine)
    with _provider(draft) as mimo:
        return todo_reply(sessions, config, mimo, command, key, active, now=now)


def test_qq_todos_dates_resolve_across_new_year():
    today = dt.date(2026, 12, 31)
    assert _dates("12月30日、1月2日、2026年1月2号、下下周一、1．1日、一月二十一号", today) == [
        ("12月30日", dt.date(2026, 12, 30)),
        ("1月2日", dt.date(2027, 1, 2)),
        ("2026年1月2号", dt.date(2026, 1, 2)),
        ("下下周一", dt.date(2027, 1, 11)),
        ("1．1日", dt.date(2027, 1, 1)),
        ("一月二十一号", dt.date(2027, 1, 21)),
    ]


def test_qq_todos_pass_spoken_and_dotted_dates_to_mimo():
    client = _client()
    now = dt.datetime(2026, 12, 31, 17, 58, tzinfo=BEIJING)
    sessions = create_session_factory(client.app.state.engine)
    examples = [
        ("1.1号", "新增1.1号待办，安装米家空调并测试", "安装米家空调并测试"),
        ("一月一号", "一月一号帮我记个待办，验收冰箱", "验收冰箱"),
    ]
    for index, (date_text, command, title) in enumerate(examples, 1):
        calls = []
        with _provider({"action": "add", "plan": 1, "new_text": title}, calls) as mimo:
            pages = todo_reply(sessions, AI, mimo, command, f"app:{index}", lambda: True, now=now)
        (messages,) = calls
        assert f"{date_text} → 2027-01-01" in messages[0]["content"]
        assert messages[1]["content"] == command
        assert f"已新增待办 · {title}" in pages[0]

    rows = client.get(f"{URL}?start=2027-01-01").json()
    assert {(row["date"], row["text"]) for row in rows} == {
        ("2027-01-01", title) for _, _, title in examples
    }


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
        "action": "complete", "plan": 1, "target": "复尺", "completed_on": 2,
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
    clarify = {"action": "clarify", "reason": "date"}
    assert "计划日期" in _run(client, "新增量窗户", clarify)[0]
    assert "计划日期" in _run(client, "新增待办，核对 1.1 米高的窗户", clarify)[0]
    assert "无效" in _run(client, "新增2.30号待办，量窗户", None)[0]
    assert "无效" in _run(client, "2026-02-30 新增量窗户", None)[0]
    assert "计划日期" in _run(client, "明天新增量窗户", {
        "action": "add", "plan": 2, "new_text": "量窗户",
    })[0]
    assert "没有返回有效结果" in _run(client, "明天新增量窗户", {
        "action": "add", "plan": "1.0", "new_text": "量窗户",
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


def test_qq_records_explicit_done_and_mixed_batches_without_a_model():
    client = _client()
    offline = replace(AI, enabled=False)
    now = dt.datetime(2026, 12, 31, 15, tzinfo=BEIJING)
    day = "2026-12-31"
    title = "重新协商好餐边柜岩板方案"
    pages = _run(client, f"记录下今天已办：{title}", None, now=now, config=offline)
    assert f"已记录已办 · {title}" in pages[0] and f"已完成 · {title}" in pages[0]
    (first,) = client.get(f"{URL}?start={day}").json()
    assert first["done"] and dt.datetime.fromisoformat(first["completed_at"]) == now

    pending = client.post(URL, json={"date": day, "text": "量窗户"}).json()
    command = "今天已办：\n1、量窗户\n2、选灯；明天待办：验收、3.5平柜体报价"
    pages = _run(client, command, None, "app:2", now=now, config=offline)
    assert "已处理 4 项待办" in pages[0]
    assert all(value in "\n".join(pages) for value in (day, "2027-01-01", "未完成 · 验收"))
    assert "已经处理过" in _run(client, command, None, "app:2", now=now, config=offline)[0]
    rows = {row["text"]: row for row in client.get(f"{URL}?start={day}").json()}
    assert len(rows) == 5
    assert rows["量窗户"]["done"] and rows["量窗户"]["id"] == pending["id"]
    assert rows["选灯"]["done"] and rows["选灯"]["completed_at"]
    assert not rows["验收"]["done"] and rows["验收"]["date"] == "2027-01-01"
    assert "3.5平柜体报价" in rows


def test_qq_batch_rolls_back_on_invalid_or_ambiguous_items():
    client = _client()
    offline = replace(AI, enabled=False)
    week = f"{URL}?start=2026-12-24"
    assert "不能晚于今天" in _run(client, "今天待办：选灯；明天已办：复尺", None, config=offline)[0]
    assert "每组事项都需要日期" in _run(
        client, "今天待办：选灯；已办：复尺", None, config=offline,
    )[0]
    assert "重复" in _run(client, "今天待办：选灯；今天已办：选灯", None, config=offline)[0]
    assert client.get(week).json() == []
    for _ in range(2):
        assert client.post(URL, json={"date": "2026-12-24", "text": "复尺"}).status_code == 201
    result = _run(client, "明天待办：选灯；今天已办：复尺", None, config=offline)
    assert "多条同名" in result[0]
    assert len(client.get(week).json()) == 2
    assert client.get("/api/v1/audit?target_table=weekly_todos").json() == []


def test_qq_can_record_past_completed_todo_from_natural_language():
    client = _client()
    pages = _run(client, "帮我登记昨天已经办完的复尺", {
        "action": "record_done", "plan": 1, "new_text": "复尺",
    })
    assert "已记录已办" in pages[0]
    (row,) = client.get(f"{URL}?start=2026-12-23").json()
    assert row["date"] == "2026-12-23" and row["done"]
    completed_at = dt.datetime.fromisoformat(row["completed_at"]).astimezone(BEIJING)
    assert completed_at == dt.datetime(2026, 12, 23, tzinfo=BEIJING)


def test_qq_can_mix_completed_and_pending_todos_in_one_natural_message():
    client = _client()
    message = "记一下，今天复尺和选灯都做完了，明天还要验收和订门"
    pages = _run(client, message, [
        {"action": "record_done", "plan": "1", "completed_on": "1", "new_text": "复尺"},
        {"action": "record_done", "plan": 1, "new_text": "选灯"},
        {"action": "add", "plan": "2", "new_text": "验收"},
        {"action": "add", "plan": 2, "new_text": "订门"},
    ])
    assert "已处理 4 项待办" in pages[0]
    rows = {row["text"]: row for row in client.get(f"{URL}?start=2026-12-24").json()}
    assert {name for name, row in rows.items() if row["done"]} == {"复尺", "选灯"}
    assert {name for name, row in rows.items() if row["date"] == "2026-12-25"} == {"验收", "订门"}

    missing = _run(client, "今天记录已办复测，另外记录安排上门", [
        {"action": "record_done", "plan": 1, "new_text": "复测"},
        {"action": "add", "new_text": "安排上门"},
    ], "app:2")
    assert "请加上计划日期" in missing[0]
    assert len(client.get(f"{URL}?start=2026-12-24").json()) == 4


def test_qq_todo_answers_from_actual_completion_records_and_never_writes():
    client = _client()
    week = f"{URL}?start=2026-12-23"
    row = client.post(URL, json={"date": "2026-12-23", "text": "验收冰箱"}).json()
    patched = client.patch(f"{URL}/{row['id']}", json={
        "version": row["version"], "done": True, "completed_date": "2026-12-24",
    })
    assert patched.status_code == 200, patched.text
    client.post(URL, json={"date": "2026-12-24", "text": "订门"})
    before = client.get(week).json()
    calls = []

    def respond(request):
        messages = json.loads(request.content)["messages"]
        assert [message["role"] for message in messages] == ["system", "user"]
        assert messages[1]["content"] == "今天已办：都做完了什么？"
        calls.append(messages)
        if len(calls) == 1:
            draft = {"query": {
                "date_from": "2026-12-24", "date_to": "2026-12-24",
                "date_field": "completed", "status": "done",
            }}
        else:
            evidence = json.loads(messages[0]["content"].split("本轮查询结果：", 1)[1])
            assert evidence["total"] == 1
            assert evidence["items"] == [{
                "title": "验收冰箱", "planned_date": "2026-12-23", "done": True,
                "completed_date": "2026-12-24",
            }]
            draft = {"answer": "今天完成了验收冰箱，原定昨天。"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(draft)}}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as mimo:
        pages = todo_reply(create_session_factory(client.app.state.engine), AI, mimo,
                           "今天已办：都做完了什么？", "query", lambda: True, now=NOW)
    assert len(calls) == 2 and pages == ["今天完成了验收冰箱，原定昨天。"]
    assert client.get(week).json() == before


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
        assert accepts_command("/代办 明天新增量窗户") and not accepts_command("/代查 明天有什么")
        assert not accepts_command("明天新增量窗户") and not accepts_command("/待办明天新增量窗户")
        await handle("明天新增量窗户", "ordinary")
        await handle("/待办明天新增量窗户", "unknown")
        await handle("/代办 明天新增量窗户", "written")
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
