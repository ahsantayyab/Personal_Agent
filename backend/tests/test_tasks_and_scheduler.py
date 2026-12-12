from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.tasks.models import Reminder
from app.scheduler.worker import process_due_reminders


def iso(value: datetime) -> str:
    return value.isoformat()


def create(client: TestClient, **body) -> dict:
    response = client.post("/api/tasks", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def no_quiet_hours(client: TestClient) -> None:
    assert client.patch("/api/preferences", json={"quiet_enabled": False}).status_code == 200


def run_scheduler(client: TestClient, now: datetime) -> list:
    with client.app.state.session_factory() as db:
        return process_due_reminders(db, client.app.state.settings, client.app.state.notifier, now)


def test_create_task_schedules_reminder(client: TestClient) -> None:
    when = datetime.now(UTC) + timedelta(hours=2)
    task = create(client, title="Research paper", scheduled_at=iso(when))

    assert task["status"] == "pending"
    assert datetime.fromisoformat(task["next_reminder_at"]) == when.replace(microsecond=when.microsecond)


def test_list_filters_by_date_range_in_any_timezone(client: TestClient) -> None:
    # 10:00 Karachi = 05:00 UTC
    create(client, title="Morning task", scheduled_at="2030-01-10T10:00:00+05:00")
    create(client, title="Next day", scheduled_at="2030-01-11T10:00:00+05:00")

    response = client.get(
        "/api/tasks", params={"start": "2030-01-10T00:00:00+05:00", "end": "2030-01-11T00:00:00+05:00"}
    )
    assert [t["title"] for t in response.json()] == ["Morning task"]
    assert response.json()[0]["scheduled_at"].startswith("2030-01-10T05:00:00")


def test_reminder_flow_start_then_follow_up(client: TestClient) -> None:
    no_quiet_hours(client)  # the test uses the real clock
    start = datetime.now(UTC) + timedelta(minutes=5)
    task = create(client, title="Deep learning study", scheduled_at=iso(start), duration_minutes=60)

    assert run_scheduler(client, start - timedelta(minutes=1)) == []  # not due yet

    sent = run_scheduler(client, start + timedelta(seconds=10))
    assert [(n.kind, n.title) for n in sent] == [("reminder", "Deep learning study")]
    assert client.app.state.notifier.delivered[0][0] == "Deep learning study"

    # Follow-up comes after the task's duration (60 min)
    assert run_scheduler(client, start + timedelta(minutes=30)) == []
    sent = run_scheduler(client, start + timedelta(minutes=61))
    assert [n.kind for n in sent] == ["follow_up"]
    assert "Did you finish" in sent[0].title

    unread = client.get("/api/notifications", params={"unread_only": True}).json()
    assert len(unread) == 2 and all(n["task_id"] == task["id"] for n in unread)


def test_completing_task_cancels_reminders_and_clears_notifications(client: TestClient) -> None:
    no_quiet_hours(client)  # the test uses the real clock
    start = datetime.now(UTC) + timedelta(minutes=5)
    task = create(client, title="Gym", scheduled_at=iso(start))
    run_scheduler(client, start + timedelta(seconds=1))  # sends reminder, schedules follow-up

    done = client.post(f"/api/tasks/{task['id']}/complete").json()

    assert done["status"] == "done" and done["next_reminder_at"] is None
    assert run_scheduler(client, start + timedelta(hours=2)) == []
    assert client.get("/api/notifications", params={"unread_only": True}).json() == []


def test_snooze_moves_reminder(client: TestClient) -> None:
    task = create(client, title="Call Ali", scheduled_at=iso(datetime.now(UTC) + timedelta(minutes=1)))

    snoozed = client.post(f"/api/tasks/{task['id']}/snooze", json={"minutes": 10}).json()

    next_at = datetime.fromisoformat(snoozed["next_reminder_at"])
    assert timedelta(minutes=9) < next_at - datetime.now(UTC) <= timedelta(minutes=10)


def test_missed_reminder_when_computer_was_off(client: TestClient) -> None:
    start = datetime.now(UTC) + timedelta(minutes=1)
    create(client, title="Submit form", scheduled_at=iso(start))

    sent = run_scheduler(client, start + timedelta(hours=5))

    assert [n.kind for n in sent] == ["missed"]
    with client.app.state.session_factory() as db:  # no follow-up for missed reminders
        assert db.scalars(select(Reminder).where(Reminder.status == "scheduled")).all() == []


def test_daily_task_repeats_after_completion(client: TestClient) -> None:
    start = datetime.now(UTC) + timedelta(minutes=30)
    task = create(client, title="Drink water", scheduled_at=iso(start), recurrence="daily")

    client.post(f"/api/tasks/{task['id']}/complete")

    pending = client.get("/api/tasks", params={"status": "pending"}).json()
    assert len(pending) == 1
    assert datetime.fromisoformat(pending[0]["scheduled_at"]) == start + timedelta(days=1)
    assert pending[0]["recurrence"] == "daily"


def test_reschedule_and_delete(client: TestClient) -> None:
    task = create(client, title="Exam prep", scheduled_at=iso(datetime.now(UTC) + timedelta(hours=1)))
    new_time = datetime.now(UTC) + timedelta(hours=3)

    updated = client.patch(f"/api/tasks/{task['id']}", json={"scheduled_at": iso(new_time)}).json()
    assert datetime.fromisoformat(updated["next_reminder_at"]) == new_time

    assert client.delete(f"/api/tasks/{task['id']}").status_code == 204
    assert client.get(f"/api/tasks/{task['id']}").status_code == 404


def test_task_validation(client: TestClient) -> None:
    assert client.post("/api/tasks", json={"title": "  "}).status_code == 422
    assert client.post("/api/tasks", json={"title": "x", "recurrence": "hourly"}).status_code == 422
