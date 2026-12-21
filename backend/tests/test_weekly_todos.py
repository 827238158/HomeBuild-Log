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
    assert completed == {**row, "version": 2, "done": True}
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
