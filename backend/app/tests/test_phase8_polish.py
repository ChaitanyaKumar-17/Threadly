"""Phase 8 tests: global/thread search, Markdown/JSON export, and rate limiting."""

import json
from pathlib import Path

from app.models import Message, Post
from app.services.memory import index_search_item
from app.services.ratelimit import SlidingWindowRateLimiter
from app.tests.test_phase2_graph import _make_test_client


def test_phase8_search_and_export(tmp_path: Path) -> None:
    """Verify thread-scoped vs global search and Markdown/JSON exports."""
    app_db = tmp_path / "polish.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with _make_test_client(app_db, checkpoint_db) as client:
        t1 = client.post("/api/threads", json={"mode": "chat", "title": "Rust Notes"}).json()
        t2 = client.post("/api/threads", json={"mode": "series", "series_niche": "Rust Async"}).json()

        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        eng = create_engine(f"sqlite:///{app_db.as_posix()}", future=True)
        SF = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        with SF() as db:
            m1 = Message(thread_id=t1["id"], role="user", content="Zero-cost abstractions in Rust", created_at="now")
            p2 = Post(
                thread_id=t2["id"],
                day_number=1,
                topic="Tokio Runtime",
                status="approved",
                final_text="Day 1/100: Tokio schedules async Rust tasks cleanly.",
                summary="Intro to Tokio work-stealing scheduler.",
                sources_json=json.dumps([{"id": 1, "title": "Tokio Docs", "url": "https://tokio.rs", "snippet": "..."}]),
                created_at="now",
                updated_at="now",
            )
            db.add_all([m1, p2])
            db.flush()
            index_search_item(db, thread_id=t1["id"], kind="message", ref_id=m1.id, content=m1.content)
            index_search_item(db, thread_id=t2["id"], kind="post", ref_id=p2.id, content=f"{p2.topic}\n{p2.final_text}")
            db.commit()

        # Global search finds both threads
        global_hits = client.get("/api/search", params={"q": "Rust"}).json()
        assert len(global_hits) == 2

        # Scoped search returns only requested thread
        scoped_hits = client.get("/api/search", params={"q": "Rust", "thread_id": t1["id"]}).json()
        assert len(scoped_hits) == 1
        assert scoped_hits[0]["thread_id"] == t1["id"]

        # Export single thread (MD and JSON)
        exp_md = client.get(f"/api/threads/{t2['id']}/export", params={"format": "md"})
        assert exp_md.status_code == 200
        assert "# Rust Async" in exp_md.text
        assert "Tokio Runtime" in exp_md.text

        exp_json = client.get(f"/api/threads/{t2['id']}/export", params={"format": "json"})
        assert exp_json.status_code == 200
        bundle = exp_json.json()
        assert bundle["thread"]["id"] == t2["id"]
        assert len(bundle["posts"]) == 1

        # Export all
        exp_all = client.get("/api/export", params={"format": "json"})
        assert exp_all.status_code == 200
        assert len(exp_all.json()["threads"]) == 2


def test_phase8_rate_limiter_on_messages_endpoint(tmp_path: Path) -> None:
    """Rate limiter enforces 429 Too Many Requests when threshold is exceeded."""
    app_db = tmp_path / "rl.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with _make_test_client(app_db, checkpoint_db) as client:
        client.app.state.rate_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)  # type: ignore[union-attr]
        t = client.post("/api/threads", json={"mode": "chat", "title": "RL"}).json()
        tid = t["id"]

        # First two hit the endpoint (even if graph errors due to missing API key, rate limit passes -> 200 SSE)
        r1 = client.post(f"/api/threads/{tid}/messages", json={"content": "hi 1"})
        r2 = client.post(f"/api/threads/{tid}/messages", json={"content": "hi 2"})
        assert r1.status_code == 200
        assert r2.status_code == 200

        # Third exceeds max_requests=2 -> 429
        r3 = client.post(f"/api/threads/{tid}/messages", json={"content": "hi 3"})
        assert r3.status_code == 429
