"""Chat → approval card → approve/reject → execute → verify."""

from datetime import datetime

from fastapi.testclient import TestClient

from app.ai.fake import FakeProvider
from app.ai.provider import AIUnavailableError
from tests.conftest import parse_sse


def say(client: TestClient, text: str) -> dict:
    conversation_id = client.post("/api/chat/conversations").json()["id"]
    events = parse_sse(
        client.post(
            f"/api/chat/conversations/{conversation_id}/messages", json={"content": text}
        ).text
    )
    assert events[-1][0] == "done", events
    return events[-1][1]["message"]


def test_task_request_creates_approval_card_not_a_task(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.json_reply = {"title": "Research paper"}

    message = say(client, "kal 10 baje research paper karna hai")

    action = message["action"]
    assert action["kind"] == "create_task"
    assert action["status"] == "awaiting"
    assert action["payload"]["title"] == "Research paper"
    assert action["payload"]["scheduled_at"] is not None
    assert "Kya mein ye task add kar doon?" in message["content"]
    assert fake_provider.calls == []  # no free-form LLM reply for actions
    assert client.get("/api/tasks").json() == []  # nothing happens before approval


def test_approve_creates_and_verifies_task(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.json_reply = {"title": "Call Ali"}
    action = say(client, "remind me to call Ali tomorrow at 5pm")["action"]

    approved = client.post(f"/api/actions/{action['id']}/approve", json={}).json()

    assert approved["status"] == "done"
    assert approved["verified"] is True
    assert "reminder set" in approved["verification_note"]
    tasks = client.get("/api/tasks").json()
    assert [t["title"] for t in tasks] == ["Call Ali"]
    assert tasks[0]["next_reminder_at"] is not None


def test_user_can_edit_before_approving(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.json_reply = {"title": "Gym"}
    action = say(client, "kal gym jana hai")["action"]
    assert action["payload"]["time_guessed"] is True

    approved = client.post(
        f"/api/actions/{action['id']}/approve",
        json={"edits": {"title": "Gym workout", "scheduled_at": "2030-05-01T18:30:00+05:00"}},
    ).json()

    assert approved["payload"]["title"] == "Gym workout"
    task = client.get("/api/tasks").json()[0]
    assert task["title"] == "Gym workout"
    assert datetime.fromisoformat(task["scheduled_at"]) == datetime.fromisoformat("2030-05-01T13:30:00+00:00")


def test_invalid_edit_is_rejected(client: TestClient) -> None:
    action = say(client, "kal gym jana hai")["action"]
    response = client.post(f"/api/actions/{action['id']}/approve", json={"edits": {"title": ""}})
    assert response.status_code == 422
    assert client.get(f"/api/actions/{action['id']}").json()["status"] == "awaiting"


def test_reject_does_nothing(client: TestClient) -> None:
    action = say(client, "kal 10 baje research paper karna hai")["action"]

    rejected = client.post(f"/api/actions/{action['id']}/reject").json()

    assert rejected["status"] == "rejected"
    assert client.get("/api/tasks").json() == []
    # A decided action cannot be approved afterwards
    assert client.post(f"/api/actions/{action['id']}/approve", json={}).status_code == 409


def test_action_cannot_run_twice(client: TestClient) -> None:
    action = say(client, "kal 10 baje research paper karna hai")["action"]
    assert client.post(f"/api/actions/{action['id']}/approve", json={}).status_code == 200
    assert client.post(f"/api/actions/{action['id']}/approve", json={}).status_code == 409
    assert len(client.get("/api/tasks").json()) == 1


def test_title_falls_back_when_model_is_down(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.json_error = AIUnavailableError("down")
    action = say(client, "remind me to call Ali tomorrow at 5pm")["action"]
    assert action["payload"]["title"] == "Call Ali"


def test_youtube_opens_only_after_approval(client: TestClient, fake_provider: FakeProvider, browser) -> None:
    fake_provider.json_reply = {"query": "lofi study music"}
    message = say(client, "youtube pe lofi study music chalao")
    action = message["action"]

    assert action["kind"] == "youtube_search"
    assert browser.opened == []

    approved = client.post(f"/api/actions/{action['id']}/approve", json={}).json()
    assert approved["status"] == "done" and approved["verified"] is True
    assert browser.opened == ["https://www.youtube.com/results?search_query=lofi+study+music"]


def test_open_website(client: TestClient, browser) -> None:
    action = say(client, "open gmail")["action"]
    assert action["kind"] == "open_url"
    client.post(f"/api/actions/{action['id']}/approve", json={})
    assert browser.opened == ["https://mail.google.com"]


def test_cannot_edit_url_to_non_web_scheme(client: TestClient, browser) -> None:
    action = say(client, "open gmail")["action"]
    response = client.post(
        f"/api/actions/{action['id']}/approve", json={"edits": {"url": "file:///C:/Windows/system32"}}
    )
    assert response.status_code == 422
    assert browser.opened == []


def test_list_tasks_answers_from_database(client: TestClient, fake_provider: FakeProvider) -> None:
    action = say(client, "remind me to call Ali tomorrow at 5pm")["action"]
    client.post(f"/api/actions/{action['id']}/approve", json={})

    message = say(client, "what are my tasks for tomorrow?")

    assert message["action"] is None
    assert "Call Ali" in message["content"]
    assert "5:00 PM" in message["content"]


def test_chat_prompt_includes_upcoming_tasks(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.json_reply = {"title": "Research paper"}
    action = say(client, "kal 10 baje research paper karna hai")["action"]
    client.post(f"/api/actions/{action['id']}/approve", json={})

    say(client, "How should I prepare for it?")

    system_prompt = fake_provider.calls[-1][0].content
    assert "Research paper" in system_prompt


def test_messages_keep_their_action_in_history(client: TestClient) -> None:
    conversation_id = client.post("/api/chat/conversations").json()["id"]
    client.post(
        f"/api/chat/conversations/{conversation_id}/messages", json={"content": "open gmail"}
    )
    detail = client.get(f"/api/chat/conversations/{conversation_id}").json()
    assert detail["messages"][1]["action"]["kind"] == "open_url"
