"""Publish approved post to LinkedIn with strict HITL confirmation and dry-run support."""

from typing import Any

from langchain_core.runnables import RunnableConfig
from sqlalchemy import select

from app.api.settings import _load_db_settings
from app.config import get_settings
from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.models import Post


def publish(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Verify explicit human approval & confirmation, check idempotency, and publish (or dry-run)."""
    decision = state.get("human_decision") or {}
    if decision.get("action") != "approve" or decision.get("confirm_publish") is not True:
        raise PermissionError(
            "Publish refused: explicit human approval and confirm_publish=True are required."
        )

    post_id = state.get("current_post_id")
    thread_id = state["thread_id"]
    draft_text = state.get("draft", "")

    if len(draft_text) > 3000:
        raise ValueError(f"Post exceeds LinkedIn's 3,000-character limit ({len(draft_text)} chars).")

    with node_db_session(config) as db:
        post = (
            db.scalar(select(Post).where(Post.id == post_id, Post.thread_id == thread_id))
            if post_id
            else None
        )
        if post is not None and post.linkedin_urn:
            raise ValueError(
                f"Post {post.id} is already published ({post.linkedin_urn}); duplicate publish blocked."
            )

        stored = _load_db_settings(db)
        env = get_settings()
        dry_run_raw = stored.get("dry_run")
        dry_run = (dry_run_raw.lower() == "true") if dry_run_raw is not None else env.DRY_RUN

    if dry_run:
        mock_urn = f"urn:li:share:dryrun-{post_id or 0}"
        return {
            "publish_result": {
                "urn": mock_urn,
                "url": f"https://www.linkedin.com/feed/update/{mock_urn}/",
                "dry_run": True,
            }
        }

    # Real LinkedIn posting is implemented in Phase 7
    raise RuntimeError(
        "Live LinkedIn publishing will be enabled in Phase 7. Keep DRY_RUN=true for now."
    )
