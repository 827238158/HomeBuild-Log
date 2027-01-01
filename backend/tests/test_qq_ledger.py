import asyncio
import json
from datetime import date

import httpx
import pytest
from fastapi import HTTPException

from app import qq_bot_commands
from app.db import create_session_factory
from app.ledger_query import LedgerQueryScope
from app.qq_bot_store import BotStore
from app.qq_ledger import conversational_ledger_reply, format_ledger_reply, ledger_reply
from app.weekly_todo_push import MAX_BYTES
from tests.record_context import record_context
from tests.test_qq_todos import AI
from tests.test_views import _client, _record, _source


def test_ledger_reply_starts_with_net_and_includes_purpose_and_counterparty():
    text = format_ledger_reply({
        "metric": "all",
        "scope": LedgerQueryScope(date_from=date(2026, 12, 20), date_to=date(2026, 12, 20)),
        "totals": {"net_expense_minor": -3501, "expense_minor": 8450,
                   "refund_minor": 11951, "income_minor": 0},
        "ledger_entries": [
            {"title": "厨房照明", "vendor": {"name": "灯具店"}, "direction": "expense",
             "amount_minor": 8450, "occurred_date": "2026-12-20"},
            {"title": "板材退款", "vendor": None, "direction": "refund",
             "amount_minor": 11951, "occurred_date": "2026-12-20"},
        ],
    })
    assert text.splitlines()[:3] == [
        "净支出 −¥35.01", "装修账本 · 2026-12-20", "付款 ¥84.50 · 退款 ¥119.51 · 收入 ¥0.00",
    ]
    assert "付款 ¥84.50｜厨房照明｜灯具店" in text
    assert "退款 ¥119.51｜板材退款｜未填写交易对象" in text


def test_ledger_reply_bounds_large_monthly_results():
    name = "🙂" * 200
    entries = [
        {"title": f"工程 {index} {name}", "vendor": {"name": name}, "direction": "expense",
         "amount_minor": index * 100, "occurred_date": "2026-12-20"}
        for index in range(6, 0, -1)
    ]
    result = {
        "metric": "expense",
        "sort": "amount_desc",
        "limit": None,
        "matched_count": 6,
        "scope": LedgerQueryScope(
            date_from=date(2026, 12, 1), date_to=date(2026, 12, 31),
            vendor_name=name, space_name=name, stage_name=name, keyword=name,
        ),
        "totals": {"net_expense_minor": 420000, "expense_minor": 510000,
                   "refund_minor": 90200, "income_minor": 0},
        "ledger_entries": entries,
    }
    text = format_ledger_reply(result)
    assert "2026-12-01 至 2026-12-31" in text
    assert "结果顺序 · 金额从高到低" in text
    assert "付款流水 · 共 6 笔，此处列前 4 笔" in text
    assert "工程 6" in text and "工程 2" not in text
    assert len(text.encode()) <= MAX_BYTES


def test_ledger_reply_shows_amount_range_and_requested_limit():
    result = {
        "metric": "all",
        "sort": "amount_asc",
        "limit": 2,
        "matched_count": 5,
        "scope": LedgerQueryScope(amount_max_minor=1999),
        "totals": {"net_expense_minor": -1, "expense_minor": 1999,
                   "refund_minor": 1500, "income_minor": 500},
        "ledger_entries": [
            {"title": "十五元退款", "vendor": None, "direction": "refund",
             "amount_minor": 1500, "occurred_date": "2026-11-04"},
            {"title": "十九元九角付款", "vendor": None, "direction": "expense",
             "amount_minor": 1999, "occurred_date": "2026-11-02"},
        ],
    }
    text = format_ledger_reply(result)
    assert "装修账本 · 全部账目\n金额 ≤ ¥19.99" in text
    assert "结果顺序 · 金额从低到高 · 取前 2 笔" in text
    assert "【流水 · 共 5 笔，按条件取前 2 笔】" in text
    assert text.index("十五元退款") < text.index("十九元九角付款")
    assert "完整流水见 HomeBuild Log 账本。" in text


def test_ledger_reply_explains_known_errors():
    def query(_):
        raise HTTPException(422, "请明确要查的范围。")

    assert ledger_reply("有多少", query) == "请明确要查的范围。"


