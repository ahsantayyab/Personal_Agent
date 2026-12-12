"""Login: first-run password setup, sessions, throttling, password change, logout."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.security import CLIENT_HEADER
from app.core.time import utcnow
from app.main import create_app
from app.modules.auth import service
from app.modules.auth.passwords import hash_password, verify_password
from app.modules.auth.service import COOKIE_NAME
from tests.conftest import TEST_PASSWORD


@pytest.fixture
def fresh(settings, fake_provider):
    """A client that has NOT logged in yet."""
    with TestClient(create_app(settings, ai_provider=fake_provider), headers={CLIENT_HEADER: "test"}) as c:
        yield c


def test_password_hash_roundtrip() -> None:
    stored = hash_password("my secret pass")
    assert stored.startswith("scrypt$") and "my secret pass" not in stored
    assert verify_password("my secret pass", stored)
    assert not verify_password("wrong pass!!", stored)
    assert not verify_password("anything", "garbage")


def test_first_run_requires_setup_and_blocks_api(fresh: TestClient) -> None:
    assert fresh.get("/api/auth/status").json() == {"setup_required": True, "authenticated": False}
    assert fresh.get("/api/tasks").status_code == 401
    assert fresh.post("/api/chat/conversations").status_code == 401
    assert fresh.get("/api/health").status_code == 200  # health stays public


def test_setup_logs_in_and_cookie_is_httponly(fresh: TestClient) -> None:
    response = fresh.post("/api/auth/setup", json={"password": TEST_PASSWORD})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert COOKIE_NAME in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert fresh.get("/api/tasks").status_code == 200
    assert fresh.get("/api/auth/status").json() == {"setup_required": False, "authenticated": True}


def test_setup_only_once_and_rejects_short_password(fresh: TestClient) -> None:
    assert fresh.post("/api/auth/setup", json={"password": "short"}).status_code == 400
    assert fresh.post("/api/auth/setup", json={"password": TEST_PASSWORD}).status_code == 200
    # Nobody can overwrite the owner's password through setup again.
    assert fresh.post("/api/auth/setup", json={"password": "attacker-pass-123"}).status_code == 400


def test_login_logout_and_wrong_password(fresh: TestClient) -> None:
    fresh.post("/api/auth/setup", json={"password": TEST_PASSWORD})
    fresh.post("/api/auth/logout")
    assert fresh.get("/api/tasks").status_code == 401

    assert fresh.post("/api/auth/login", json={"password": "wrong password"}).status_code == 401
    assert fresh.post("/api/auth/login", json={"password": TEST_PASSWORD}).status_code == 200
    assert fresh.get("/api/tasks").status_code == 200


def test_login_is_throttled_after_five_failures(fresh: TestClient) -> None:
    fresh.post("/api/auth/setup", json={"password": TEST_PASSWORD})
    fresh.post("/api/auth/logout")
    for _ in range(5):
        assert fresh.post("/api/auth/login", json={"password": "nope nope"}).status_code == 401
    # Locked: even the right password must wait.
    response = fresh.post("/api/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 429


def test_forged_cookie_is_rejected(fresh: TestClient) -> None:
    fresh.post("/api/auth/setup", json={"password": TEST_PASSWORD})
    fresh.cookies.clear()
    fresh.cookies.set(COOKIE_NAME, "made-up-token")
    assert fresh.get("/api/tasks").status_code == 401


def test_change_password_logs_out_other_sessions(settings, fake_provider) -> None:
    app = create_app(settings, ai_provider=fake_provider)
    with TestClient(app, headers={CLIENT_HEADER: "a"}) as laptop, TestClient(app, headers={CLIENT_HEADER: "b"}) as phone:
        laptop.post("/api/auth/setup", json={"password": TEST_PASSWORD})
        phone.post("/api/auth/login", json={"password": TEST_PASSWORD})
        assert phone.get("/api/tasks").status_code == 200

        bad = laptop.post("/api/auth/password", json={"current_password": "wrong one!", "new_password": "new password 1"})
        assert bad.status_code == 400
        ok = laptop.post("/api/auth/password", json={"current_password": TEST_PASSWORD, "new_password": "new password 1"})
        assert ok.status_code == 204

        assert laptop.get("/api/tasks").status_code == 200  # this browser stays logged in
        assert phone.get("/api/tasks").status_code == 401  # other devices are logged out
        assert phone.post("/api/auth/login", json={"password": TEST_PASSWORD}).status_code == 401
        assert phone.post("/api/auth/login", json={"password": "new password 1"}).status_code == 200


def test_session_expires(client: TestClient) -> None:
    token = client.cookies.get(COOKIE_NAME)
    with client.app.state.session_factory() as db:
        assert service.valid_session(db, token) is not None
        later = utcnow() + timedelta(days=service.SESSION_DAYS + 1)
        assert service.valid_session(db, token, now=later) is None


def test_reset_owner_keeps_data(client: TestClient) -> None:
    client.post("/api/tasks", json={"title": "Keep me"})
    with client.app.state.session_factory() as db:
        service.reset_owner(db)
        db.commit()
    assert client.get("/api/auth/status").json()["setup_required"] is True
    client.post("/api/auth/setup", json={"password": "a brand new pass"})
    assert [t["title"] for t in client.get("/api/tasks").json()] == ["Keep me"]


def test_setup_from_the_network_is_refused(settings, fake_provider) -> None:
    production_like = settings.model_copy(update={"environment": "development"})
    with TestClient(create_app(production_like, ai_provider=fake_provider), headers={CLIENT_HEADER: "x"}) as remote:
        # TestClient's address is "testclient", i.e. not this computer.
        assert remote.post("/api/auth/setup", json={"password": TEST_PASSWORD}).status_code == 403
