"""Select the next topic in a series thread avoiding repetition with past posts."""

from typing import Any

from langchain_core.runnables import RunnableConfig

from app.graph.state import ThreadState


async def plan_topic(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Select next day number and topic for a series thread (expanded in Phase 5)."""
    recent = state.get("recent_posts", [])
    max_day = max((int(p["day_number"]) for p in recent if p.get("day_number")), default=0)
    next_day = max_day + 1
    niche = (state.get("thread_profile") or {}).get("series_niche") or "Series topic"
    topic = state.get("topic") or f"{niche} — Day {next_day}"
    return {
        "day_number": next_day,
        "topic": topic,
    }
