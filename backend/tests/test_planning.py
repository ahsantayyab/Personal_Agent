"""Day planning (deterministic planner + approval), preferences, rescheduling, quiet hours,
the evening planning prompt, backups and task history."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.planning.planner import PlanTask, build_plan, hhmm, to_minutes
from app.modules.tasks.models import Reminder
from app.scheduler.backup import backup_database
from app.scheduler.worker import in_quiet_hours, maybe_backup, maybe_planning_prompt, process_due_reminders
from tests.test_voice_commands import Chat

KARACHI = ZoneInfo("Asia/Karachi")


# ---------- planner (pure) ----------

def test_fixed_tasks_stay_and_flexible_fill_gaps_by_priority() -> None:
    tasks = [
        PlanTask(1, "Low thing", "low", 30),
        PlanTask(2, "Meeting", "normal", 60, fixed_start=to_minutes("10:00")),
        PlanTask(3, "Urgent report", "high", 50),
        PlanTask(4, "Normal thing", "normal", None),
    ]
    items, unplaced = build_plan(tasks, day_start=to_minutes("09:00"), day_end=to_minutes("22:00"), break_minutes=10)
    plan = [(i.title, hhmm(i.start), hhmm(i.end)) for i in items]
    assert plan == [
        ("Urgent report", "09:00", "09:50"),
        ("Meeting", "10:00", "11:00"),
        ("Normal thing", "11:10", "11:40"),  # default 30 min
        ("Low thing", "11:50", "12:20"),
    ]
    assert unplaced == []


def test_tasks_that_do_not_fit_are_reported() -> None:
    tasks = [PlanTask(1, "Long", "normal", 120), PlanTask(2, "Too long", "normal", 120)]
    items, unplaced = build_plan(tasks, day_start=to_minutes("20:00"), day_end=to_minutes("22:30"))
    assert [i.title for i in items] == ["Long"]
    assert [t.title for t in unplaced] == ["Too long"]


def test_not_before_pushes_start() -> None:
    items, _ = build_plan([PlanTask(1, "A")], day_start=to_minutes("09:00"), day_end=to_minutes("22:00"),
                          not_before=to_minutes("15:05"))
    assert hhmm(items[0].start) == "15:05"


@pytest.mark.parametrize(
    ("now", "quiet"),
    [("23:45", True), ("03:00", True), ("06:59", True), ("07:00", False), ("12:00", False), ("23:29", False)],
)
def test_quiet_hours_across_midnight(now: str, quiet: bool) -> None:
    assert in_quiet_hours(to_minutes(now), "23:30", "07:00") is quiet


# ---------- preferences ----------

def test_preferences_defaults_and_update(client: TestClient) -> None:
    prefs = client.get("/api/preferences").json()
    assert prefs["day_start"] == "09:00" and prefs["quiet_enabled"] is True
    updated = client.patch("/api/preferences", json={"day_start": "07:30", "break_minutes": 15}).json()
    assert updated["day_start"] == "07:30" and updated["break_minutes"] == 15
    assert client.get("/api/preferences").json()["day_start"] == "07:30"
    assert client.patch("/api/preferences", json={"day_start": "25:00"}).status_code == 422


# ---------- plan by chat / API ----------

def tomorrow_local() -> date:
    return datetime.now(KARACHI).date() + timedelta(days=1)


def test_plan_tomorrow_needs_approval_then_schedules(client: TestClient) -> None:
    client.post("/api/tasks", json={"title": "Research paper", "duration_minutes": 120, "priority": "high"})
    client.post("/api/tasks", json={"title": "Gym", "duration_minutes": 60})
    day = tomorrow_local()
    meeting_at = datetime.combine(day, datetime.min.time(), KARACHI).replace(hour=10)
    client.post("/api/tasks", json={"title": "Meeting", "scheduled_at": meeting_at.isoformat(), "duration_minutes": 30})

    chat = Chat(client)
    card = chat.say("kal ka plan banao subah 8 baje se")
    assert card["action"]["kind"] == "apply_plan"
    assert "08:00–10:00 Research paper" in card["content"]
    assert "10:10–10:40 Meeting" not in card["content"]  # the meeting keeps its own time
    assert "10:00–10:30 Meeting (pehle se fixed)" in card["content"]
    # Nothing changes before approval.
    assert all(t["scheduled_at"] is None for t in client.get("/api/tasks").json() if t["title"] != "Meeting")

    chat.say("haan")
    tasks = {t["title"]: t for t in client.get("/api/tasks").json()}
    research = datetime.fromisoformat(tasks["Research paper"]["scheduled_at"]).astimezone(KARACHI)
    assert (research.date(), research.strftime("%H:%M")) == (day, "08:00")
    gym = datetime.fromisoformat(tasks["Gym"]["scheduled_at"]).astimezone(KARACHI)
    assert gym.strftime("%H:%M") == "10:40"
    assert tasks["Gym"]["next_reminder_at"] is not None  # reminders come with the plan
    [plan] = client.get("/api/plans", params={"day": day.isoformat()}).json()
    assert plan["status"] == "approved"


def test_new_plan_warns_and_replaces_approved_one(client: TestClient) -> None:
    client.post("/api/tasks", json={"title": "Read book"})
    chat = Chat(client)
    chat.say("kal ka plan banao")
    chat.say("haan")
    client.post("/api/tasks", json={"title": "Write notes"})
    card = chat.say("kal ka plan banao")
    assert "⚠️" in card["content"]
    chat.say("haan")
    statuses = sorted(p["status"] for p in client.get("/api/plans", params={"day": tomorrow_local().isoformat()}).json())
    assert statuses == ["approved", "replaced"]


def test_plan_with_no_tasks(client: TestClient) -> None:
    reply = Chat(client).say("kal ka plan banao")
    assert reply["action"] is None
    assert "koi kaam nahi" in reply["content"]


def test_propose_api_without_tasks_has_no_card(client: TestClient) -> None:
    body = client.post("/api/plans/propose", json={"date": tomorrow_local().isoformat()}).json()
    assert body["action"] is None and body["plan"]["items"] == []
    assert client.get("/api/actions").json() == []


def test_propose_api_returns_card(client: TestClient) -> None:
    client.post("/api/tasks", json={"title": "Email Ali"})
    body = client.post("/api/plans/propose", json={"date": tomorrow_local().isoformat(), "start": "09:30"}).json()
    assert body["action"]["status"] == "awaiting"
    assert body["plan"]["items"][0]["start"] == "09:30"
    assert "Email Ali" in body["text"]


# ---------- reschedule via the cloud model ----------

def test_cloud_reschedule_needs_approval(cloud_client) -> None:
    client, cloud, _ = cloud_client
    task = client.post("/api/tasks", json={"title": "Research paper"}).json()
    when = datetime.combine(tomorrow_local(), datetime.min.time()).replace(hour=15).isoformat()
    cloud.json_reply = {"intent": "reschedule_task", "task_title": "research paper", "when": when}
    chat = Chat(client)
    card = chat.say("research paper wala kaam kal 3 baje kar do")
    assert card["action"]["kind"] == "reschedule_task"
    assert client.get(f"/api/tasks/{task['id']}").json()["scheduled_at"] is None
    cloud.json_reply = {"intent": "confirm"}
    chat.say("haan")
    moved = datetime.fromisoformat(client.get(f"/api/tasks/{task['id']}").json()["scheduled_at"]).astimezone(KARACHI)
    assert moved.strftime("%H:%M") == "15:00"
    kinds = [e["kind"] for e in client.get(f"/api/tasks/{task['id']}/events").json()]
    assert kinds == ["created", "rescheduled"]


# ---------- tasks: priority, category, history ----------

def test_task_priority_category_filters_and_history(client: TestClient) -> None:
    a = client.post("/api/tasks", json={"title": "Thesis", "priority": "high", "category": "study"}).json()
    client.post("/api/tasks", json={"title": "Groceries", "category": "home"})
    assert a["priority"] == "high" and a["category"] == "study"
    assert [t["title"] for t in client.get("/api/tasks", params={"priority": "high"}).json()] == ["Thesis"]
    assert [t["title"] for t in client.get("/api/tasks", params={"category": "home"}).json()] == ["Groceries"]
    assert [t["title"] for t in client.get("/api/tasks", params={"q": "thes"}).json()] == ["Thesis"]
    assert client.post("/api/tasks", json={"title": "x", "priority": "urgent!!"}).status_code == 422

    client.patch(f"/api/tasks/{a['id']}", json={"title": "Thesis chapter 2"})
    client.post(f"/api/tasks/{a['id']}/complete")
    client.post(f"/api/tasks/{a['id']}/reopen")
    kinds = [e["kind"] for e in client.get(f"/api/tasks/{a['id']}/events").json()]
    assert kinds == ["created", "edited", "done", "reopened"]


# ---------- scheduler extras ----------

def test_follow_up_waits_until_quiet_hours_end(client: TestClient) -> None:
    task = client.post("/api/tasks", json={"title": "Late work"}).json()
    night = datetime(2030, 1, 10, 0, 30, tzinfo=KARACHI)  # inside 23:30–07:00
    with client.app.state.session_factory() as db:
        db.add(Reminder(task_id=task["id"], remind_at=night.astimezone(UTC) - timedelta(minutes=1), kind="follow_up"))
        db.commit()
        sent = process_due_reminders(db, client.app.state.settings, client.app.state.notifier, night.astimezone(UTC))
        assert sent == []
        reminder = db.scalars(select(Reminder).where(Reminder.task_id == task["id"])).one()
        assert reminder.status == "scheduled"
        assert reminder.remind_at.replace(tzinfo=UTC).astimezone(KARACHI) == datetime(2030, 1, 10, 7, 0, tzinfo=KARACHI)


def test_planning_prompt_once_a_day(client: TestClient, notifier) -> None:
    settings, app_notifier = client.app.state.settings, client.app.state.notifier
    evening = datetime(2030, 1, 10, 21, 40, tzinfo=KARACHI).astimezone(UTC)
    with client.app.state.session_factory() as db:
        assert maybe_planning_prompt(db, settings, app_notifier, datetime(2030, 1, 10, 15, 0, tzinfo=KARACHI)) is None
        first = maybe_planning_prompt(db, settings, app_notifier, evening)
        assert first is not None and first.kind == "planning"
        assert maybe_planning_prompt(db, settings, app_notifier, evening + timedelta(minutes=20)) is None
    client.patch("/api/preferences", json={"planning_enabled": False})
    with client.app.state.session_factory() as db:
        assert maybe_planning_prompt(db, settings, app_notifier, evening + timedelta(days=1)) is None


def test_backup_daily_and_pruned(client: TestClient, tmp_path) -> None:
    settings = client.app.state.settings.model_copy(update={"backup_dir": tmp_path / "backups", "backup_keep": 2})
    now = datetime(2030, 1, 10, 12, 0, tzinfo=UTC)
    with client.app.state.session_factory() as db:
        assert maybe_backup(db, settings, now) is True
        assert maybe_backup(db, settings, now + timedelta(hours=1)) is False  # once a day
    for day in range(1, 4):
        backup_database(settings.database_url, settings.backup_dir, now + timedelta(days=day), keep=2)
    copies = sorted(p.name for p in settings.backup_dir.iterdir())
    assert copies == ["alexa-20300112-120000.db", "alexa-20300113-120000.db"]


# ---------- "kal gym jana hai" (no time) ----------

def test_cloud_midnight_for_date_only_becomes_movable_placeholder(cloud_client) -> None:
    client, cloud, _ = cloud_client
    day = tomorrow_local()
    cloud.json_reply = {"intent": "create_task", "title": "Gym jana", "when": f"{day.isoformat()}T00:00:00",
                        "duration": 60}
    chat = Chat(client)
    card = chat.say("kal gym bhi jana hai 1 ghanta")
    assert "9:00 AM" in card["content"] and "12:00 AM" not in card["content"]
    cloud.json_reply = {"intent": "confirm"}
    chat.say("haan")
    [task] = client.get("/api/tasks").json()
    assert task["time_flexible"] is True

    # The day planner moves it (it was only a placeholder) and then the time is fixed.
    body = client.post("/api/plans/propose", json={"date": day.isoformat(), "start": "07:00"}).json()
    assert body["plan"]["items"][0] == {"task_id": task["id"], "title": "Gym jana", "start": "07:00",
                                        "end": "08:00", "fixed": False}
    client.post(f"/api/actions/{body['action']['id']}/approve", json={})
    moved = client.get(f"/api/tasks/{task['id']}").json()
    assert moved["time_flexible"] is False
    assert datetime.fromisoformat(moved["scheduled_at"]).astimezone(KARACHI).strftime("%H:%M") == "07:00"


def test_time_chosen_in_card_is_not_flexible(client: TestClient) -> None:
    chat = Chat(client)
    card = chat.say("kal gym jana hai")
    when = datetime.combine(tomorrow_local(), datetime.min.time(), KARACHI).replace(hour=18)
    client.post(f"/api/actions/{card['action']['id']}/approve", json={"edits": {"scheduled_at": when.isoformat()}})
    [task] = client.get("/api/tasks").json()
    assert task["time_flexible"] is False


def test_reschedule_by_rules_without_cloud(client: TestClient) -> None:
    task = client.post("/api/tasks", json={"title": "Research paper likhna"}).json()
    chat = Chat(client)
    card = chat.say("research paper wala kaam kal 4 baje kar do")
    assert card["action"]["kind"] == "reschedule_task"
    chat.say("haan")
    moved = datetime.fromisoformat(client.get(f"/api/tasks/{task['id']}").json()["scheduled_at"]).astimezone(KARACHI)
    assert (moved.date(), moved.strftime("%H:%M")) == (tomorrow_local(), "16:00")
