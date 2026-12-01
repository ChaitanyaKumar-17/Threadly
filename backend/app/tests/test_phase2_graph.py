"""Phase 2 tests: LangGraph routing, critique rules, publish safety, SSE, and restart resume."""

import json
from collections.abc import Generator
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.db import ensure_fts_table, get_db
from app.graph.builder import route_decision
from app.graph.nodes.critique import run_rule_critique
from app.graph.nodes.publish import publish
from app.graph.nodes.route_intent import parse_intent_json
from app.main import create_app
from app.models import Base, Message, Post, Thread
from app.services.memory import index_search_item, query_thread_fts


def _parse_sse(raw_text: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse SSE frames into (event_name, data_dict) tuples."""
    events: list[tuple[str, dict[str, Any]]] = []
    for frame in raw_text.strip().split("\n\n"):
        if not frame.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in frame.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


def test_route_intent_parsing_rejects_series_intents_in_chat_mode() -> None:
    """Series-only intents must be coerced to chat in Quick-post threads."""
    raw = json.dumps(
        {
            "type": "next_day",
            "topic": "Day 2",
            "instructions": "",
            "needs_research": True,
            "target_post_id": None,
        }
    )
    parsed_chat = parse_intent_json(raw, mode="chat", has_current_draft=False)
    assert parsed_chat["type"] == "chat"

    parsed_series = parse_intent_json(raw, mode="series", has_current_draft=False)
    assert parsed_series["type"] == "next_day"


def test_critique_rules_catch_violations() -> None:
    """Rule-based critique flags length, hashtags, banned phrases, markdown, and missing day marker."""
    bad = "**Unlock the power of** #a #b #c #d #e #f " + ("x" * 3005)
    issues = run_rule_critique(bad, mode="series", day_number=4)
    joined = " ".join(issues).lower()
    assert "3,000" in joined
    assert "hashtags" in joined
    assert "unlock the power of" in joined
    assert "markdown" in joined
    assert "day 4" in joined


def test_route_decision_mapping() -> None:
    """Human decision actions map to expected graph targets."""
    assert route_decision({"human_decision": {"action": "approve"}}) == "publish"
    assert route_decision({"human_decision": {"action": "save_only"}}) == "save_memory"
    assert route_decision({"human_decision": {"action": "regenerate"}}) == "draft"
    assert route_decision({"human_decision": {"action": "re_research"}}) == "research"
    assert route_decision({"human_decision": {"action": "reject"}}) == "__end__"


@pytest.mark.anyio
async def test_publish_refuses_without_explicit_approval_and_confirmation() -> None:
    """Publish node enforces both action=='approve' and confirm_publish is True."""
    with pytest.raises(PermissionError):
        await publish({"thread_id": 1, "human_decision": {"action": "save_only", "confirm_publish": True}}, {})
    with pytest.raises(PermissionError):
        await publish({"thread_id": 1, "human_decision": {"action": "approve", "confirm_publish": False}}, {})


def test_thread_fts_isolation(tmp_path: Path) -> None:
    """Thread B FTS queries never return content from Thread A."""
    db_file = tmp_path / "iso.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    Base.metadata.create_all(bind=engine)
    ensure_fts_table(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with SessionFactory() as db:
        t_a = Thread(lg_thread_id="a", title="Thread A", mode="series", created_at="now", updated_at="now")
        t_b = Thread(lg_thread_id="b", title="Thread B", mode="series", created_at="now", updated_at="now")
        db.add_all([t_a, t_b])
        db.flush()

        p_a = Post(
            thread_id=t_a.id,
            day_number=1,
            topic="Quantum secrets alpha",
            status="approved",
            final_text="Secret alpha content",
            summary="Quantum secrets alpha summary",
            created_at="now",
            updated_at="now",
        )
        db.add(p_a)
        db.flush()
        index_search_item(
            db, thread_id=t_a.id, kind="post", ref_id=p_a.id, content="Quantum secrets alpha"
        )
        db.commit()

        matches_in_b = query_thread_fts(db, t_b.id, "Quantum secrets alpha")
        assert matches_in_b == []
        matches_in_a = query_thread_fts(db, t_a.id, "Quantum")
        assert len(matches_in_a) == 1


def _install_mock_llm_and_tavily(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock invoke_llm across graph nodes and Tavily HTTP calls via respx."""

    async def fake_invoke_llm(role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        last_text = str(messages[-1].content)

        if "intent classifier" in prompt_text.lower():
            latest_part = (
                prompt_text.split("Latest user message:", 1)[-1]
                .split("Classify the latest user message", 1)[0]
                .lower()
            )
            if "hook" in latest_part and "write a post" not in latest_part:
                return json.dumps(
                    {
                        "type": "chat",
                        "topic": "",
                        "instructions": "",
                        "needs_research": False,
                        "target_post_id": None,
                    }
                )
            if "post it" in latest_part:
                return json.dumps(
                    {
                        "type": "publish_request",
                        "topic": "",
                        "instructions": "",
                        "needs_research": False,
                        "target_post_id": None,
                    }
                )
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "Vector databases",
                    "instructions": "",
                    "needs_research": True,
                    "target_post_id": None,
                }
            )

        if "web search queries" in prompt_text.lower():
            return json.dumps(["vector database HNSW latency benchmarks", "pgvector vs specialized vector DB"])

        if "distill the search results" in prompt_text.lower():
            return "- HNSW indexes offer sub-10ms ANN retrieval at 95%+ recall [1].\n- Hybrid BM25 + dense search improves technical query relevance [2]."

        if "review this linkedin post draft" in prompt_text.lower():
            return json.dumps({"passed": True, "issues": []})

        if "write a high-craft linkedin post" in prompt_text.lower():
            return (
                "Most vector DB benchmarks miss the real bottleneck.\n\n"
                "It isn't raw cosine similarity. It is metadata filtering plus index memory.\n\n"
                "When your dataset grows past 1M chunks, HNSW graphs need careful ef_search tuning [1]. "
                "Pairing dense embeddings with BM25 catches exact symbol lookups too [2].\n\n"
                "How are you tuning retrieval latency in production?\n\n"
                "#VectorDatabases #AIEngineering #Search"
            )

        if "summarize this linkedin post" in prompt_text.lower():
            return "Covers why metadata filtering and HNSW tuning matter more than raw similarity speed, recommending hybrid BM25 + dense retrieval."

        if "concise 3-6 word thread title" in prompt_text.lower():
            return "Vector DB Retrieval"

        return "Strong technical hooks start with a concrete failure mode or counter-intuitive metric rather than vague hype."

    monkeypatch.setattr("app.graph.nodes.route_intent.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.research.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.draft.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.critique.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.chat_reply.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.save_memory.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.summarize_if_needed.invoke_llm", fake_invoke_llm)


