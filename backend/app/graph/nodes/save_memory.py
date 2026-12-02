"""Persist approved/published post, summary, sources, and FTS5 index entries."""

from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.services.llm import invoke_llm
from app.services.memory import maybe_compress_posts_memory, save_post_memory_record
from app.services.prompts import render_prompt


async def save_memory(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Summarize finalized post and persist it in SQLite + thread-scoped FTS5."""
    post_id = state.get("current_post_id")
    thread_id = state["thread_id"]
    final_text = state.get("draft", "")
    sources = state.get("sources", [])
    publish_result = state.get("publish_result") or {}
    decision = state.get("human_decision") or {}
    profile = state.get("thread_profile", {})

    summary = ""
    if final_text.strip():
        try:
            prompt = render_prompt("post_summary", post_text=final_text)
            summary = (
                await invoke_llm(
                    "fast",
                    [HumanMessage(content=prompt)],
                    fast_model_override=profile.get("llm_fast_model"),
                )
            ).strip()
        except Exception:
            summary = final_text[:240].strip()

    urn = publish_result.get("urn")
    url = publish_result.get("url")
    is_dry_run = bool(publish_result.get("dry_run")) or (
        isinstance(urn, str) and urn.startswith("urn:li:share:dryrun-")
    )
    status = "published" if urn and not is_dry_run else "approved"
    persisted_urn = None if is_dry_run else urn
    persisted_url = None if is_dry_run else url

    if post_id:
        with node_db_session(config) as db:
            save_post_memory_record(
                db,
                thread_id=thread_id,
                post_id=post_id,
                final_text=final_text,
                summary=summary,
                sources=sources,
                status=status,
                linkedin_urn=persisted_urn,
                linkedin_url=persisted_url,
            )
            from app.models import Thread

            thread = db.get(Thread, thread_id)
            if thread is not None:
                await maybe_compress_posts_memory(
                    db, thread, fast_model_override=profile.get("llm_fast_model")
                )

    if urn and not is_dry_run:
        reply = f"Post published: {urn}"
    elif is_dry_run:
        reply = "Dry-run simulated (not posted to LinkedIn). Post saved as approved."
    elif decision.get("action") == "save_only":
        reply = "Post saved as approved (not posted to LinkedIn)."
    else:
        reply = "Post saved to thread memory."

    return {
        "current_post_id": post_id,
        "assistant_reply": reply,
        "messages": [AIMessage(content=reply)],
    }
