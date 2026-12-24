from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace

import httpx
import pytest

from app.api.views import run_ledger_query
from app.core.config import AIConfig, AIProviderConfig
from app.db import create_session_factory
from app.ledger_query import CLARIFY_MESSAGES
from app.ledger_rules import LEDGER_DIRECTION_BY_KIND
from tests.record_context import record_context
from tests.test_views import _client, _record, _source

QUERY_PATH = "/api/v1/ledger/query"


def _mimo(client, monkeypatch, draft):
    providers = {
        "deepseek": AIProviderConfig("deepseek", "https://deepseek.invalid", "test", "bearer", "x"),
        "mimo": AIProviderConfig("mimo", "https://mimo.invalid/v1", "test-mimo", "api-key", "y"),
    }
    monkeypatch.setattr(client.app.state.secrets, "get_ai_config", lambda: AIConfig(
        True, ("deepseek", "mimo"), 12, 0, providers,
    ))
    calls = []

    def post(url, *, headers, json, timeout):
        assert url == "https://mimo.invalid/v1/chat/completions"
        assert headers == {"api-key": "y"}
        assert json["model"] == "test-mimo" and json["thinking"] == {"type": "disabled"}
        assert timeout.read == 12
        calls.append(json)
        return httpx.Response(
            200, request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": draft()}}]},
        )

    monkeypatch.setattr(client.app.state, "ai_http_client", SimpleNamespace(post=post))
    return calls


def test_query_uses_local_ledger_totals_and_returns_only_requested_effective_entries(monkeypatch):
    client = _client()
    context = record_context(client)
    source_id = _source(client, "账本私密资料")
    vendor = client.post("/api/v1/vendors", json={"name": "小甲木作"}).json()
    other_vendor = client.post("/api/v1/vendors", json={"name": "小乙木作"}).json()

    def entry(title, kind, status, date, amount, vendor_id=vendor["id"], description=None):
        return _record(client, source_id, {
            "record_type": "ledger", "ledger_kind": kind, "status": status, "title": title,
            "direction": LEDGER_DIRECTION_BY_KIND[kind],
            "amount_minor": amount, "payment_kind": "other", "occurred_date": date,
            "vendor_id": vendor_id, "description": description,
        })

    payment = entry("橱柜首付款", "payment", "paid", "2026-11-02", 120001)
    refund = entry("橱柜退款", "refund", "posted", "2026-11-14", 21000)
    entry("橱柜待付尾款", "payment", "planned", "2026-11-25", 65000)
    entry("橱柜退款已作废", "refund", "voided", "2026-11-18", 2000)
    entry("橱柜上期退款", "refund", "posted", "2026-10-30", 4000)
    entry("橱柜另一家退款", "refund", "posted", "2026-11-15", 6000, other_vendor["id"])
    entry("台面退款", "refund", "posted", "2026-11-19", 8000, description="橱柜一起下单")

    scope = {
        "vendor_name": "小甲木作", "space_name": "测试记录空间", "stage_name": "测试记录阶段",
        "date_from": "2026-11-01", "date_to": "2026-11-30",
    }
    draft = {"metric": "refund", "scope": scope}
    calls = _mimo(client, monkeypatch, lambda: json.dumps(draft, ensure_ascii=False))
    question = "11月小甲木作在测试记录空间、测试记录阶段的退款有多少？"
    response = client.post(QUERY_PATH, json={"question": question})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["metric"] == "refund"
    assert result["scope"] == {
        **scope, "keyword": None, "amount_min_minor": None, "amount_max_minor": None,
    }
    assert result["ledger_entries"][-1]["id"] == refund["id"]
    assert [item["title"] for item in result["ledger_entries"]] == ["台面退款", "橱柜退款"]
    summary = client.get("/api/v1/ledger/summary", params={
        "vendor_id": vendor["id"], "space_id": context["space_ids"][0],
        "stage_id": context["stage_id"], "date_from": scope["date_from"],
        "date_to": scope["date_to"],
    }).json()
    assert result["totals"] == summary["totals"]
    assert result["totals"] == {
        "refund_minor": 29000, "expense_minor": 120001, "income_minor": 0,
        "net_expense_minor": 91001,
    }
    messages = calls[0]["messages"]
    assert len(messages) == 2 and "北京时间当前日期" in messages[0]["content"]
    assert messages[1] == {"role": "user", "content": question}
    serialized = json.dumps(calls[0], ensure_ascii=False)
    assert all(value not in serialized for value in ("账本私密资料", "橱柜首付款", "120001"))

    draft["metric"] = "net_expense"
    scope["keyword"] = "橱柜"
    response = client.post(QUERY_PATH, json={"question": question.replace("退款", "橱柜净支出")})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["totals"]["net_expense_minor"] == 99001
    assert [item["id"] for item in result["ledger_entries"]] == [refund["id"], payment["id"]]