def test_conversational_ledger_compares_local_effective_totals():
    client = _client()
    record_context(client)
    source_id = _source(client, "不应交给 MiMo 的来源原文")
    for title, status, day, amount in (
        ("十一月瓷砖", "paid", "2026-11-15", 62500),
        ("十二月瓷砖", "paid", "2026-12-10", 93000),
        ("瓷砖待付尾款", "planned", "2026-12-12", 40000),
    ):
        _record(client, source_id, {
            "record_type": "ledger", "ledger_kind": "payment", "direction": "expense",
            "title": title, "status": status, "payment_kind": "other", "occurred_date": day,
            "amount_minor": amount,
        })
    calls = []
    question = "那12月和11月分别付了多少？"
    history = (("/查账 瓷砖付了多少？", "我查到了瓷砖付款。"),)

    def respond(request):
        messages = json.loads(request.content)["messages"]
        assert [message["role"] for message in messages] == ["system", "user", "assistant", "user"]
        assert [message["content"] for message in messages[1:]] == [*history[0], question]
        calls.append(messages)
        if len(calls) == 1:
            draft = {"queries": [{
                "metric": "expense",
                "scope": {"keyword": "瓷砖", "date_from": start, "date_to": end},
            } for start, end in [("2026-12-01", "2026-12-31"), ("2026-11-01", "2026-11-30")]]}
        else:
            content = messages[0]["content"]
            evidence = json.loads(content.split("本轮查询结果：", 1)[1])
            reports = evidence["queries"]
            assert [report["totals_minor"]["expense_minor"] for report in reports] == [93000, 62500]
            assert evidence["first_minus_second_minor"]["expense_minor"] == 30500
            assert "不应交给 MiMo 的来源原文" not in content and "瓷砖待付尾款" not in content
            draft = {"answer": "12月付了930元，11月付了625元。"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(draft)}}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as mimo:
        answer = conversational_ledger_reply(
            create_session_factory(client.app.state.engine), AI, mimo, question, history=history,
        )
    assert len(calls) == 2 and "12月付了930元，11月付了625元。" in answer
    assert "2026-12-01 至 2026-12-31" in answer and "付款 ¥930.00" in answer
    assert "2026-11-01 至 2026-11-30" in answer and "付款 ¥625.00" in answer
    assert "第 1 组减第 2 组 · ¥305.00" in answer


@pytest.mark.parametrize(("alias", "uses_model"), [("星海", False), ("卖龙头的那家", True)])
def test_qq_resolves_archive_alias_and_retries_keywords_inside_original_scope(alias, uses_model):
    client = _client()
    record_context(client)
    source_id = _source(client, "装修采购测试")
    vendor = client.post("/api/v1/vendors", json={"name": "星海家居专卖店"}).json()
    other = client.post("/api/v1/vendors", json={"name": "另一家卫浴店"}).json()
    for day, vendor_id, amount in (
        ("2026-12-20", vendor["id"], 68000),
        ("2026-11-20", vendor["id"], 76000),
        ("2026-12-21", other["id"], 64000),
    ):
        _record(client, source_id, {
            "record_type": "ledger", "ledger_kind": "payment", "direction": "expense",
            "title": f"{day}购置款", "description": "恒温花洒安装",
            "status": "paid", "payment_kind": "other", "occurred_date": day,
            "amount_minor": amount, "vendor_id": vendor_id,
        })
    query = f"12月{alias}的淋浴恒温龙头付了多少？"
    calls = []

    def respond(request):
        messages = json.loads(request.content)["messages"]
        system = messages[0]["content"]
        calls.append(system)
        if len(calls) == 1:
            draft = {"queries": [{"metric": "expense", "scope": {
                "vendor_name": alias, "keyword": "淋浴恒温龙头",
                "date_from": "2026-12-01", "date_to": "2026-12-31",
            }}]}
        elif "候选档案：" in system:
            options = [candidate["name"] for candidate in
                       json.loads(system.split("候选档案：", 1)[1])[0]["candidates"]]
            draft = {"choices": [options.index("星海家居专卖店") + 1]}
        elif "original_keyword" in system:
            assert "2026-12-20购置款" in system
            assert "2026-11-20购置款" not in system and "2026-12-21购置款" not in system
            draft = {"keywords": [["恒温花洒"]]}
        else:
            assert '"expense_minor": 68000' in system
            draft = {"answer": ""}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(draft)}}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as mimo:
        reply = conversational_ledger_reply(
            create_session_factory(client.app.state.engine), AI, mimo, query,
        )
    assert len(calls) == (4 if uses_model else 3)
    assert "星海家居专卖店" in reply and "同义检索 恒温花洒" in reply and "付款 ¥680.00" in reply
    assert "¥760.00" not in reply and "¥640.00" not in reply


def test_qq_clarifies_an_ambiguous_archive_then_accepts_a_natural_choice():
    client = _client()
    source_id = _source(client, "柜子采购测试")
    for name, amount in (("星海总店", 9000), ("星海分店", 6000)):
        vendor = client.post("/api/v1/vendors", json={"name": name}).json()
        _record(client, source_id, {
            "record_type": "ledger", "ledger_kind": "payment", "direction": "expense",
            "title": f"{name}柜子款", "amount_minor": amount, "vendor_id": vendor["id"],
            "status": "paid", "payment_kind": "other", "occurred_date": "2026-12-01",
        })

    def respond(request):
        messages = json.loads(request.content)["messages"]
        system, current = messages[0]["content"], messages[-1]["content"]
        if "候选档案：" in system:
            draft = {"choices": ["ambiguous"]}
        elif "本轮查询结果：" in system:
            draft = {"answer": ""}
        else:
            name = "星海分店" if current == "分店那家" else "星海"
            draft = {"queries": [{"metric": "expense", "scope": {"vendor_name": name}}]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(draft)}}]})

    sessions = create_session_factory(client.app.state.engine)
    question = "星海付了多少钱"
    with httpx.Client(transport=httpx.MockTransport(respond)) as mimo:
        first = conversational_ledger_reply(sessions, AI, mimo, question)
        assert "星海分店" in first and "星海总店" in first and "你指的是哪一个" in first
        second = conversational_ledger_reply(
            sessions, AI, mimo, "分店那家", history=((f"/查账 {question}", first),),
        )
    assert "星海分店" in second and "付款 ¥60.00" in second and "¥90.00" not in second


