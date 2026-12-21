from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models import WeeklyTodo
from tests.test_pitfalls import _client

URL = "/api/v1/weekly-todos"


def test_weekly_todos_edit_move_and_conflict():
    client = _client()
    week = f"{URL}?start=2026-12-28"
    first = client.post(URL, json={"date": "2026-12-28", "text": "  联系木工 "})
    assert first.status_code == 201
    row = first.json()
    assert row["text"] == "联系木工" and not row["done"]
    last = client.post(URL, json={"date": "2027-01-03", "text": "复尺"}).json()
    assert client.get(week).json() == [row, last]
    route = f"{URL}/{row['id']}"
    completed = client.patch(route, json={"version": 1, "done": True}).json()
    recorded = completed["completed_at"]
    assert completed == {**row, "version": 2, "done": True, "completed_at": recorded}
    assert datetime.fromisoformat(recorded).tzinfo is not None
    assert client.patch(route, json={"version": 1, "done": False}).status_code == 409
    assert client.delete(f"{route}?version=1").status_code == 409
    edit = {"version": 2, "done": False, "text": "约木工", "date": "2027-01-04"}
    moved = client.patch(route, json=edit).json()
    assert moved == {**row, **edit, "version": 3}
    assert client.get(week).json() == [last]
    assert client.get(f"{URL}?start=2027-01-04").json() == [moved]
    assert client.get("/api/v1/records").json() == []
    assert client.delete(f"{route}?version=3").status_code == 204
    assert client.patch(route, json=edit).status_code == 404


def test_weekly_todos_validation_and_auth():
    client = _client()
    body = {"date": "2026-12-21", "text": "确认送货"}
    row = client.post(URL, json=body).json()
    for invalid in ({"text": "  "}, {"text": "字" * 501}, {"date": "2026-02-30"}):
        assert client.post(URL, json={**body, **invalid}).status_code == 422
    for invalid in ({}, {"text": None}, {"done": None}, {"date": None}, {"done": "false"}):
        response = client.patch(f"{URL}/{row['id']}", json={"version": 1, **invalid})
        assert response.status_code == 422
    client.headers.clear()
    assert client.get(f"{URL}?start=2026-12-21").status_code == 401
    assert client.post(URL, json=body).status_code == 401


def test_weekly_todo_completion_timestamp_changes_only_on_state_transition():
    client = _client()
    row = client.post(URL, json={"date": "2026-12-21", "text": "确认送货"}).json()
    route = f"{URL}/{row['id']}"

    def completed_at():
        with Session(client.app.state.engine) as db:
            return db.get(WeeklyTodo, row["id"]).completed_at

    assert completed_at() is None
    before = datetime.now(UTC)
    assert client.patch(route, json={"version": 1, "done": True}).status_code == 200
    first = completed_at()
    assert before <= first <= datetime.now(UTC)
    assert client.patch(route, json={"version": 1, "done": False}).status_code == 409
    assert client.patch(route, json={"version": 2, "done": True}).status_code == 200
    assert client.patch(route, json={"version": 3, "text": "更正送货日期"}).status_code == 200
    assert completed_at() == first
    assert client.patch(route, json={"version": 4, "done": False}).status_code == 200
    assert completed_at() is None
    assert client.patch(route, json={"version": 5, "done": True}).status_code == 200
    assert completed_at() >= first


def test_legacy_done_todo_does_not_gain_an_invented_completion_timestamp():
    client = _client()
    row = client.post(URL, json={"date": "2026-12-21", "text": "已处理事项"}).json()
    with Session(client.app.state.engine) as db, db.begin():
        db.get(WeeklyTodo, row["id"]).done = True
    response = client.patch(f"{URL}/{row['id']}", json={"version": 1, "done": True})
    assert response.status_code == 200
    assert response.json()["completed_at"] is None
    with Session(client.app.state.engine) as db:
        assert db.get(WeeklyTodo, row["id"]).completed_at is None

    route = f"{URL}/{row['id']}"
    correction = {"version": 2, "completed_date": "2026-12-20"}
    response = client.patch(route, json=correction)
    assert response.status_code == 200
    corrected = response.json()
    assert corrected["done"] and corrected["date"] == row["date"]
    timestamp = datetime.fromisoformat(corrected["completed_at"])
    assert timestamp == datetime(2026, 12, 19, 16, tzinfo=UTC)
    assert client.get(f"{URL}?start=2026-12-21").json() == [corrected]
    assert client.patch(route, json=correction).status_code == 409
    future = {"version": 3, "completed_date": "9999-12-31"}
    assert client.patch(route, json=future).status_code == 422
    assert client.patch(route, json={"version": 3, "done": False}).json()["completed_at"] is None
    assert client.patch(route, json={**correction, "version": 4}).status_code == 422
