"""Phase 5 tests: series outline generation/editing, Day 1-3 continuity, and chat-to-series conversion."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.tests.test_phase2_graph import _make_test_client, _parse_sse


def test_phase5_series_outline_day1_to_day3_and_convert(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify outline generation, persistence/editing, Day 1->3 non-repetition & callback, and convert-to-series."""
    captured_day3_draft_prompt: list[str] = []

    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        lower = prompt_text.lower()

        if "intent classifier" in lower:
            latest = (
                prompt_text.split("Latest user message:", 1)[-1]
                .split("Classify the latest user message", 1)[0]
                .lower()
            )
            if "outline" in latest:
                return json.dumps(
                    {
                        "type": "plan_series",
                        "topic": "Agentic AI",
                        "instructions": "",
                        "needs_research": False,
                        "target_post_id": None,
                    }
                )
            if "next day" in latest:
                return json.dumps(
                    {
                        "type": "next_day",
                        "topic": "",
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

        if "structured 5-day linkedin post series outline" in lower:
            return json.dumps(
                [
                    {"day": 1, "topic": "Tool Calling Foundations", "angle": "Typed schemas prevent silent failures"},
                    {"day": 2, "topic": "Retry & Backoff Loops", "angle": "Idempotency keys for agent actions"},
                    {"day": 3, "topic": "Agent Memory Layers", "angle": "Separating working vs episodic memory"},
                    {"day": 4, "topic": "Evaluation Harnesses", "angle": "Deterministic assertions over LLM-as-judge"},
                    {"day": 5, "topic": "Human-in-the-Loop Gates", "angle": "Interrupt checkpoints before side effects"},
                ]
            )

        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})

        if "write a high-craft linkedin post" in lower:
            if "day=3/" in lower:
                captured_day3_draft_prompt.append(prompt_text)
                return (
                    "Day 3/5: Agent memory fails when everything stays in one prompt.\n\n"
                    "On Day 1 we structured tool schemas; today we split working vs episodic state.\n\n"
                    "Keep the last 20 turns verbatim and summarize older context.\n\n"
                    "How do you bound agent memory in production?\n\n"
                    "#AgenticAI #LLM #Architecture"
                )
            if "day=2/" in lower:
                return (
                    "Day 2/5: Agent retries without idempotency create duplicate work.\n\n"
                    "Attach an idempotency key to every side-effecting tool call.\n\n"
                    "Do your agents handle network retries safely?\n\n"
                    "#AgenticAI #Reliability #Engineering"
                )
            return (
                "Day 1/5: Tool calling starts with strict schemas.\n\n"
                "Typed JSON schemas eliminate half of runtime parser bugs.\n\n"
                "Are you validating tool outputs before re-prompting?\n\n"
                "#AgenticAI #ToolCalling #AI"
            )

        if "summarize this linkedin post" in lower:
            if "day 1/5" in lower:
                return "Day 1 covered strict typed tool-calling schemas to prevent runtime parser failures."
            if "day 2/5" in lower:
                return "Day 2 covered idempotency keys and safe retry loops for agent tool calls."
            return "Day 3 covered separating working vs episodic agent memory."

        return "Series assistant reply."

    for mod in (
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.plan_series.invoke_llm",
        "app.graph.nodes.plan_topic.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.save_memory.invoke_llm",
        "app.graph.nodes.chat_reply.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    app_db = tmp_path / "series.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with _make_test_client(app_db, checkpoint_db) as client:
        thread = client.post(
            "/api/threads",
            json={
                "mode": "series",
                "title": "5 Days of Agentic AI",
                "series_niche": "Agentic AI",
                "series_audience": "AI Engineers",
                "series_total_days": 5,
            },
        ).json()
        tid = thread["id"]

        # 1. Generate outline via graph
        plan_res = client.post(
            f"/api/threads/{tid}/messages",
            json={"content": "Create a 5-day outline for Agentic AI"},
        )
        assert plan_res.status_code == 200
        assert "done" in [n for n, _ in _parse_sse(plan_res.text)]

        t_after_plan = client.get(f"/api/threads/{tid}").json()
        outline = json.loads(t_after_plan["series_outline_json"])
        assert len(outline) == 5

        # 2. User edits Day 3 in the outline via PUT /outline and it persists
        outline[2]["topic"] = "Memory & Tool State Isolation"
        outline[2]["angle"] = "Reference Day 1 schemas and separate working vs episodic memory"
        edit_outline = client.put(f"/api/threads/{tid}/outline", json={"items": outline})
        assert edit_outline.status_code == 200
        saved_outline = json.loads(edit_outline.json()["series_outline_json"])
        assert saved_outline[2]["topic"] == "Memory & Tool State Isolation"

        # 3. Run Day 1, Day 2, and Day 3
        for expected_day in (1, 2, 3):
            res = client.post(f"/api/threads/{tid}/messages", json={"content": "Next day"})
            assert res.status_code == 200
            state = client.get(f"/api/threads/{tid}/state").json()
            assert state["has_pending_interrupt"] is True
            assert state["current_post"]["day_number"] == expected_day
            assert f"Day {expected_day}/5" in state["interrupt_payload"]["draft"]

            if expected_day < 3:
                save_res = client.post(
                    f"/api/threads/{tid}/resume",
                    json={"action": "save_only"},
                )
                assert save_res.status_code == 200

        # Verify Day 3 draft prompt received Day 1-2 summaries + edited Day 3 topic/angle
        assert len(captured_day3_draft_prompt) == 1
        d3_prompt = captured_day3_draft_prompt[0]
        assert "Day 1" in d3_prompt
        assert "Day 2" in d3_prompt
        assert "Memory & Tool State Isolation" in d3_prompt
        assert "Reference Day 1 schemas" in d3_prompt

        # 4. Convert a Quick-post thread into a Series thread preserving its messages
        chat_thread = client.post(
            "/api/threads",
            json={"mode": "chat", "title": "Early Ideas"},
        ).json()
        cid = chat_thread["id"]
        client.post(f"/api/threads/{cid}/messages", json={"content": "Let's brainstorm AI evals"})

        conv_res = client.post(
            f"/api/threads/{cid}/convert-to-series",
            json={
                "series_niche": "AI Evals",
                "series_audience": "ML Engineers",
                "series_total_days": 10,
            },
        )
        assert conv_res.status_code == 200
        converted = conv_res.json()
        assert converted["mode"] == "series"
        assert converted["series_niche"] == "AI Evals"
        assert converted["series_total_days"] == 10
        assert len(client.get(f"/api/threads/{cid}/messages").json()) >= 2


def test_phase5_series_re_research_preserves_day_and_enforces_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Series posts auto-assign day_number, preserve it on re_research, and normalize drifted Day X/N."""
    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        lower = prompt_text.lower()

        if "intent classifier" in lower:
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "Circuit Breakers",
                    "instructions": "",
                    "needs_research": False,
                    "target_post_id": None,
                }
            )
        if "web search queries" in lower:
            return json.dumps(["circuit breaker pattern microservices"])
        if "distill the search results" in lower:
            return "- Open circuits shed failing downstream calls quickly [1]."
        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})
        if "write a high-craft linkedin post" in lower:
            if "day=2/" in lower and "research" in lower and "[1]" in prompt_text:
                # Deliberately emit wrong Day 5/100 marker to verify deterministic enforcement
                return (
                    "Day 5/100: Circuit breakers isolate cascading downstream failures.\n\n"
                    "Open circuits shed failing calls quickly [1].\n\n"
                    "Where do you set your failure threshold?\n\n"
                    "#Backend #Resilience #Architecture"
                )
            return (
                "Series foundational post about idempotent APIs and clean retries.\n\n"
                "Always pair exponential backoff with jitter and idempotency keys.\n\n"
                "How do you prevent duplicate writes?\n\n"
                "#Backend #APIs #Engineering"
            )
        return "Circuit breakers and idempotency."

    for mod in (
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.research.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.save_memory.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-key")
    from app.config import get_settings

    get_settings.cache_clear()

    import httpx
    import respx

    with respx.mock(assert_all_called=False) as mock_http:
        mock_http.post("https://api.tavily.com/search").mock(
            return_value=httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Circuit Breaker Pattern",
                            "url": "https://example.com/cb",
                            "content": "Circuit breakers stop cascading failures.",
                        }
                    ]
                },
            )
        )

        with _make_test_client(tmp_path / "series_day.db", tmp_path / "cp.db") as client:
            thread = client.post(
                "/api/threads",
                json={
                    "mode": "series",
                    "title": "100 Days of Backend",
                    "series_niche": "Backend",
                    "series_audience": "Engineers",
                    "series_total_days": 100,
                },
            ).json()
            tid = thread["id"]

            # Day 1 generated via new_post -> auto-assigned day_number = 1, then approved
            client.post(f"/api/threads/{tid}/messages", json={"content": "Write a post on idempotency"})
            st1 = client.get(f"/api/threads/{tid}/state").json()
            p1_id = st1["current_post"]["id"]
            assert st1["current_post"]["day_number"] == 1
            assert "Day 1/100" in st1["interrupt_payload"]["draft"]

            client.post(f"/api/threads/{tid}/resume", json={"action": "save_only"})

            # Day 2 generated via new_post -> auto-assigned day_number = 2
            client.post(f"/api/threads/{tid}/messages", json={"content": "Write a post on circuit breakers"})
            st2 = client.get(f"/api/threads/{tid}/state").json()
            p2_id = st2["current_post"]["id"]
            assert p2_id != p1_id
            assert st2["current_post"]["day_number"] == 2
            assert "Day 2/100" in st2["interrupt_payload"]["draft"]

            # User tells chat "research" while Day 2 is pending -> re_research updates Day 2, enforces Day 2/100
            client.post(f"/api/threads/{tid}/messages", json={"content": "research this with fresh sources"})
            st3 = client.get(f"/api/threads/{tid}/state").json()
            assert st3["current_post"]["id"] == p2_id
            assert st3["current_post"]["day_number"] == 2
            assert "Day 2/100" in st3["interrupt_payload"]["draft"]
            assert "Day 5/100" not in st3["interrupt_payload"]["draft"]
            assert len(st3["current_post"]["sources"]) >= 1

            # Older approved Day 1 post stays intact in /posts
            all_posts = {p["id"]: p for p in client.get(f"/api/threads/{tid}/posts").json()}
            assert all_posts[p1_id]["status"] == "approved"
            assert "idempotency" in (all_posts[p1_id]["final_text"] or "").lower()

    get_settings.cache_clear()
