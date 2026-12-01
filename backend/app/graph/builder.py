"""Compiles the Threadly LangGraph state machine with SQLite checkpointing."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph

from app.config import get_settings
from app.graph.nodes.chat_reply import chat_reply
from app.graph.nodes.critique import critique
from app.graph.nodes.draft import draft
from app.graph.nodes.human_review import human_review
from app.graph.nodes.load_context import load_context
from app.graph.nodes.plan_series import plan_series
from app.graph.nodes.plan_topic import plan_topic
from app.graph.nodes.publish import publish
from app.graph.nodes.research import research
from app.graph.nodes.route_intent import route_intent
from app.graph.nodes.save_memory import save_memory
from app.graph.nodes.summarize_if_needed import summarize_if_needed
from app.graph.state import ThreadState


def route_after_intent(state: ThreadState) -> str:
    """Route graph execution based on classified user intent."""
    intent = state.get("intent") or {}
    intent_type = intent.get("type", "chat")
    mode = state.get("mode", "chat")

    if intent_type in ("chat", "publish_request"):
        return "chat_reply"
    if intent_type == "plan_series" and mode == "series":
        return "plan_series"
    if intent_type == "next_day" and mode == "series":
        return "plan_topic"
    if intent_type == "re_research":
        return "research"
    if intent_type == "revise_post":
        return "draft"
    if intent_type == "new_post":
        return "research" if intent.get("needs_research", True) else "draft"
    return "chat_reply"


def route_after_critique(state: ThreadState) -> str:
    """Loop back to draft up to 2 times if critique fails, otherwise pause for human_review."""
    critique_res = state.get("critique") or {}
    passed = bool(critique_res.get("passed", True))
    revisions = int(state.get("revision_count", 0))
    if not passed and revisions < 2:
        return "draft"
    return "human_review"


def route_decision(state: ThreadState) -> str:
    """Route after human_review interrupt based on the human's decision."""
    decision = state.get("human_decision") or {}
    action = str(decision.get("action") or "reject")
    if action == "approve":
        return "publish"
    if action == "save_only":
        return "save_memory"
    if action in ("regenerate", "update"):
        return "draft"
    if action == "re_research":
        return "research"
    return END


def build_state_graph() -> StateGraph[ThreadState]:
    """Construct the Threadly StateGraph definition."""
    builder = StateGraph(ThreadState)

    builder.add_node("load_context", load_context)
    builder.add_node("route_intent", route_intent)
    builder.add_node("chat_reply", chat_reply)
    builder.add_node("plan_series", plan_series)
    builder.add_node("plan_topic", plan_topic)
    builder.add_node("research", research)
    builder.add_node("draft", draft)
    builder.add_node("critique", critique)
    builder.add_node("human_review", human_review)
    builder.add_node("publish", publish)
    builder.add_node("save_memory", save_memory)
    builder.add_node("summarize_if_needed", summarize_if_needed)

    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "route_intent")

    builder.add_conditional_edges(
        "route_intent",
        route_after_intent,
        {
            "chat_reply": "chat_reply",
            "plan_series": "plan_series",
            "plan_topic": "plan_topic",
            "research": "research",
            "draft": "draft",
        },
    )

    builder.add_edge("chat_reply", "summarize_if_needed")
    builder.add_edge("plan_series", "summarize_if_needed")
    builder.add_edge("plan_topic", "research")
    builder.add_edge("research", "draft")
    builder.add_edge("draft", "critique")

    builder.add_conditional_edges(
        "critique",
        route_after_critique,
        {
            "draft": "draft",
            "human_review": "human_review",
        },
    )

    builder.add_conditional_edges(
        "human_review",
        route_decision,
        {
            "publish": "publish",
            "save_memory": "save_memory",
            "draft": "draft",
            "research": "research",
            END: END,
        },
    )

    builder.add_edge("publish", "save_memory")
    builder.add_edge("save_memory", "summarize_if_needed")
    builder.add_edge("summarize_if_needed", END)

    return builder


def compile_graph(checkpointer: BaseCheckpointSaver[Any]) -> Any:
    """Compile the Threadly graph with the provided checkpointer."""
    return build_state_graph().compile(checkpointer=checkpointer)


@asynccontextmanager
async def open_compiled_graph(
    checkpoint_db_path: Path | None = None,
) -> AsyncIterator[Any]:
    """Open an AsyncSqliteSaver checkpointer and yield a compiled graph."""
    db_path = checkpoint_db_path or get_settings().resolved_checkpoint_db
    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(db_path)) as saver:
        yield compile_graph(saver)
