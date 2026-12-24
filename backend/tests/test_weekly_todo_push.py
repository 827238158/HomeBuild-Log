import datetime as dt
import sqlite3
from contextlib import closing

from app import weekly_todo_push as push
from app.qq_bot_client import send_messages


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


def test_push_uses_beijing_plan_week_and_completion_day(tmp_path):
    database = tmp_path / "weekly.sqlite3"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute(
            "CREATE TABLE weekly_todos "
            "(id TEXT, date TEXT, text TEXT, done INT, created_at TEXT, completed_at TEXT)"
        )
        db.executemany(
            "INSERT INTO weekly_todos VALUES (?, ?, ?, ?, '', ?)",
            [
                ("prior_week", "2026-12-20", "上周未办", 0, None),
                ("monday", "2026-12-21", "约师傅\n上门", 0, None),
                ("today", "2026-12-24", "问送货", 0, None),
                ("sunday", "2026-12-27", "清点材料", 0, None),
                ("next_week", "2026-12-28", "下周待办", 0, None),
                ("midnight", "2026-12-19", "验收", 1, "2026-12-23 16:00:00.000000"),
                ("latest", "2026-12-29", "核对\n数量", 1, "2026-12-24 04:50:00.000000"),
                ("yesterday", "2026-12-24", "昨天完成", 1, "2026-12-23 15:59:59.999999"),
                ("unknown", "2026-12-24", "历史完成时间未知", 1, None),
                ("future", "2026-12-24", "完成时间在未来", 1, "2026-12-24 04:50:00.000001"),
            ],
        )
    now = dt.datetime(2026, 12, 24, 4, 50, tzinfo=dt.UTC)
    pending, completed = push.read_lists(database, now)
    assert pending == [
        "• 【逾期 12-21】约师傅 上门", "• 【今天 12-24】问送货", "• 【12-27】清点材料",
    ]
    assert completed == ["• 核对 数量", "• 验收"]


def test_pages_are_bounded_and_preserve_each_item():
    pending = [f"• {index} " + "🙂" * 500 for index in range(10)]
    pages = push.render_pages(pending, ["• 已完成"], dt.datetime.now(push.BEIJING))
    assert len(pages) > 1
    assert all(len(page.encode()) <= push.MAX_BYTES for page in pages)
    assert sum(line.startswith("• ") for page in pages for line in page.splitlines()) == 11
    assert "本周未办" in pages[0] and "今日已办" in pages[-1]


def test_heading_displays_beijing_week_range_across_new_year():
    now = dt.datetime(2026, 12, 31, 11, 30, tzinfo=dt.UTC)
    message, = push.render_pages([], [], now)
    assert message.splitlines()[0] == "装修周待办 · 本周 12-28 至 01-03"


def test_send_without_reply_ids():
    sent = []

    def fake_post(path, payload, stage, headers=None):
        if path == "/app/getAppAccessToken":
            return {"access_token": "test"}
        sent.append((path, payload, headers))
        return {"id": "ok"}

    send_messages(["清单"], "1000", "placeholder", "private", "test", request=fake_post)
    assert sent == [
        ("/v2/users/test/messages", {"content": "清单", "msg_type": 0},
         {"Authorization": "QQBot test", "X-Union-Appid": "1000"}),
    ]
