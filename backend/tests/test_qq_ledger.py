import asyncio
from datetime import date

import pytest
from fastapi import HTTPException

from app import qq_bot_commands
from app.ledger_query import LedgerQueryScope
from app.qq_bot_store import BotStore
from app.qq_ledger import format_ledger_reply, ledger_reply
from app.weekly_todo_push import MAX_BYTES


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

    def answer(question):
        questions.append(question)
        return "账本摘要"

    async def exercise():
        done = asyncio.Event()

        async def listen(app_id, secret, kind, recipient, handle, *, accepts_command):
            assert accepts_command(f"/查账  {question}")
            assert accepts_command("/查账")
            assert not accepts_command("/查账其他")
            await handle(f" /查账  {question} ", "one")
            await handle(f" /查账  {question} ", "one")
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
    assert questions == [question, ""]
    assert len(replies) == 2
    assert [reply[0] for reply in replies] == [["账本摘要"], ["账本摘要"]]
    assert [reply[-3:] for reply in replies] == [
        (recipient_kind, "recipient", "one"), (recipient_kind, "recipient", "total"),
    ]
