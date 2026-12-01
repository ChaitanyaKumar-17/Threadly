"""Phase 4 tests: rolling summaries, 40-msg retention, post compression, fork, and isolation."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.models import Draft, Message, Post, Thread
from app.services.memory import (
    index_search_item,
    load_recent_thread_posts,
    maybe_compress_posts_memory,
    query_thread_fts,
)
from app.tests.test_phase2_graph import _make_test_client, _parse_sse


def test_phase4_40_message_preference_retention_and_autotitle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preference stated in message #1 survives past 40 messages via conversation_summary."""
    captured_prompts: list[str] = []

    async def fake_invoke_llm(role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        captured_prompts.append(prompt_text)
        lower = prompt_text.lower()

        if "update the rolling conversation summary" in lower:
            # Summarize while explicitly retaining user preferences present in the batch
            if "1,000 characters" in prompt_text or "1,000 characters" in lower:
                return "User preference: Always keep posts under 1,000 characters. Discussed API latency."
            return "User preference: Always keep posts under 1,000 characters. Continued discussion."

        if "intent classifier" in lower:
            latest = (
                prompt_text.split("Latest user message:", 1)[-1]
                .split("Classify the latest user message", 1)[0]
                .lower()
            )
            if "write a post" in latest:
                return json.dumps(
                    {
                        "type": "new_post",
                        "topic": "API Caching",
                        "instructions": "",
                        "needs_research": False,
                        "target_post_id": None,
                    }
                )
            return json.dumps(
                {
                    "type": "chat",
                    "topic": "",
                    "instructions": "",
                    "needs_research": False,
                    "target_post_id": None,
                }
            )

        if "concise 3-6 word thread title" in lower:
            return "Short API Posts"

        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})

        if "write a high-craft linkedin post" in lower:
            # Respect the remembered constraint in the prompt
            assert "1,000 characters" in prompt_text
            return (
                "Latency drops fast when you cache wisely.\n\n"
                "Measure cache hit rates before tuning TTLs.\n\n"
                "What metric do you watch first?\n\n"
                "#APIs #Backend #Caching"
            )

        return "Got it, noted."

    for mod in (
        "app.services.memory.invoke_llm",
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.chat_reply.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    app_db = tmp_path / "app.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with _make_test_client(app_db, checkpoint_db) as client:
        thread = client.post("/api/threads", json={"mode": "chat"}).json()
        tid = thread["id"]
        assert thread["title"] == "New quick post"

        # Turn 1: auto-titles thread and records early preference
        res1 = client.post(
            f"/api/threads/{tid}/messages",
            json={"content": "Always keep posts under 1,000 characters for this thread."},
        )
        assert res1.status_code == 200
        events1 = _parse_sse(res1.text)
        assert any(name == "title_updated" for name, _ in events1)
        assert client.get(f"/api/threads/{tid}").json()["title"] == "Short API Posts"

        # Seed 40 additional messages (total > 40) directly and trigger compression on next turn
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        eng = create_engine(f"sqlite:///{app_db.as_posix()}", future=True)
        SF = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        with SF() as db:
            for i in range(20):
                db.add(Message(thread_id=tid, role="user", content=f"Filler question #{i}", created_at="now"))
                db.add(Message(thread_id=tid, role="assistant", content=f"Filler reply #{i}", created_at="now"))
            db.commit()

        # Now request a post after >40 messages: load_context compresses older messages and draft receives preference
        captured_prompts.clear()
        draft_res = client.post(
            f"/api/threads/{tid}/messages",
            json={"content": "Write a post about API caching"},
        )
        assert draft_res.status_code == 200
        draft_events = _parse_sse(draft_res.text)
        assert any(name == "interrupt" for name, _ in draft_events)

        updated_thread = client.get(f"/api/threads/{tid}").json()
        assert "1,000 characters" in updated_thread["conversation_summary"]

        state = client.get(f"/api/threads/{tid}/state").json()
        assert len(state["interrupt_payload"]["draft"]) < 1000


@pytest.mark.anyio
async def test_phase4_posts_compression_over_15_posts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When approved/published posts exceed 15, older posts compress into posts_summary."""
    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt = str(messages[0].content)
        assert "Day 1" in prompt
        assert "Day 10" in prompt
        return "- Days 1-10 covered foundational indexing and ingestion topics."

    monkeypatch.setattr("app.services.memory.invoke_llm", fake_invoke_llm)

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db import ensure_fts_table
    from app.models import Base

    db_file = tmp_path / "posts_comp.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    Base.metadata.create_all(bind=eng)
    ensure_fts_table(eng)
    SF = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    with SF() as db:
        thread = Thread(
            lg_thread_id="series-1",
            title="100 Days",
            mode="series",
            created_at="now",
            updated_at="now",
        )
        db.add(thread)
        db.flush()

        for day in range(1, 18):
            db.add(
                Post(
                    thread_id=thread.id,
                    day_number=day,
                    topic=f"Topic {day}",
                    status="approved",
                    final_text=f"Post body for Day {day}",
                    summary=f"Summary of Day {day}",
                    created_at="now",
                    updated_at="now",
                )
            )
        db.commit()

        compressed = await maybe_compress_posts_memory(db, thread)
        assert compressed is True
        assert "Days 1-10" in thread.posts_summary

        recent_7 = load_recent_thread_posts(db, thread.id, limit=7)
        assert [p["day_number"] for p in recent_7] == [11, 12, 13, 14, 15, 16, 17]


def test_phase4_cross_thread_isolation_and_fork(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Thread B prompts & retrieval never contain Thread A content; fork creates independent copy."""
    all_llm_inputs_in_b: list[str] = []
    recording = False

    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        if recording:
            for m in messages:
                all_llm_inputs_in_b.append(str(m.content))

        lower = prompt_text.lower()
        if "intent classifier" in lower:
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "Distributed Raft Consensus",
                    "instructions": "",
                    "needs_research": False,
                    "target_post_id": None,
                }
            )
        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})
        if "write a high-craft linkedin post" in lower:
            return (
                "Raft separates leader election from log replication.\n\n"
                "That single split makes consensus far easier to reason about.\n\n"
                "Have you implemented Raft from scratch?\n\n"
                "#DistributedSystems #Raft #Engineering"
            )
        return "Summary"

    for mod in (
        "app.services.memory.invoke_llm",
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    app_db = tmp_path / "iso_fork.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with _make_test_client(app_db, checkpoint_db) as client:
        # Create Thread A with distinct secret markers
        thread_a = client.post(
            "/api/threads",
            json={"mode": "series", "title": "Project Helios", "series_niche": "Helios Phoenix-99"},
        ).json()
        tid_a = thread_a["id"]

        # Create Thread B
        thread_b = client.post(
            "/api/threads",
            json={"mode": "series", "title": "Raft Series", "series_niche": "Distributed Raft"},
        ).json()
        tid_b = thread_b["id"]

        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        eng = create_engine(f"sqlite:///{app_db.as_posix()}", future=True)
        SF = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        with SF() as db:
            ta_row = db.get(Thread, tid_a)
            assert ta_row is not None
            ta_row.conversation_summary = "Secret-771 Helios Phoenix-99 conversation memory"
            ta_row.posts_summary = "Secret-771 Helios Phoenix-99 post summary"
            db.add(
                Message(
                    thread_id=tid_a,
                    role="user",
                    content="Helios Phoenix-99 distributed consensus secret note",
                    created_at="now",
                )
            )
            pa = Post(
                thread_id=tid_a,
                day_number=1,
                topic="Helios Phoenix-99 Raft",
                status="published",
                final_text="Helios Phoenix-99 Secret-771 body",
                summary="Helios Phoenix-99 Secret-771 summary",
                linkedin_urn="urn:li:share:999",
                created_at="now",
                updated_at="now",
            )
            db.add(pa)
            db.flush()
            db.add(
                Draft(
                    post_id=pa.id,
                    version=1,
                    text="Helios Phoenix-99 Secret-771 body",
                    origin="ai",
                    created_at="now",
                )
            )
            index_search_item(
                db,
                thread_id=tid_a,
                kind="post",
                ref_id=pa.id,
                content="Helios Phoenix-99 Secret-771 Raft distributed consensus",
            )
            db.commit()

            # Verify FTS scoped to Thread B finds nothing from Thread A
            assert query_thread_fts(db, tid_b, "Helios Phoenix-99 Raft") == []

        # Run a draft in Thread B while recording every prompt sent to any LLM
        recording = True
        res_b = client.post(
            f"/api/threads/{tid_b}/messages",
            json={"content": "Write a post about Distributed Raft Consensus"},
        )
        assert res_b.status_code == 200
        recording = False

        combined_b_prompts = "\n".join(all_llm_inputs_in_b)
        assert combined_b_prompts
        for forbidden in ("Helios", "Phoenix-99", "Secret-771"):
            assert forbidden not in combined_b_prompts

        # Fork Thread A -> Thread C and verify independence
        fork_res = client.post(f"/api/threads/{tid_a}/fork")
        assert fork_res.status_code == 201
        thread_c = fork_res.json()
        tid_c = thread_c["id"]
        assert tid_c != tid_a
        assert thread_c["lg_thread_id"] != thread_a["lg_thread_id"]
        assert thread_c["title"] == "Fork of Project Helios"
        assert "Helios Phoenix-99" in thread_c["conversation_summary"]

        msgs_c = client.get(f"/api/threads/{tid_c}/messages").json()
        posts_c = client.get(f"/api/threads/{tid_c}/posts").json()
        assert len(msgs_c) == 1
        assert len(posts_c) == 1
        assert posts_c[0]["linkedin_urn"] is None
        assert len(posts_c[0]["drafts"]) == 1

        # Mutate Thread C; Thread A remains untouched
        client.patch(f"/api/threads/{tid_c}", json={"title": "Independent Fork C"})
        assert client.get(f"/api/threads/{tid_a}").json()["title"] == "Project Helios"
