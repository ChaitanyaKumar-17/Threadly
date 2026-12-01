"""Compress older thread messages/posts into summaries and auto-title threads."""

from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.models import Thread, utcnow_iso
from app.services.llm import invoke_llm
from app.services.memory import (
    load_recent_thread_messages,
    maybe_compress_conversation_memory,
    maybe_compress_posts_memory,
)

DEFAULT_TITLES = {"New quick post", "New series"}


async def summarize_if_needed(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Compress older conversation/post history if over threshold and auto-title threads."""
    thread_id = state["thread_id"]
    profile = state.get("thread_profile", {})
    fast_model = profile.get("llm_fast_model")

    updates: dict[str, Any] = {}
    with node_db_session(config) as db:
        thread = db.get(Thread, thread_id)
        if thread is None:
            return updates

        if thread.title in DEFAULT_TITLES:
            messages = load_recent_thread_messages(db, thread_id, limit=6)
            first_user = next((m["content"] for m in messages if m["role"] == "user"), "")
            if first_user:
                new_title = first_user.strip().splitlines()[0][:60]
                try:
                    raw = await invoke_llm(
                        "fast",
                        [
                            HumanMessage(
                                content=(
                                    "Create a concise 3-6 word thread title (plain text, no quotes) "
                                    f"for this user request:\n{first_user[:400]}"
                                )
                            )
                        ],
                        fast_model_override=fast_model,
                    )
                    candidate = raw.strip().strip('"').strip("'")
                    if candidate:
                        new_title = candidate[:80]
                except Exception:
                    pass
                thread.title = new_title
                thread.updated_at = utcnow_iso()
                db.commit()
                updates["topic"] = state.get("topic") or new_title

        conv_compressed = await maybe_compress_conversation_memory(
            db, thread, fast_model_override=fast_model
        )
        posts_compressed = await maybe_compress_posts_memory(
            db, thread, fast_model_override=fast_model
        )
        if conv_compressed:
            updates["conversation_summary"] = thread.conversation_summary
        if posts_compressed:
            updates["posts_summary"] = thread.posts_summary

    return updates
