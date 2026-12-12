from fastapi.testclient import TestClient

from app.ai.fake import FakeProvider
from app.ai.provider import AIUnavailableError
from tests.conftest import parse_sse


def create_conversation(client: TestClient) -> int:
    response = client.post("/api/chat/conversations")
    assert response.status_code == 201
    return response.json()["id"]


def send(client: TestClient, conversation_id: int, content: str):
    return client.post(
        f"/api/chat/conversations/{conversation_id}/messages", json={"content": content}
    )


def test_create_and_list_conversations(client: TestClient) -> None:
    first = create_conversation(client)
    second = create_conversation(client)

    listed = client.get("/api/chat/conversations").json()

    assert {c["id"] for c in listed} == {first, second}
    assert listed[0]["title"] == "New conversation"


def test_send_message_streams_reply_and_saves_both_messages(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.reply = "Hello! I'm Alexa, nice to meet you."
    conversation_id = create_conversation(client)

    response = send(client, conversation_id, "  Hi Alexa, plan my study day  ")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names[0] == "user_message"
    assert names[-1] == "done"
    assert "".join(d["text"] for n, d in events if n == "token") == fake_provider.reply

    user_event = events[0][1]
    assert user_event["message"]["content"] == "Hi Alexa, plan my study day"  # trimmed
    assert user_event["conversation_title"] == "Hi Alexa, plan my study day"

    detail = client.get(f"/api/chat/conversations/{conversation_id}").json()
    assert [(m["role"], m["status"]) for m in detail["messages"]] == [
        ("user", "complete"),
        ("assistant", "complete"),
    ]
    assert detail["messages"][1]["content"] == fake_provider.reply
    assert detail["messages"][1]["model"] == "fake-model"
    assert detail["messages"][0]["created_at"].endswith("Z") or "+00:00" in detail["messages"][0]["created_at"]


def test_prompt_contains_system_prompt_and_history(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    conversation_id = create_conversation(client)
    send(client, conversation_id, "My name is Ahsan")
    send(client, conversation_id, "What is my name?")

    prompt = fake_provider.calls[-1]
    assert prompt[0].role == "system"
    assert "Alexa" in prompt[0].content
    assert [(m.role, m.content) for m in prompt[1:]] == [
        ("user", "My name is Ahsan"),
        ("assistant", fake_provider.reply),
        ("user", "What is my name?"),
    ]


def test_history_is_limited(client: TestClient, fake_provider: FakeProvider, settings) -> None:
    client.app.state.settings = settings.model_copy(update={"ai_history_messages": 2})
    conversation_id = create_conversation(client)
    for text in ["one", "two", "three"]:
        send(client, conversation_id, text)

    prompt = fake_provider.calls[-1]
    # system + 2 history messages + the new message
    assert len(prompt) == 4
    assert prompt[-1].content == "three"


def test_model_unavailable_sends_error_event(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.error = AIUnavailableError("Can't reach Ollama.")
    conversation_id = create_conversation(client)

    events = parse_sse(send(client, conversation_id, "hello").text)

    assert events[-1][0] == "error"
    assert events[-1][1]["error"] == "Can't reach Ollama."
    messages = client.get(f"/api/chat/conversations/{conversation_id}").json()["messages"]
    assert [(m["role"], m["status"]) for m in messages] == [("user", "complete"), ("assistant", "error")]


def test_failed_replies_are_not_sent_back_to_the_model(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    conversation_id = create_conversation(client)
    fake_provider.error = AIUnavailableError("down")
    fake_provider.fail_after_chunks = 1  # sends one chunk, then fails
    send(client, conversation_id, "first")

    fake_provider.error = None
    fake_provider.fail_after_chunks = None
    send(client, conversation_id, "second")

    roles = [m.role for m in fake_provider.calls[-1]]
    assert roles == ["system", "user", "user"]


def test_message_validation(client: TestClient) -> None:
    conversation_id = create_conversation(client)
    assert send(client, conversation_id, "   ").status_code == 422
    assert send(client, conversation_id, "x" * 8001).status_code == 422


def test_unknown_conversation_returns_404(client: TestClient) -> None:
    assert client.get("/api/chat/conversations/999").status_code == 404
    assert send(client, 999, "hello").status_code == 404
    assert client.delete("/api/chat/conversations/999").status_code == 404


def test_delete_conversation_removes_messages(client: TestClient) -> None:
    conversation_id = create_conversation(client)
    send(client, conversation_id, "hello")

    assert client.delete(f"/api/chat/conversations/{conversation_id}").status_code == 204
    assert client.get(f"/api/chat/conversations/{conversation_id}").status_code == 404

    from sqlalchemy import text

    with client.app.state.engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM messages")).scalar() == 0


def test_long_first_message_gets_short_title(client: TestClient) -> None:
    conversation_id = create_conversation(client)
    events = parse_sse(send(client, conversation_id, "word " * 50).text)
    title = events[0][1]["conversation_title"]
    assert len(title) <= 60
    assert title.endswith("…")


def test_ai_status(client: TestClient) -> None:
    body = client.get("/api/ai/status").json()
    assert body == {
        "provider": "fake",
        "model": "fake-model",
        "available": True,
        "model_installed": True,
        "installed_models": ["fake-model"],
        "error": None,
    }
