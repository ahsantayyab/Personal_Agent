from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import __version__
from app.db.session import get_db


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["version"] == __version__
    assert body["environment"] == "test"
    assert body["timezone"] == "Asia/Karachi"


def test_health_reports_database_failure(client: TestClient) -> None:
    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("database is unavailable"))

    client.app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        response = client.get("/api/health")
    finally:
        client.app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["database"] == "error"


def test_unknown_api_route_returns_404(client: TestClient) -> None:
    assert client.get("/api/does-not-exist").status_code == 404


def test_client_log_records_voice_events_safely(client, caplog) -> None:
    import logging

    with caplog.at_level(logging.INFO, logger="alexa.client"):
        response = client.post("/api/client-log", json={"event": "voice-error", "detail": "network <script>"})
    assert response.status_code == 204
    assert "voice-error network script" in caplog.text
    assert client.post("/api/client-log", json={"event": "x" * 100}).status_code == 422
