"""Shared test fixtures. Every test gets its own temporary database, a fake AI model,
a fake browser launcher and a recording notifier, so tests never touch the real system."""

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


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def client(
    settings: Settings, fake_provider: FakeProvider, browser: FakeBrowser, notifier: RecordingNotifier
) -> Iterator[TestClient]:
    app = create_app(settings, ai_provider=fake_provider, open_url=browser, notifier=notifier)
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
