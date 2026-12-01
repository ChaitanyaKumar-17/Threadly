"""Human-in-the-loop interrupt node for reviewing, editing, or approving drafts."""

from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt
from sqlalchemy import select

from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.models import Draft, Post, utcnow_iso


def human_review(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Pause graph execution for explicit human review and handle resumed edits/rejection."""
    draft_text = state.get("draft", "")
    decision = interrupt(
        {
            "type": "draft_review",
            "post_id": state.get("current_post_id"),
            "draft": draft_text,
            "draft_version": state.get("draft_version", 1),
            "sources": state.get("sources", []),
            "critique": state.get("critique"),
            "char_count": len(draft_text),
            "char_limit": 3000,
        }
    )

    decision_dict = dict(decision) if isinstance(decision, dict) else {"action": "reject"}
    action = str(decision_dict.get("action") or "reject")
    edited_text = decision_dict.get("text")
    final_draft = str(edited_text) if isinstance(edited_text, str) and edited_text.strip() else draft_text
    post_id = state.get("current_post_id")
    thread_id = state["thread_id"]
    draft_version = state.get("draft_version", 1)

    with node_db_session(config) as db:
        post = (
            db.scalar(select(Post).where(Post.id == post_id, Post.thread_id == thread_id))
            if post_id
            else None
        )
        if post is not None:
            now = utcnow_iso()
            if isinstance(edited_text, str) and edited_text.strip():
                latest_draft = db.scalar(
                    select(Draft)
                    .where(Draft.post_id == post.id)
                    .order_by(Draft.version.desc())
                    .limit(1)
                )
                if latest_draft is None or latest_draft.text.strip() != final_draft.strip():
                    draft_version = (latest_draft.version if latest_draft else 0) + 1
                    db.add(
                        Draft(
                            post_id=post.id,
                            version=draft_version,
                            text=final_draft,
                            origin="human_edit",
                            feedback=decision_dict.get("feedback"),
                            created_at=now,
                        )
                    )
                    post.final_text = final_draft
                    post.updated_at = now
                else:
                    draft_version = latest_draft.version
            if action == "reject":
                post.status = "rejected"
                post.updated_at = now
            db.commit()

    updates: dict[str, Any] = {
        "human_decision": decision_dict,
        "draft": final_draft,
        "draft_version": draft_version,
    }
    if action in ("regenerate", "re_research", "update"):
        updates["revision_count"] = 0
    if action == "reject":
        updates["assistant_reply"] = "Draft rejected. Let me know if you want to try a different angle."
    return updates
