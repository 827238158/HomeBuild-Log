import datetime as dt
import json

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import AIConfig, AIProviderConfig
from app.models import WeeklyTodo
from app.qq_todo_search import TodoQuery, query_todos
from app.weekly_todo_push import BEIJING

DAY = dt.date(2026, 12, 31)
AI = AIConfig(True, ("mimo",), 12, 0, {
    "mimo": AIProviderConfig("mimo", "https://mimo.invalid/v1", "mimo-test", "api-key", "key"),
})


@pytest.fixture
def sessions():
    engine = create_engine("sqlite://")
    WeeklyTodo.__table__.create(engine)
    try:
        yield sessionmaker(engine)
    finally:
        engine.dispose()


def _provider(respond):
    def handler(request):
        messages = json.loads(request.content)["messages"]
        return httpx.Response(200, json={"choices": [{
            "message": {"content": json.dumps(respond(messages), ensure_ascii=False)},
        }]})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_qq_todo_search_resolves_synonyms_within_completion_date_and_status(sessions):
    completed_at = dt.datetime.combine(DAY, dt.time(2), BEIJING)
    with sessions.begin() as db:
        db.add_all([
            WeeklyTodo(date=DAY - dt.timedelta(days=1), text="次卧空调安装", done=True,
                       completed_at=completed_at),
            WeeklyTodo(date=DAY, text="柜门验收", done=True, completed_at=completed_at),
            WeeklyTodo(date=DAY, text="主卧空调安装", done=False),
            WeeklyTodo(date=DAY, text="客厅空调安装", done=True,
                       completed_at=completed_at - dt.timedelta(days=1)),
        ])
    calls = []

    def respond(messages):
        calls.append(messages)
        if len(calls) == 1:
            candidates = json.loads(messages[-1]["content"])["candidates"]
            assert {row["title"] for row in candidates} == {"次卧空调安装", "柜门验收"}
            number = next(row["number"] for row in candidates if row["title"] == "次卧空调安装")
            return {"matches": [number, number]}
        evidence = json.loads(messages[0]["content"].split("本轮查询结果：", 1)[1])
        assert evidence["total"] == 1
        assert evidence["items"] == [{
            "title": "次卧空调安装", "planned_date": "2026-12-30", "done": True,
            "completed_date": "2026-12-31",
        }]
        return {"answer": "今天完成的是次卧空调安装。"}

    query = TodoQuery(date_from=DAY, date_to=DAY, date_field="completed", status="done",
                      keywords=["冷气"])
    with _provider(respond) as client:
        assert query_todos(sessions, AI, client, "今天冷气装好了吗？", query, ()) == [
            "今天完成的是次卧空调安装。",
        ]
    assert len(calls) == 2


def test_qq_todo_search_rejects_candidate_number_outside_results(sessions):
    with sessions.begin() as db:
        db.add(WeeklyTodo(date=DAY, text="空调安装"))
    with _provider(lambda _: {"matches": [2]}) as client:
        query = TodoQuery(keywords=["冷气"])
        pages = query_todos(sessions, AI, client, "冷气装好了吗？", query, ())
    assert pages == ["按计划日没有直接命中，暂时无法完成同义词复查。"]


def test_qq_todo_search_discloses_when_candidate_scope_is_truncated(sessions):
    with sessions.begin() as db:
        db.add_all(WeeklyTodo(date=DAY, text=f"待办 {i}") for i in range(65))

    def respond(messages):
        assert len(json.loads(messages[-1]["content"])["candidates"]) == 60
        return {"matches": []}

    with _provider(respond) as client:
        pages = query_todos(sessions, AI, client, "有冷气吗？", TodoQuery(keywords=["冷气"]), ())
    assert "原范围内共 65 项，复查了最近 60 项" in pages[0]