@pytest.mark.parametrize("recipient_kind", ["group", "private"])
def test_qq_ledger_routes_to_bound_chat(tmp_path, monkeypatch, recipient_kind):
    store = BotStore(tmp_path / "qq.sqlite3")
    store.initialize()
    saved = store.save_credentials("1001", "secret")
    store.set_recipient(saved, recipient_kind, "recipient")
    store.set_enabled(True, commands=True)
    config = store.read()
    questions, replies = [], []
    question = "给科凡定制总共花了多少，主要花在哪？"

    def answer(question, history):
        questions.append((question, history))
        return "账本摘要"

    async def exercise():
        done = asyncio.Event()

        async def listen(app_id, secret, kind, recipient, handle, *, accepts_command):
            assert accepts_command(f"/查账  {question}")
            assert accepts_command("/查账")
            assert not accepts_command("/查账其他")
            await handle(f" /查账  {question} ", "one")
            await handle(f" /查账  {question} ", "one")
            assert accepts_command("上个月瓷砖付了多少？")
            await handle("上个月瓷砖付了多少？", "second")
            await handle(" /查账 ", "total")
            await handle("/查账其他", "two")
            done.set()

        monkeypatch.setattr(qq_bot_commands, "listen_commands", listen)
        monkeypatch.setattr(qq_bot_commands, "send_reply", lambda *args: replies.append(args))
        listener = qq_bot_commands.CommandListener(store, tmp_path / "db", ledger_reply=answer)
        listener.refresh()
        try:
            await asyncio.wait_for(done.wait(), timeout=5)
        finally:
            listener.stop()
            await asyncio.gather(listener.task, return_exceptions=True)

    assert config is not None
    asyncio.run(exercise())
    first = (f"/查账  {question}", "账本摘要")
    assert questions == [
        (question, ()),
        ("上个月瓷砖付了多少？", (first,)),
        ("", (first, ("/查账 上个月瓷砖付了多少？", "账本摘要"))),
    ]
    assert [reply[0] for reply in replies] == [["账本摘要"]] * 3
    assert [reply[-3:] for reply in replies] == [
        (recipient_kind, "recipient", key) for key in ("one", "second", "total")
    ]


def test_qq_history_is_shared_bounded_and_cleared_after_idle(tmp_path, monkeypatch):
    store = BotStore(tmp_path / "qq.sqlite3")
    store.initialize()
    saved = store.save_credentials("1001", "secret")
    store.set_recipient(saved, "group", "recipient")
    store.set_enabled(True, commands=True)
    seen = []

    def ledger(question, history):
        seen.append(history)
        return f"账本 {question}"

    def todo(question, key, active, history, pending, clarification_only):
        seen.append(history)
        return [f"待办 {question}"]

    async def exercise():
        done = asyncio.Event()
        loop = asyncio.get_running_loop()
        call_later = loop.call_later
        expiries = []

        def track_expiry(delay, callback, *args, **kwargs):
            timer = call_later(delay, callback, *args, **kwargs)
            if delay == 900:
                expiries.append((timer, callback))
            return timer

        async def listen(app_id, secret, kind, recipient, handle, *, accepts_command):
            for index in range(101):
                await handle(f"/查账 第{index}笔", f"ledger-{index}")
            await handle("/代办 哪天验收？", "todo")
            assert all(timer.cancelled() for timer, _ in expiries[:-1])
            timer, clear = expiries[-1]
            assert not timer.cancelled()
            clear()
            await handle("/查账 这个月呢？", "after-idle")
            done.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(loop, "call_later", track_expiry)
        monkeypatch.setattr(qq_bot_commands, "listen_commands", listen)
        monkeypatch.setattr(qq_bot_commands, "send_reply", lambda *args: None)
        listener = qq_bot_commands.CommandListener(
            store, tmp_path / "db", ledger_reply=ledger, todo_reply=todo,
        )
        listener.refresh()
        try:
            await asyncio.wait_for(done.wait(), timeout=5)
        finally:
            listener.stop()
            await asyncio.gather(listener.task, return_exceptions=True)

    asyncio.run(exercise())
    assert not seen[0] and not seen[-1]
    assert seen[-2] == tuple((f"/查账 第{i}笔", f"账本 第{i}笔") for i in range(93, 101))
