"""Shared test fixtures. Every test gets its own temporary database, a fake AI model,
a fake browser launcher, fake YouTube search, fake media keys and a recording notifier,
so tests never touch the real system."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.ai.fake import FakeProvider
from app.core.config import Settings
from app.core.security import CLIENT_HEADER
from app.main import create_app
from app.modules.notifications.desktop import RecordingNotifier


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # ignore the developer's real .env
        environment="test",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        frontend_dist=tmp_path / "no-frontend-build",
        allowed_hosts=["testserver"],
        scheduler_enabled=False,  # tests drive the scheduler explicitly
        desktop_notifications=False,
    )


@pytest.fixture
def fake_provider() -> FakeProvider:
    return FakeProvider()


class FakeBrowser:
    def __init__(self) -> None:
        self.opened: list[str] = []

    def __call__(self, url: str) -> bool:
        self.opened.append(url)
        return True


@pytest.fixture
def browser() -> FakeBrowser:
    return FakeBrowser()


FAKE_VIDEOS = [
    {"id": f"video{n:06d}", "title": f"Song number {n}", "channel": "Channel", "duration": 200 + n}
    for n in range(1, 6)
]


class FakeYoutube:
    def __init__(self) -> None:
        self.queries: list[tuple[str, int]] = []

    def __call__(self, query: str, limit: int) -> list[dict[str, Any]]:
        self.queries.append((query, limit))
        return FAKE_VIDEOS[:limit]


class FakeMediaKeys:
    def __init__(self) -> None:
        self.pressed: list[tuple[str, int]] = []

    def __call__(self, key: str, times: int) -> None:
        self.pressed.append((key, times))


@pytest.fixture
def youtube() -> FakeYoutube:
    return FakeYoutube()


@pytest.fixture
def media_keys() -> FakeMediaKeys:
    return FakeMediaKeys()


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def client(
    settings: Settings,
    fake_provider: FakeProvider,
    browser: FakeBrowser,
    notifier: RecordingNotifier,
    youtube: FakeYoutube,
    media_keys: FakeMediaKeys,
) -> Iterator[TestClient]:
    app = create_app(
        settings, ai_provider=fake_provider, open_url=browser, notifier=notifier,
        youtube_search=youtube, media_key=media_keys,
    )
    # Using the client as a context manager runs startup (migrations) and shutdown.
    with TestClient(app, headers={CLIENT_HEADER: "test"}) as test_client:
        yield test_client


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    """Turn an SSE response body into [(event, data), ...]."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        events.append((fields["event"], json.loads(fields["data"])))
    return events
