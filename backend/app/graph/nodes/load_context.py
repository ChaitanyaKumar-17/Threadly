"""Load thread-scoped profile, history, summaries, and FTS matches."""

from typing import Any

from langchain_core.runnables import RunnableConfig
from sqlalchemy import select

from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.models import Draft, Post, Thread
from app.services.memory import (
    load_recent_thread_messages,
    load_recent_thread_posts,
    load_thread_profile,
    maybe_compress_conversation_memory,
    query_thread_fts,
)


def _latest_user_text(messages: list[Any]) -> str:
    """Extract content of the newest human/user message in state."""
    for msg in reversed(messages):
        if isinstance(msg, dict):
            if msg.get("role") in ("user", "human"):
                return str(msg.get("content", ""))
        else:
            msg_type = getattr(msg, "type", "")
            if msg_type in ("human", "user"):
                return str(getattr(msg, "content", ""))
    return ""


async def load_context(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Load strictly thread-scoped context and memory from SQLite."""
    thread_id = state["thread_id"]
    query_text = _latest_user_text(list(state.get("messages", [])))

    with node_db_session(config) as db:
        thread = db.get(Thread, thread_id)
        if thread is None:
            raise ValueError(f"Thread {thread_id} not found")

        profile = load_thread_profile(db, thread)
        await maybe_compress_conversation_memory(
            db, thread, fast_model_override=profile.get("llm_fast_model")
        )
        recent_posts = load_recent_thread_posts(db, thread_id, limit=7)
        related_posts = (
            query_thread_fts(db, thread_id, query_text, limit=3)
            if thread.mode == "series" and query_text
            else []
        )

        # Ensure DB messages are available if graph state has no prior messages
        db_messages = load_recent_thread_messages(db, thread_id, limit=20)
        current_post_id = state.get("current_post_id")
        day_number = state.get("day_number")
        draft_text = state.get("draft", "")
        draft_version = state.get("draft_version", 0)
        topic = state.get("topic", "")

        if current_post_id is None:
            latest_post = db.scalar(
                select(Post)
                .where(
                    Post.thread_id == thread_id,
                    Post.status.in_(("drafting", "in_review")),
                )
                .order_by(Post.id.desc())
                .limit(1)
            )
            if latest_post is not None:
                current_post_id = latest_post.id
                day_number = latest_post.day_number
                topic = latest_post.topic or topic
        elif day_number is None:
            active_post = db.get(Post, current_post_id)
            if active_post is not None:
                day_number = active_post.day_number
                latest_draft = db.scalar(
                    select(Draft)
                    .where(Draft.post_id == latest_post.id)
                    .order_by(Draft.version.desc())
                    .limit(1)
                )
                if latest_draft is not None:
                    draft_text = latest_draft.text
                    draft_version = latest_draft.version

        return {
            "mode": "series" if thread.mode == "series" else "chat",
            "day_number": day_number,
            "thread_profile": profile,
            "conversation_summary": thread.conversation_summary,
            "posts_summary": thread.posts_summary,
            "recent_posts": recent_posts,
            "related_posts": related_posts,
            "current_post_id": current_post_id,
            "draft": draft_text,
            "draft_version": draft_version,
            "topic": topic,
            "ui_action": None,
            "_recent_db_messages": db_messages,  # ignored by TypedDict unless typed; kept local
        }
