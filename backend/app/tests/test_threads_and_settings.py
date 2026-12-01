"""Phase 1 tests for thread CRUD, cascade delete, and settings endpoints."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.db import ensure_fts_table, get_db
from app.main import create_app
from app.models import Base, Message


@pytest.fixture()
def client(tmp_path: Path) -> Generator[TestClient, None, None]:
    """Create a FastAPI TestClient backed by an isolated temporary SQLite DB."""
    db_file = tmp_path / "test_app.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    ensure_fts_table(engine)
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.app_session_factory = TestingSessionLocal  # type: ignore[attr-defined]
        yield test_client


def test_thread_crud_both_modes(client: TestClient) -> None:
    """Create, list, rename, pin, archive, search, and delete chat & series threads."""
    # Create quick-post thread
    res_chat = client.post("/api/threads", json={"mode": "chat", "title": "Quick AI Notes"})
    assert res_chat.status_code == 201
    chat = res_chat.json()
    assert chat["mode"] == "chat"
    assert chat["title"] == "Quick AI Notes"
    assert chat["series_total_days"] is None
    assert chat["lg_thread_id"]

    # Create series thread
    res_series = client.post(
        "/api/threads",
        json={
            "mode": "series",
            "series_niche": "Agentic AI",
            "series_audience": "Backend Engineers",
            "series_total_days": 100,
        },
    )
    assert res_series.status_code == 201
    series = res_series.json()
    assert series["mode"] == "series"
    assert series["title"] == "Agentic AI"
    assert series["series_total_days"] == 100

    # List active threads
    listed = client.get("/api/threads").json()
    assert len(listed) == 2

    # Rename & pin chat thread
    res_patch = client.patch(
        f"/api/threads/{chat['id']}",
        json={"title": "Renamed Quick Thread", "pinned": True},
    )
    assert res_patch.status_code == 200
    assert res_patch.json()["title"] == "Renamed Quick Thread"
    assert res_patch.json()["pinned"] is True

    # Pinned thread appears first
    listed_pinned = client.get("/api/threads").json()
    assert listed_pinned[0]["id"] == chat["id"]

    # Search by title
    searched = client.get("/api/threads", params={"q": "Agentic"}).json()
    assert len(searched) == 1
    assert searched[0]["id"] == series["id"]

    # Archive chat thread and verify active vs archived filter
    res_arch = client.patch(f"/api/threads/{chat['id']}", json={"archived": True})
    assert res_arch.status_code == 200
    assert res_arch.json()["archived"] is True

    active = client.get("/api/threads", params={"archived": False}).json()
    archived = client.get("/api/threads", params={"archived": True}).json()
    assert [t["id"] for t in active] == [series["id"]]
    assert [t["id"] for t in archived] == [chat["id"]]

    # Verify delete cascades to messages
    session_factory = client.app_session_factory  # type: ignore[attr-defined]
    with session_factory() as db:
        db.add(Message(thread_id=chat["id"], role="user", content="Hello"))
        db.commit()

    res_del = client.delete(f"/api/threads/{chat['id']}")
    assert res_del.status_code == 204
    assert client.get(f"/api/threads/{chat['id']}").status_code == 404

    with session_factory() as db:
        remaining_msgs = db.query(Message).filter(Message.thread_id == chat["id"]).count()
        assert remaining_msgs == 0


def test_settings_read_and_update(client: TestClient) -> None:
    """Read default settings and persist updates."""
    res_get = client.get("/api/settings")
    assert res_get.status_code == 200
    data = res_get.json()
    assert data["dry_run"] is True
    assert data["llm_provider"] == "groq"

    res_put = client.put(
        "/api/settings",
        json={"dry_run": False, "emoji_policy": "0-3", "default_tone": "Direct and concise"},
    )
    assert res_put.status_code == 200
    updated = res_put.json()
    assert updated["dry_run"] is False
    assert updated["emoji_policy"] == "0-3"
    assert updated["default_tone"] == "Direct and concise"