def test_query_supports_amount_range_sort_and_limit(monkeypatch):
    client = _client()
    record_context(client)
    source_id = _source(client, "账本金额与排序测试")
    for title, kind, status, day, amount in (
        ("十九元九角付款", "payment", "paid", "2026-11-02", 1999),
        ("二十元整付款", "payment", "paid", "2026-11-03", 2000),
        ("十五元退款", "refund", "posted", "2026-11-04", 1500),
        ("五元收入", "income", "posted", "2026-11-05", 500),
        ("待付十元", "payment", "planned", "2026-11-06", 1000),
        ("作废三元退款", "refund", "voided", "2026-11-07", 300),
        ("一百元付款", "payment", "paid", "2026-11-08", 10000),
    ):
        _record(client, source_id, {
            "record_type": "ledger", "ledger_kind": kind, "status": status, "title": title,
            "direction": LEDGER_DIRECTION_BY_KIND[kind], "amount_minor": amount,
            "payment_kind": "other", "occurred_date": day,
        })

    draft = {
        "metric": "all", "scope": {"amount_max_minor": 1999}, "sort": "date_desc",
        "limit": None, "clarify_reason": None,
    }
    calls = _mimo(client, monkeypatch, lambda: json.dumps(draft, ensure_ascii=False))
    response = client.post(QUERY_PATH, json={"question": "所有账单中低于20元的账单有哪些？"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["scope"]["amount_max_minor"] == 1999
    assert result["matched_count"] == 3
    assert [item["title"] for item in result["ledger_entries"]] == [
        "五元收入", "十五元退款", "十九元九角付款",
    ]
    assert result["totals"] == {
        "expense_minor": 1999, "refund_minor": 1500, "income_minor": 500,
        "net_expense_minor": -1,
    }
    prompt = calls[0]["messages"][0]["content"]
    assert all(field in prompt for field in (
        "amount_min_minor", "amount_max_minor", "amount_desc", "limit", "clarify_reason",
    ))
    assert all(value not in json.dumps(calls[0], ensure_ascii=False) for value in (
        "十九元九角付款", "十五元退款", "作废三元退款",
    ))

    draft.update(scope={}, sort="amount_desc", limit=2)
    response = client.post(QUERY_PATH, json={"question": "金额最高的2笔流水"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["matched_count"] == 5
    assert [item["title"] for item in result["ledger_entries"]] == ["一百元付款", "二十元整付款"]
    assert result["totals"]["expense_minor"] == 13999
    assert result["totals"]["refund_minor"] == 1500
    assert result["totals"]["income_minor"] == 500
    assert result["totals"]["net_expense_minor"] == 11999

    draft.update(
        scope={"amount_min_minor": 1000, "amount_max_minor": 2000},
        sort="amount_asc", limit=2,
    )
    response = client.post(QUERY_PATH, json={"question": "10到20元的流水，金额从低到高列前2笔"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["matched_count"] == 3
    assert [item["title"] for item in result["ledger_entries"]] == ["十五元退款", "十九元九角付款"]
    assert result["totals"]["net_expense_minor"] == 2499


def test_shared_query_uses_inclusive_month_day_and_all_dates(monkeypatch):
    client = _client()
    record_context(client)
    source_id = _source(client, "账本范围测试")
    for title, kind, day, amount in (
        ("上月付款", "payment", "2024-01-31", 1000),
        ("月初付款", "payment", "2024-02-01", 2000),
        ("月底付款", "payment", "2024-02-29", 3000),
        ("月底退款", "refund", "2024-02-29", 800),
        ("次月收入", "income", "2024-03-01", 200),
    ):
        _record(client, source_id, {
            "record_type": "ledger", "ledger_kind": kind,
            "status": "paid" if kind == "payment" else "posted", "title": title,
            "direction": LEDGER_DIRECTION_BY_KIND[kind],
            "amount_minor": amount, "payment_kind": "other", "occurred_date": day,
        })

    draft = {"metric": "all", "scope": {}}
    calls = _mimo(client, monkeypatch, lambda: json.dumps(draft))
    state = client.app.state
    session_factory = create_session_factory(state.engine)
    for question, start, end, net, expected_titles in (
        ("查2024年2月的账目", "2024-02-01", "2024-02-29", 4200,
         {"月初付款", "月底付款", "月底退款"}),
        ("查2024年2月29日的账目", "2024-02-29", "2024-02-29", 2200,
         {"月底付款", "月底退款"}),
        ("查总帐目", None, None, 5000,
         {"上月付款", "月初付款", "月底付款", "月底退款", "次月收入"}),
    ):
        draft["scope"] = {"date_from": start, "date_to": end}
        result = run_ledger_query(
            session_factory, state.secrets.get_ai_config(), state.ai_http_client,
            question, today=date(2024, 3, 5),
        )
        scope = result["scope"].model_dump(mode="json")
        assert (scope["date_from"], scope["date_to"]) == (start, end)
        assert result["totals"]["net_expense_minor"] == net
        assert {entry["title"] for entry in result["ledger_entries"]} == expected_titles
        assert calls[-1]["messages"][1]["content"] == question
    assert "北京时间当前日期为 2024-03-05" in calls[0]["messages"][0]["content"]
    result = run_ledger_query(
        session_factory, AIConfig(False, (), 12, 0, {}), state.ai_http_client, "   ",
    )
    assert result["metric"] == "all"
    assert not any(result["scope"].model_dump().values())
    assert result["totals"]["net_expense_minor"] == 5000
    assert len(result["ledger_entries"]) == 5
    assert len(calls) == 3


@pytest.mark.parametrize(("metric", "scope", "status", "message"), [
    ("clarify", {}, 422, "不能准确查询"),
    ("all", {"vendor_name": "小甲木作"}, 422, "找不到对应的商家"),
    ("all", {"vendor_name": "虚构商家"}, 422, "无法从原问题确认"),
    ("all", {"date_from": "2026-12-01", "date_to": "2026-11-30"}, 422, "开始日期"),
    ("all", {"amount_min_minor": 3000, "amount_max_minor": 2000}, 422, "金额下限"),
    ("refund", {"amount_minor": 99999}, 502, "未返回有效"),
])
def test_query_rejects_unverifiable_filters(monkeypatch, metric, scope, status, message):
    client = _client()
    _mimo(client, monkeypatch, lambda: json.dumps({"metric": metric, "scope": scope}))
    response = client.post(QUERY_PATH, json={"question": "小甲木作花了多少"})
    assert response.status_code == status
    assert message in response.json()["detail"]


@pytest.mark.parametrize(("reason", "message"), list(CLARIFY_MESSAGES.items()))
def test_query_clarify_explains_reason(monkeypatch, reason, message):
    client = _client()
    _mimo(client, monkeypatch, lambda: json.dumps({
        "metric": "clarify", "scope": {}, "clarify_reason": reason,
    }))
    response = client.post(QUERY_PATH, json={"question": "帮我查一下"})
    assert response.status_code == 422
    assert response.json()["detail"] == message


def test_query_clarify_without_reason_uses_capability_hint(monkeypatch):
    client = _client()
    _mimo(client, monkeypatch, lambda: json.dumps({"metric": "clarify", "scope": {}}))
    response = client.post(QUERY_PATH, json={"question": "这个能查吗"})
    assert response.status_code == 422
    assert response.json()["detail"] == CLARIFY_MESSAGES["unsupported_other"]


def test_query_requires_login_and_mimo_configuration(monkeypatch):
    client = _client()
    calls = _mimo(client, monkeypatch, lambda: "{}")
    authenticated = client.headers.copy()
    client.headers.clear()
    assert client.post(QUERY_PATH, json={"question": "花了多少"}).status_code == 401
    client.headers = authenticated
    assert client.post(QUERY_PATH, json={"question": "   "}).status_code == 422
    deepseek = AIProviderConfig("deepseek", "https://deepseek.invalid", "test", "bearer", "x")
    monkeypatch.setattr(client.app.state.secrets, "get_ai_config", lambda: AIConfig(
        True, ("deepseek",), 12, 0, {"deepseek": deepseek},
    ))
    assert client.post(QUERY_PATH, json={"question": "花了多少"}).status_code == 503
    assert calls == []
