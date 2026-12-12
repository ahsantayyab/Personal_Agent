from fastapi.testclient import TestClient

from app.main import create_app


def test_state_changing_request_without_client_header_is_blocked(settings, fake_provider) -> None:
    # A plain client without the X-Alexa-Client header = what a malicious website could send.
    with TestClient(create_app(settings, ai_provider=fake_provider)) as bare_client:
        assert bare_client.post("/api/chat/conversations").status_code == 403
        assert bare_client.post("/api/actions/1/approve", json={}).status_code == 403
        # Reading is allowed
        assert bare_client.get("/api/health").status_code == 200


def test_unknown_host_is_rejected(client: TestClient) -> None:
    response = client.get("/api/health", headers={"host": "evil.example.com"})
    assert response.status_code == 400
