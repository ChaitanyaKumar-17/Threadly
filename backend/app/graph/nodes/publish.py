"""Publish approved post to LinkedIn with strict HITL confirmation and dry-run support."""

from typing import Any

from langchain_core.runnables import RunnableConfig
from sqlalchemy import select

from app.api.settings import _load_db_settings
from app.config import get_settings
from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.models import Image, Post, utcnow_iso
from app.services.linkedin import publish_post_to_linkedin


async def publish(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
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
        if post is not None and post.linkedin_urn and not post.linkedin_urn.startswith("urn:li:share:dryrun-"):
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

        images = (
            db.scalars(
                select(Image)
                .where(Image.post_id == post.id)
                .order_by(Image.position.asc(), Image.id.asc())
            ).all()
            if post is not None
            else []
        )

        try:
            urn, url = await publish_post_to_linkedin(
                db, text=draft_text, images=list(images)
            )
        except Exception:
            if post is not None:
                post.status = "approved"
                post.final_text = draft_text
                post.updated_at = utcnow_iso()
                db.commit()
            raise

    return {
        "publish_result": {
            "urn": urn,
            "url": url,
            "dry_run": False,
        }
    }
