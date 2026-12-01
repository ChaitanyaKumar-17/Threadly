"""LangGraph ThreadState definition."""

from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph.message import add_messages


class ThreadState(TypedDict, total=False):
    """Per-thread graph state persisted by LangGraph SQLite checkpointer."""

    # Identity
    thread_id: int
    mode: Literal["chat", "series"]

    # Conversation (per-thread, persisted by the checkpointer)
    messages: Annotated[list[Any], add_messages]
    conversation_summary: str

    # Routing
    intent: dict[str, Any]

    # Memory context (ALL scoped to this thread)
    thread_profile: dict[str, Any]
    posts_summary: str
    recent_posts: list[dict[str, Any]]
    related_posts: list[dict[str, Any]]

    # Current post
    current_post_id: int | None
    day_number: int | None
    topic: str

    # Research
    search_queries: list[str]
    research_notes: str
    sources: list[dict[str, Any]]

    # Drafting
    draft: str
    draft_version: int
    critique: dict[str, Any]
    revision_count: int

    # Human review / publish
    human_decision: dict[str, Any]
    publish_result: dict[str, Any]

    # Reply / UI signal shown in chat
    assistant_reply: str
    ui_action: str | None
