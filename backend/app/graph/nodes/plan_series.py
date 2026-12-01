"""Generate or revise structured N-day series outlines."""

from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from app.graph.state import ThreadState


async def plan_series(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Placeholder series outline planner (fully implemented in Phase 5)."""
    reply = (
        "Series outline planning will be expanded in Phase 5. "
        "For now, tell me any specific post topic to draft!"
    )
    return {
        "assistant_reply": reply,
        "messages": [AIMessage(content=reply)],
    }
