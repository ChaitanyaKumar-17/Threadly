"""Phase 3 tests: HITL regenerate with feedback, human_edit, composer feedback, and save_only."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from app.tests.test_phase2_graph import _make_test_client, _parse_sse


def _install_hitl_mocks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock LLM calls so regenerate reflects feedback and critique passes."""

    async def fake_invoke_llm(role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        lower = prompt_text.lower()

        if "intent classifier" in lower:
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "Caching",
                    "instructions": "",
                    "needs_research": True,
                    "target_post_id": None,
                }
            )
        if "web search queries" in lower:
            return json.dumps(["redis caching latency patterns"])
        if "distill the search results" in lower:
            return "- Cache-aside keeps database load low [1]."
        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})
        if "write a high-craft linkedin post" in lower:
            if "human feedback to apply:" in lower:
                feedback_section = prompt_text.split("Human feedback to apply:", 1)[1].strip()
                return (
                    f"Short cache-aside lesson ({feedback_section[:40]}).\n\n"
                    "Keep TTLs bounded and measure hit ratios [1].\n\n"
                    "What is your default cache TTL?\n\n"
                    "#Caching #Backend #Engineering"
                )
            return (
                "Most caching bugs come from stale invalidation, not cache misses.\n\n"
                "Start with cache-aside and bounded TTLs before adding write-through complexity [1].\n\n"
                "How do you handle cache invalidation?\n\n"
                "#Caching #Backend #Architecture"
            )
        if "summarize this linkedin post" in lower:
            return "Explains cache-aside tradeoffs and TTL discipline."
        return "Caching Patterns"

    monkeypatch.setattr("app.graph.nodes.route_intent.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.research.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.draft.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.critique.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.chat_reply.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.save_memory.invoke_llm", fake_invoke_llm)
    monkeypatch.setattr("app.graph.nodes.summarize_if_needed.invoke_llm", fake_invoke_llm)


