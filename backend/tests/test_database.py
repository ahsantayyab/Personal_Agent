from fastapi.testclient import TestClient
from sqlalchemy import inspect, text


def test_migrations_run_on_startup(client: TestClient) -> None:
    engine = client.app.state.engine

    assert "alembic_version" in inspect(engine).get_table_names()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0005"
    assert {
        "conversations", "messages", "tasks", "reminders", "notifications", "pending_actions",
        "owner", "auth_sessions", "memories", "memories_fts", "preferences", "plans", "task_events",
    } <= set(inspect(engine).get_table_names())


def test_sqlite_pragmas_enabled(client: TestClient) -> None:
    with client.app.state.engine.connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
