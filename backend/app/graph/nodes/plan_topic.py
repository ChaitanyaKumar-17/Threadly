"""Select the next topic in a series thread avoiding repetition with past posts."""

import json
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from sqlalchemy import select

from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.models import Post
from app.services.llm import invoke_llm
from app.services.memory import query_thread_fts


async def plan_topic(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Choose the next day number and topic from the series outline or LLM, avoiding overlap."""
    thread_id = state["thread_id"]
    profile = state.get("thread_profile", {})
    intent = dict(state.get("intent") or {})

    with node_db_session(config) as db:
        existing_days = db.scalars(
            select(Post.day_number).where(
                Post.thread_id == thread_id,
                Post.day_number.is_not(None),
                Post.status != "rejected",
            )
        ).all()

    max_day = max((int(d) for d in existing_days if d is not None), default=0)
    next_day = max_day + 1

    outline_item: dict[str, Any] | None = None
    raw_outline = profile.get("series_outline_json")
    if raw_outline:
        try:
            outline = json.loads(raw_outline)
            if isinstance(outline, list):
                for item in outline:
                    if isinstance(item, dict) and int(item.get("day", -1)) == next_day:
                        outline_item = item
                        break
        except (json.JSONDecodeError, TypeError, ValueError):
            outline_item = None

    if outline_item:
        topic = str(outline_item.get("topic") or f"Day {next_day}").strip()
        angle = str(outline_item.get("angle") or "").strip()
        if angle:
            existing_inst = str(intent.get("instructions") or "").strip()
            intent["instructions"] = (
                f"{existing_inst}\nPlanned Day {next_day} angle: {angle}".strip()
            )
    else:
        niche = profile.get("series_niche") or "Series"
        audience = profile.get("series_audience") or "Practitioners"
        recent_posts = state.get("recent_posts", [])
        covered = "\n".join(
            f"- Day {p.get('day_number')}: {p.get('topic')} ({p.get('summary')})"
            for p in recent_posts
        ) or "(none yet)"
        posts_summary = state.get("posts_summary") or "(none)"

        prompt = (
            f"Choose ONE fresh, distinct topic and angle for Day {next_day} of a LinkedIn series.\n"
            f"Niche: {niche}\nAudience: {audience}\n"
            f"Older posts summary: {posts_summary}\n"
            f"Recent posts (DO NOT repeat these angles):\n{covered}\n\n"
            "Return JSON only: {\"topic\": \"...\", \"angle\": \"...\"}"
        )
        topic = f"{niche} — Day {next_day}"
        try:
            raw = await invoke_llm(
                "fast",
                [HumanMessage(content=prompt)],
                fast_model_override=profile.get("llm_fast_model"),
            )
            cleaned = raw.strip().strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict) and parsed.get("topic"):
                topic = str(parsed["topic"]).strip()
                angle = str(parsed.get("angle") or "").strip()
                if angle:
                    intent["instructions"] = (
                        f"{intent.get('instructions', '')}\nAngle: {angle}".strip()
                    )
        except Exception:
            pass

    intent["topic"] = topic

    with node_db_session(config) as db:
        related_posts = query_thread_fts(db, thread_id, topic, limit=3)

    return {
        "day_number": next_day,
        "topic": topic,
        "intent": intent,
        "related_posts": related_posts or state.get("related_posts", []),
        "critique": {"passed": True, "issues": []},
        "revision_count": 0,
    }