def test_phase3_hitl_regenerate_human_edit_and_save_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify regenerate -> v2, composer feedback -> v3, human_edit -> v4, and save_only."""
    _install_hitl_mocks(monkeypatch)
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
                            "title": "Caching Guide",
                            "url": "https://example.com/cache",
                            "content": "Cache-aside reduces read load on primary databases.",
                        }
                    ]
                },
            )
        )

        with _make_test_client(app_db, checkpoint_db) as client:
            thread = client.post("/api/threads", json={"mode": "chat", "title": "Cache"}).json()
            tid = thread["id"]

            # 1. Produce draft v1
            res1 = client.post(
                f"/api/threads/{tid}/messages",
                json={"content": "Write a post about caching"},
            )
            assert res1.status_code == 200
            events1 = _parse_sse(res1.text)
            assert any(name == "interrupt" for name, _ in events1)

            state1 = client.get(f"/api/threads/{tid}/state").json()
            post_id = state1["current_post"]["id"]
            assert state1["interrupt_payload"]["draft_version"] == 1

            # 2. Resume with regenerate feedback -> produces draft v2
            res2 = client.post(
                f"/api/threads/{tid}/resume",
                json={"action": "regenerate", "feedback": "Make it shorter"},
            )
            assert res2.status_code == 200
            events2 = _parse_sse(res2.text)
            assert any(name == "interrupt" for name, _ in events2)

            state2 = client.get(f"/api/threads/{tid}/state").json()
            assert state2["interrupt_payload"]["draft_version"] == 2
            assert "Make it shorter" in state2["interrupt_payload"]["draft"]

            # 3. Sending a chat message during pending interrupt triggers regenerate -> draft v3
            res3 = client.post(
                f"/api/threads/{tid}/messages",
                json={"content": "Add a TTL tip"},
            )
            assert res3.status_code == 200
            state3 = client.get(f"/api/threads/{tid}/state").json()
            assert state3["interrupt_payload"]["draft_version"] == 3
            assert "Add a TTL tip" in state3["interrupt_payload"]["draft"]

            # 4. Inline human edit saved via PATCH /api/posts/{id} -> draft v4 (origin='human_edit')
            edited_body = (
                "Edited hook: stop guessing cache TTLs.\n\n"
                "Measure hit ratio first, then tune eviction.\n\n"
                "#Caching #Engineering #Backend"
            )
            patch_res = client.patch(
                f"/api/posts/{post_id}",
                json={"final_text": edited_body},
            )
            assert patch_res.status_code == 200
            drafts = patch_res.json()["drafts"]
            assert len(drafts) == 4
            assert drafts[-1]["origin"] == "human_edit"
            assert drafts[-1]["version"] == 4

            # State reflects latest human edit
            state4 = client.get(f"/api/threads/{tid}/state").json()
            assert state4["interrupt_payload"]["draft_version"] == 4
            assert state4["interrupt_payload"]["draft"] == edited_body

            # 5. Save as approved (don't post) -> avoids duplicate v5, marks approved
            res5 = client.post(
                f"/api/threads/{tid}/resume",
                json={"action": "save_only", "text": edited_body},
            )
            assert res5.status_code == 200
            final_state = client.get(f"/api/threads/{tid}/state").json()
            assert final_state["has_pending_interrupt"] is False
            assert final_state["current_post"]["status"] == "approved"
            assert final_state["current_post"]["linkedin_urn"] is None
            assert final_state["current_post"]["final_text"] == edited_body
            assert len(final_state["current_post"]["drafts"]) == 4

            # Chat stays clutter-free: only 1 upserted draft_card for this post and no review_feedback clutter
            msgs = client.get(f"/api/threads/{tid}/messages").json()
            draft_cards = []
            feedback_msgs = []
            for m in msgs:
                if not m.get("meta_json"):
                    continue
                meta = json.loads(m["meta_json"])
                if meta.get("type") == "draft_card":
                    draft_cards.append(meta)
                elif meta.get("type") == "review_feedback":
                    feedback_msgs.append(meta)
            assert len(draft_cards) == 1
            assert draft_cards[0]["post_id"] == post_id
            assert draft_cards[0]["version"] == 4
            assert edited_body[:80] in draft_cards[0]["preview"]
            assert len(feedback_msgs) == 0

    get_settings.cache_clear()


def test_phase3_partial_update_preserves_rest_of_post(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resume action='update' uses surgical prompt with selected_text and updates same post."""
    captured_update_prompts: list[str] = []

    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        lower = prompt_text.lower()

        if "intent classifier" in lower:
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "Queues",
                    "instructions": "",
                    "needs_research": False,
                    "target_post_id": None,
                }
            )
        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})
        if "surgical, partial update" in lower:
            captured_update_prompts.append(prompt_text)
            return (
                "Sharper hook: dead-letter queues save production outages.\n\n"
                "Body paragraph stays identical word-for-word so engineers can rely on bounded retries and visibility.\n\n"
                "#Queues #Reliability #Backend"
            )
        if "write a high-craft linkedin post" in lower:
            return (
                "Original hook about message queues.\n\n"
                "Body paragraph stays identical word-for-word so engineers can rely on bounded retries and visibility.\n\n"
                "#Queues #Reliability #Backend"
            )
        return "Queues"

    for mod in (
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    app_db = tmp_path / "update.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with _make_test_client(app_db, checkpoint_db) as client:
        thread = client.post("/api/threads", json={"mode": "chat", "title": "Update Test"}).json()
        tid = thread["id"]

        client.post(f"/api/threads/{tid}/messages", json={"content": "Write a post about queues"})
        st1 = client.get(f"/api/threads/{tid}/state").json()
        post_id = st1["current_post"]["id"]
        assert st1["interrupt_payload"]["draft_version"] == 1

        res_upd = client.post(
            f"/api/threads/{tid}/resume",
            json={
                "action": "update",
                "feedback": "Make the hook punchier",
                "selected_text": "Original hook about message queues.",
                "text": st1["interrupt_payload"]["draft"],
            },
        )
        assert res_upd.status_code == 200
        assert len(captured_update_prompts) == 1
        assert "Original hook about message queues." in captured_update_prompts[0]
        assert "Make the hook punchier" in captured_update_prompts[0]

        st2 = client.get(f"/api/threads/{tid}/state").json()
        assert st2["has_pending_interrupt"] is True
        assert st2["current_post"]["id"] == post_id
        assert st2["interrupt_payload"]["draft_version"] == 2
        assert (
            "Body paragraph stays identical word-for-word so engineers can rely on bounded retries and visibility."
            in st2["interrupt_payload"]["draft"]
        )
        assert "Sharper hook" in st2["interrupt_payload"]["draft"]


def test_phase3_mid_resume_failure_recovers_pending_review_interrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If draft/research fails during resume, pending human_review recovers cleanly on /state and next resume."""
    fail_next_draft = {"value": False}

    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        lower = prompt_text.lower()

        if "intent classifier" in lower:
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "Backpressure",
                    "instructions": "",
                    "needs_research": False,
                    "target_post_id": None,
                }
            )
        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})
        if "write a high-craft linkedin post" in lower:
            if fail_next_draft["value"]:
                fail_next_draft["value"] = False
                raise RuntimeError("APIStatusError: 413 Request too large")
            if "make it concise" in lower:
                return (
                    "Bounded queues prevent cascading outages under burst traffic.\n\n"
                    "Set queue limits and shed excess load early.\n\n"
                    "How do you configure backpressure?\n\n"
                    "#Backend #Resilience #Systems"
                )
            return (
                "Unbounded thread pools fail silently when downstream latency spikes.\n\n"
                "Apply bounded queues and fail fast before memory exhausts.\n\n"
                "#Backend #Architecture #Engineering"
            )
        return "Backpressure"

    for mod in (
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    with _make_test_client(tmp_path / "recover.db", tmp_path / "cp.db") as client:
        tid = client.post("/api/threads", json={"mode": "chat", "title": "Recovery"}).json()["id"]
        client.post(f"/api/threads/{tid}/messages", json={"content": "Write a post on backpressure"})

        st1 = client.get(f"/api/threads/{tid}/state").json()
        assert st1["has_pending_interrupt"] is True
        post_id = st1["current_post"]["id"]
        assert st1["interrupt_payload"]["draft_version"] == 1

        # Simulate a provider 413 failure mid-regenerate
        fail_next_draft["value"] = True
        fail_res = client.post(
            f"/api/threads/{tid}/resume",
            json={"action": "regenerate", "feedback": "Try again"},
        )
        assert fail_res.status_code == 200
        assert any(name == "error" for name, _ in _parse_sse(fail_res.text))

        # Pending review interrupt automatically recovers instead of disappearing
        st_after_err = client.get(f"/api/threads/{tid}/state").json()
        assert st_after_err["has_pending_interrupt"] is True
        assert st_after_err["interrupt_payload"]["post_id"] == post_id
        assert st_after_err["interrupt_payload"]["draft_version"] == 1

        # Subsequent regenerate works normally and delivers v2
        ok_res = client.post(
            f"/api/threads/{tid}/resume",
            json={"action": "regenerate", "feedback": "Make it concise"},
        )
        assert ok_res.status_code == 200
        assert any(name == "interrupt" for name, _ in _parse_sse(ok_res.text))
        st2 = client.get(f"/api/threads/{tid}/state").json()
        assert st2["has_pending_interrupt"] is True
        assert st2["interrupt_payload"]["draft_version"] == 2
        assert "Bounded queues prevent cascading outages" in st2["interrupt_payload"]["draft"]


def test_phase3_review_buttons_preserve_instructions_across_prompts_and_retries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Update, Regenerate, and Re-research carry user box feedback through research, draft, critique, and retries."""
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-key")
    from app.config import get_settings

    get_settings.cache_clear()

    seen_query_prompts: list[str] = []
    seen_distill_prompts: list[str] = []
    seen_draft_last_msgs: list[str] = []
    seen_update_last_msgs: list[str] = []
    seen_critique_prompts: list[str] = []
    force_critique_fail = {"once": False}

    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        last_text = str(messages[-1].content)
        lower = prompt_text.lower()

        if "intent classifier" in lower:
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "Kafka Ordering",
                    "instructions": "",
                    "needs_research": False,
                    "target_post_id": None,
                }
            )
        if "web search queries" in lower:
            seen_query_prompts.append(prompt_text)
            return json.dumps(["kafka partition ordering benchmarks 2025"])
        if "distill the search results" in lower:
            seen_distill_prompts.append(prompt_text)
            return "- Partition keys preserve per-key event ordering [1]."
        if "review this linkedin post draft" in lower:
            seen_critique_prompts.append(prompt_text)
            if force_critique_fail["once"]:
                force_critique_fail["once"] = False
                return json.dumps({"passed": False, "issues": ["Tighten closing sentence"]})
            return json.dumps({"passed": True, "issues": []})
        if "surgical, partial update" in lower:
            seen_update_last_msgs.append(last_text)
            return (
                "Kafka guarantees order only inside a single partition.\n\n"
                "Updated CTA: Use consistent entity keys and measure lag [1].\n\n"
                "#Kafka #DistributedSystems #Backend"
            )
        if "write a high-craft linkedin post" in lower:
            seen_draft_last_msgs.append(last_text)
            return (
                "Kafka guarantees order only inside a single partition.\n\n"
                "Partition keys route related events sequentially so consumers never scramble state [1].\n\n"
                "How do you choose partition keys?\n\n"
                "#Kafka #DistributedSystems #Backend"
            )
        return "Kafka Ordering"

    for mod in (
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.research.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    with respx.mock(assert_all_called=False) as mock_http:
        mock_http.post("https://api.tavily.com/search").mock(
            return_value=httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Kafka Partitions",
                            "url": "https://example.com/kafka",
                            "content": "Single partition ordering requires deterministic keys.",
                        }
                    ]
                },
            )
        )

        with _make_test_client(tmp_path / "instructions.db", tmp_path / "cp.db") as client:
            tid = client.post("/api/threads", json={"mode": "chat", "title": "Kafka"}).json()["id"]
            client.post(f"/api/threads/{tid}/messages", json={"content": "Write a post on Kafka ordering"})

            # 1. Re-research with specific box instruction -> forwarded to queries, distill, draft, critique
            r_res = client.post(
                f"/api/threads/{tid}/resume",
                json={"action": "re_research", "feedback": "Focus on partition key skew benchmarks"},
            )
            assert r_res.status_code == 200
            assert "Focus on partition key skew benchmarks" in seen_query_prompts[-1]
            assert "Focus on partition key skew benchmarks" in seen_distill_prompts[-1]
            assert "Focus on partition key skew benchmarks" in seen_draft_last_msgs[-1]
            assert "Focus on partition key skew benchmarks" in seen_critique_prompts[-1]

            # 2. Regenerate with critique retry -> feedback preserved across retry loop
            force_critique_fail["once"] = True
            seen_draft_last_msgs.clear()
            g_res = client.post(
                f"/api/threads/{tid}/resume",
                json={"action": "regenerate", "feedback": "Tell a brief outage story without buzzwords"},
            )
            assert g_res.status_code == 200
            assert len(seen_draft_last_msgs) == 2
            assert all("Tell a brief outage story without buzzwords" in m for m in seen_draft_last_msgs)

            # 3. Update with critique retry -> stays surgical update & keeps feedback on retry
            force_critique_fail["once"] = True
            seen_update_last_msgs.clear()
            u_res = client.post(
                f"/api/threads/{tid}/resume",
                json={
                    "action": "update",
                    "feedback": "Rewrite only the closing CTA",
                    "text": client.get(f"/api/threads/{tid}/state").json()["interrupt_payload"]["draft"],
                },
            )
            assert u_res.status_code == 200
            assert len(seen_update_last_msgs) == 2
            assert all("Rewrite only the closing CTA" in m for m in seen_update_last_msgs)

    get_settings.cache_clear()
