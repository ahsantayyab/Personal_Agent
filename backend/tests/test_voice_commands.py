"""Hands-free commands: YouTube list → "teesra wala", volume, "haan"/"nahi" for approval cards,
and the cloud model's understanding (validated by code)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.ai.cloud import FallbackProvider
from app.ai.fake import FakeProvider
from app.ai.provider import AIUnavailableError
from app.assistant.understand import intent_from_json
from app.main import create_app
from app.core.security import CLIENT_HEADER
from tests.conftest import FAKE_VIDEOS, parse_sse


class Chat:
    """One conversation, like a voice session."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.id = client.post("/api/chat/conversations").json()["id"]

    def say(self, text: str) -> dict:
        events = parse_sse(
            self.client.post(
                f"/api/chat/conversations/{self.id}/messages", json={"content": text}
            ).text
        )
        assert events[-1][0] == "done", events
        return events[-1][1]["message"]


def test_search_lists_videos_then_play_third(client: TestClient, browser, youtube) -> None:
    chat = Chat(client)
    listing = chat.say("youtube pe atif aslam ke songs search karo")

    assert listing["action"]["kind"] == "youtube_results"
    assert youtube.queries == [("atif aslam songs", 5)]
    assert "3. **Song number 3**" in listing["content"]
    assert browser.opened == []  # a list only; nothing opened

    played = chat.say("teesra wala chala do")
    assert played["action"]["kind"] == "youtube_play"
    assert browser.opened == [f"https://www.youtube.com/watch?v={FAKE_VIDEOS[2]['id']}"]
    assert "Song number 3" in played["content"]


def test_play_result_out_of_range(client: TestClient, browser) -> None:
    chat = Chat(client)
    chat.say("youtube pe naat search karo")
    reply = chat.say("9 number chalao")
    assert browser.opened == []
    assert reply["action"] is None


@pytest.mark.parametrize(
    ("text", "pressed"),
    [
        ("awaz kam karo", [("volume_down", 5)]),
        ("volume thora zyada karo", [("volume_up", 5)]),
        ("volume 40 kar do", [("volume_down", 50), ("volume_up", 20)]),
        ("pause karo", [("play_pause", 1)]),
        ("agla song", [("next", 1)]),
    ],
)
def test_media_commands_run_directly(client: TestClient, media_keys, text, pressed) -> None:
    message = Chat(client).say(text)
    assert message["action"]["kind"] == "media"
    assert message["action"]["status"] == "done"
    assert media_keys.pressed == pressed


def test_haan_approves_the_waiting_card(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.json_reply = {"title": "Gym"}
    chat = Chat(client)
    card = chat.say("kal sham 6 baje gym jana hai")["action"]
    assert card["status"] == "awaiting"
    assert client.get("/api/tasks").json() == []

    reply = chat.say("haan kar do")

    assert reply["action"]["id"] == card["id"]
    assert reply["action"]["status"] == "done"
    assert [t["title"] for t in client.get("/api/tasks").json()] == ["Gym"]


def test_nahi_rejects_the_waiting_card(client: TestClient, browser) -> None:
    chat = Chat(client)
    card = chat.say("open gmail")["action"]
    reply = chat.say("nahi rehne do")
    assert reply["action"]["id"] == card["id"]
    assert reply["action"]["status"] == "rejected"
    assert browser.opened == []


def test_haan_without_a_card_is_just_chat(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.reply = "Ji, bataiye!"
    reply = Chat(client).say("haan")
    assert reply["action"] is None
    assert reply["content"] == "Ji, bataiye!"


# ---------- cloud understanding ----------

@pytest.fixture
def cloud_client(settings, browser, notifier, youtube, media_keys):
    cloud = FakeProvider()
    cloud.model = "big-cloud-model"
    local = FakeProvider()
    provider = FallbackProvider(cloud, local)
    app = create_app(
        settings, ai_provider=provider, open_url=browser, notifier=notifier,
        youtube_search=youtube, media_key=media_keys,
    )
    with TestClient(app, headers={CLIENT_HEADER: "test"}) as test_client:
        yield test_client, cloud, local


def test_cloud_model_understands_free_form_request(cloud_client, browser) -> None:
    client, cloud, _ = cloud_client
    cloud.json_reply = {"intent": "youtube_play", "query": "Coke Studio Pasoori"}
    message = Chat(client).say("woh coke studio wala pasoori laga do yaar")
    assert message["action"]["kind"] == "youtube_play"
    assert browser.opened == ["https://www.youtube.com/watch?v=video000001"]


def test_cloud_model_time_used_when_rules_find_none(cloud_client) -> None:
    client, cloud, _ = cloud_client
    tomorrow = datetime.now(ZoneInfo("Asia/Karachi")).date().toordinal() + 1
    day = datetime.fromordinal(tomorrow).strftime("%Y-%m-%d")
    cloud.json_reply = {"intent": "create_task", "title": "Ammi ko call", "when": f"{day}T20:30"}
    action = Chat(client).say("ammi ko call karna hai kal raat saarhe aath")["action"]
    assert action["kind"] == "create_task"
    assert action["payload"]["title"] == "Ammi ko call"
    local = datetime.fromisoformat(action["payload"]["scheduled_at"].replace("Z", "+00:00")).astimezone(
        ZoneInfo("Asia/Karachi")
    )
    assert (local.strftime("%Y-%m-%d %H:%M")) == f"{day} 20:30"


def test_rules_take_over_when_cloud_is_down(cloud_client, media_keys) -> None:
    client, cloud, local = cloud_client
    cloud.json_error = AIUnavailableError("offline")
    cloud.error = AIUnavailableError("offline")
    local.reply = "Local model here"
    chat = Chat(client)
    assert chat.say("how are you?")["content"] == "Local model here"
    local.json_reply = {"title": "Gym"}
    assert chat.say("kal 6 baje gym jana hai")["action"]["kind"] == "create_task"


@pytest.mark.parametrize(
    ("data", "kwargs"),
    [
        ({"intent": "confirm"}, {"has_pending": False, "results": None}),
        ({"intent": "play_result", "number": 4}, {"has_pending": False, "results": FAKE_VIDEOS[:3]}),
        ({"intent": "open_website", "site_name": "x", "site_url": "file:///C:/Windows"}, {"has_pending": False, "results": None}),
        ({"intent": "media", "command": "format_disk"}, {"has_pending": False, "results": None}),
        ({"intent": "run_shell", "query": "del *"}, {"has_pending": False, "results": None}),
    ],
)
def test_invalid_model_answers_are_rejected(data, kwargs) -> None:
    assert intent_from_json(data, **kwargs) is None


def test_model_time_in_the_past_is_ignored(cloud_client) -> None:
    client, cloud, _ = cloud_client
    cloud.json_reply = {"intent": "create_task", "title": "Old thing", "when": "2001-01-01T10:00"}
    action = Chat(client).say("old thing karna hai")["action"]
    assert action["payload"]["scheduled_at"] is None