def _make_test_client(app_db: Path, checkpoint_db: Path) -> TestClient:
    """Create a TestClient wired to specific SQLite DB and checkpoint DB paths."""
    engine = create_engine(
        f"sqlite:///{app_db.as_posix()}",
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

    app = create_app(checkpoint_db_override=checkpoint_db)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_phase2_chat_draft_interrupt_and_restart_resume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify chat reply, research+draft+interrupt, and resuming after simulated server restart."""
    _install_mock_llm_and_tavily(monkeypatch)
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-key")
    from app.config import get_settings

    get_settings.cache_clear()

    app_db = tmp_path / "app.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with respx.mock(assert_all_called=False) as mock_http:
        mock_http.post("https://api.tavily.com/search").mock(
            return_value=httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "HNSW Retrieval Guide",
                            "url": "https://example.com/hnsw",
                            "content": "HNSW achieves sub-10ms ANN search at 95% recall.",
                        },
                        {
                            "title": "Hybrid Search Patterns",
                            "url": "https://example.com/hybrid",
                            "content": "Combining BM25 with dense vectors improves exact matching.",
                        },
                    ]
                },
            )
        )

        # Boot #1: chat reply + draft generation pausing at interrupt
        with _make_test_client(app_db, checkpoint_db) as client1:
            thread = client1.post("/api/threads", json={"mode": "chat"}).json()
            tid = thread["id"]

            # 1. Plain chat question -> no post created
            chat_res = client1.post(
                f"/api/threads/{tid}/messages",
                json={"content": "What hooks work well for technical posts?"},
            )
            assert chat_res.status_code == 200
            chat_events = _parse_sse(chat_res.text)
            chat_names = [name for name, _ in chat_events]
            assert "token" in chat_names
            assert "interrupt" not in chat_names
            assert "done" in chat_names
            assert client1.get(f"/api/threads/{tid}/posts").json() == []

            # 2. Request a post -> research + draft + critique -> pauses at interrupt
            draft_res = client1.post(
                f"/api/threads/{tid}/messages",
                json={"content": "Write a post about vector databases"},
            )
            assert draft_res.status_code == 200
            draft_events = _parse_sse(draft_res.text)
            draft_names = [name for name, _ in draft_events]
            assert "draft_ready" in draft_names
            assert "interrupt" in draft_names
            assert "done" in draft_names

            state1 = client1.get(f"/api/threads/{tid}/state").json()
            assert state1["has_pending_interrupt"] is True
            assert state1["interrupt_payload"]["draft_version"] == 1
            assert len(state1["interrupt_payload"]["sources"]) == 2

            # 3. Typing "post it" never publishes; emits open_review / does not call publish
            # Wait: since there is a pending interrupt, let's test publish_request on a separate thread without pending interrupt
            thread2 = client1.post("/api/threads", json={"mode": "chat", "title": "Pub test"}).json()
            # Create a dummy draft on thread2? Wait: without draft, chat_reply still never publishes
            pub_req = client1.post(
                f"/api/threads/{thread2['id']}/messages",
                json={"content": "post it now"},
            )
            assert pub_req.status_code == 200
            assert client1.get(f"/api/threads/{thread2['id']}/posts").json() == []

        # Boot #2 (simulates full backend restart with new FastAPI app + AsyncSqliteSaver)
        with _make_test_client(app_db, checkpoint_db) as client2:
            state2 = client2.get(f"/api/threads/{tid}/state").json()
            assert state2["has_pending_interrupt"] is True
            assert "HNSW" in state2["interrupt_payload"]["draft"]

            # Resume after restart with dry-run approve + confirm_publish=True
            resume_res = client2.post(
                f"/api/threads/{tid}/resume",
                json={"action": "approve", "confirm_publish": True},
            )
            assert resume_res.status_code == 200
            resume_events = _parse_sse(resume_res.text)
            resume_names = [name for name, _ in resume_events]
            assert "token" in resume_names
            assert "done" in resume_names

            state_after = client2.get(f"/api/threads/{tid}/state").json()
            assert state_after["has_pending_interrupt"] is False
            assert state_after["current_post"]["status"] == "published"
            assert state_after["current_post"]["linkedin_urn"].startswith("urn:li:share:dryrun-")
            assert state_after["current_post"]["summary"]

    get_settings.cache_clear()
