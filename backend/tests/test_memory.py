"""Long-term memory: remember/forget by chat (with approval), the Memory API, search,
and what is given to the AI (never sensitive memories)."""

from fastapi.testclient import TestClient

from app.modules.memory import service as memory_service
from tests.test_voice_commands import Chat


def add(client: TestClient, content: str, **extra) -> dict:
    response = client.post("/api/memories", json={"content": content, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def test_remember_needs_approval_then_saves(client: TestClient) -> None:
    chat = Chat(client)
    card = chat.say("yaad rakhna ke ammi ka birthday 5 march ko hai")
    assert card["action"]["kind"] == "save_memory"
    assert card["action"]["status"] == "awaiting"
    assert client.get("/api/memories").json() == []  # nothing saved before "haan"

    done = chat.say("haan")
    assert done["action"]["status"] == "done"
    memories = client.get("/api/memories").json()
    assert len(memories) == 1
    assert "ammi ka birthday 5 march" in memories[0]["content"]
    assert memories[0]["sensitive"] is False


def test_remember_denied_saves_nothing(client: TestClient) -> None:
    chat = Chat(client)
    chat.say("yaad rakhna ke mujhe chai pasand hai")
    chat.say("nahi")
    assert client.get("/api/memories").json() == []


def test_sensitive_memory_is_flagged(client: TestClient) -> None:
    chat = Chat(client)
    card = chat.say("mera password 1234 yaad rakhna")
    assert "🔒" in card["content"]
    chat.say("haan")
    [memory] = client.get("/api/memories").json()
    assert memory["sensitive"] is True


def test_forget_by_chat(client: TestClient) -> None:
    add(client, "Mujhe chai pasand hai", category="preference")
    add(client, "Ali mera dost hai", category="people")
    chat = Chat(client)
    card = chat.say("chai wali baat bhool jao")
    assert card["action"]["kind"] == "forget_memory"
    assert "chai" in card["content"]
    chat.say("haan")
    assert [m["content"] for m in client.get("/api/memories").json()] == ["Ali mera dost hai"]


def test_list_memories_by_chat(client: TestClient) -> None:
    add(client, "Mujhe chai pasand hai")
    reply = Chat(client).say("tumhe mere baare mein kya yaad hai")
    assert "Mujhe chai pasand hai" in reply["content"]


def test_memory_api_crud_search_and_export(client: TestClient) -> None:
    tea = add(client, "Mujhe chai bina cheeni pasand hai", category="preference")
    add(client, "Research paper ki deadline 20 December", category="project")

    assert [m["content"] for m in client.get("/api/memories", params={"q": "chai"}).json()] == [tea["content"]]
    assert len(client.get("/api/memories", params={"category": "project"}).json()) == 1

    edited = client.patch(f"/api/memories/{tea['id']}", json={"content": "Mujhe green tea pasand hai"}).json()
    assert edited["content"] == "Mujhe green tea pasand hai"
    # The search index follows edits.
    assert client.get("/api/memories", params={"q": "chai"}).json() == []
    assert len(client.get("/api/memories", params={"q": "green"}).json()) == 1

    export = client.get("/api/memories/export")
    assert "attachment" in export.headers["content-disposition"]
    assert len(export.json()) == 2

    assert client.delete(f"/api/memories/{tea['id']}").status_code == 204
    assert client.get("/api/memories", params={"q": "green"}).json() == []
    assert client.post("/api/memories", json={"content": "x", "category": "nonsense"}).status_code == 422


def test_relevant_for_prompt_never_includes_sensitive(client: TestClient) -> None:
    add(client, "Mujhe chai pasand hai")
    add(client, "Bank account number 12345", sensitive=True)
    with client.app.state.session_factory() as db:
        chosen = memory_service.relevant_for_prompt(db, "chai aur bank account")
    assert "Mujhe chai pasand hai" in chosen
    assert all("12345" not in item for item in chosen)


def test_memories_reach_the_ai_prompt(client: TestClient, fake_provider) -> None:
    add(client, "Mera naam Ahmed hai")
    add(client, "Mera PIN 9999 hai")  # auto-detected as sensitive
    Chat(client).say("mera naam kya hai?")
    system = fake_provider.calls[-1][0].content
    assert "Mera naam Ahmed hai" in system
    assert "9999" not in system
