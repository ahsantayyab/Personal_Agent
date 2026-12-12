from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def spa_client(settings: Settings, tmp_path: Path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>Alexa shell</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('alexa')", encoding="utf-8")
    (dist / "manifest.webmanifest").write_text("{}", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("do not serve", encoding="utf-8")

    with TestClient(create_app(settings.model_copy(update={"frontend_dist": dist}))) as client:
        yield client


def test_serves_index_at_root(spa_client: TestClient) -> None:
    response = spa_client.get("/")
    assert response.status_code == 200
    assert "Alexa shell" in response.text


def test_client_side_routes_fall_back_to_index(spa_client: TestClient) -> None:
    assert "Alexa shell" in spa_client.get("/tasks").text


def test_serves_static_files(spa_client: TestClient) -> None:
    assert spa_client.get("/assets/app.js").text == "console.log('alexa')"
    assert spa_client.get("/manifest.webmanifest").status_code == 200


def test_api_routes_still_work(spa_client: TestClient) -> None:
    assert spa_client.get("/api/health").json()["status"] == "ok"
    # Unknown API paths are still API paths: without a login they answer 401, never the SPA.
    assert spa_client.get("/api/missing").status_code == 401


def test_blocks_path_traversal(spa_client: TestClient) -> None:
    response = spa_client.get("/..%2Fsecret.txt")
    assert "do not serve" not in response.text
