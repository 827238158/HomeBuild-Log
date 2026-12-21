import datetime as dt
import sqlite3
from contextlib import closing

from app import weekly_todo_push as push


def test_beijing_slots_wrap_to_next_day():
    date = dt.date(2026, 12, 21)
    morning, night = [
        dt.datetime.combine(date, slot, push.BEIJING) for slot in push.SEND_TIMES
    ]
    assert (morning.hour, morning.minute) == (9, 30)
    assert (night.hour, night.minute) == (19, 30)
    noon = dt.datetime.combine(date, dt.time(13), push.BEIJING)
    assert push.next_slot(noon.astimezone(dt.UTC)) == night
    assert push.next_slot(night) == morning + dt.timedelta(days=1)


def test_completed_list_uses_beijing_monday_and_only_current_state(tmp_path):
    database = tmp_path / "weekly.sqlite3"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute(
            "CREATE TABLE weekly_todos "
            "(id TEXT, date TEXT, text TEXT, done INT, created_at TEXT, completed_at TEXT)"
        )
        db.executemany(
            "INSERT INTO weekly_todos VALUES (?, ?, ?, ?, '', ?)",
            [
                ("one", "2026-12-20", "约师傅\n上门", 0, None),
                ("two", "2026-12-21", "问送货", 0, None),
                ("three", "2026-12-19", "验收", 1, "2026-12-20 16:00:00.000000"),
                ("four", "2026-12-21", "前一周完成", 1, "2026-12-20 15:59:59.999999"),
                ("five", "2026-12-21", "历史完成时间未知", 1, None),
                ("six", "2026-12-21", "完成时间在未来", 1, "2026-12-22 16:00:00.000000"),
            ],
        )
    now = dt.datetime(2026, 12, 21, 12, 50, tzinfo=push.BEIJING)
    pending, completed = push.read_lists(database, now)
    assert pending == ["• 【逾期 12-20】约师傅 上门", "• 【今天 12-21】问送货"]
    assert completed == ["• ✓ 12-21　验收"]


def test_pages_are_bounded_and_preserve_each_item():
    pending = [f"• {index} " + "🙂" * 500 for index in range(10)]
    pages = push.render_pages(pending, ["• 已完成"], dt.datetime.now(push.BEIJING))
    assert len(pages) > 1
    assert all(len(page.encode()) <= push.MAX_BYTES for page in pages)
    assert sum(line.startswith("• ") for page in pages for line in page.splitlines()) == 11
    assert "未解决待办" in pages[0] and "本周已解决" in pages[-1]


def test_heading_displays_beijing_week_range_across_new_year():
    now = dt.datetime(2026, 12, 31, 11, 30, tzinfo=dt.UTC)
    message, = push.render_pages([], [], now)
    assert message.splitlines()[0] == "装修周待办 · 本周 12-28 至 01-03"


def test_claim_once_and_send_without_reply_ids(tmp_path, monkeypatch):
    slot = dt.datetime(2026, 12, 21, 17, tzinfo=push.BEIJING)
    path = tmp_path / "sends.sqlite3"
    assert push.claim_slot(path, slot)
    assert not push.claim_slot(path, slot)
    assert push.claim_slot(path, push.next_slot(slot))
    sent = []

    def fake_post(path, payload, stage, headers=None):
        if path == "/app/getAppAccessToken":
            return {"access_token": "test"}
        sent.append((path, payload, headers))
        return {"id": "ok"}

    monkeypatch.setattr(push, "post", fake_post)
    push.send(["清单"], {"appId": "1000", "appSecret": "placeholder", "recipient": "test"})
    assert sent == [
        ("/v2/users/test/messages", {"content": "清单", "msg_type": 0},
         {"Authorization": "QQBot test", "X-Union-Appid": "1000"}),
    ]
