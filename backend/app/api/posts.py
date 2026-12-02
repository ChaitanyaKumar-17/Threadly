"""Post listing, detail, editing, and draft version history endpoints."""

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.images import serialize_image
from app.api.settings import _load_db_settings
from app.api.threads import _get_thread_or_404
from app.config import get_settings
from app.db import get_db
from app.models import Draft, Image, Message, Post, utcnow_iso
from app.schemas import DraftOut, PostOut, PostPublishOut, PostPublishRequest, PostUpdate
from app.services.linkedin import LinkedInError, publish_post_to_linkedin

router = APIRouter(tags=["posts"])


def serialize_post(db: Session, post: Post) -> PostOut:
    """Convert a Post ORM object and its Draft & Image rows into PostOut."""
    draft_rows = db.scalars(
        select(Draft).where(Draft.post_id == post.id).order_by(Draft.version.asc())
    ).all()
    image_rows = db.scalars(
        select(Image)
        .where(Image.post_id == post.id)
        .order_by(Image.position.asc(), Image.id.asc())
    ).all()
    sources: list[dict[str, Any]] = []
    if post.sources_json:
        try:
            loaded = json.loads(post.sources_json)
            if isinstance(loaded, list):
                sources = loaded
        except json.JSONDecodeError:
            sources = []

    return PostOut(
        id=post.id,
        thread_id=post.thread_id,
        day_number=post.day_number,
        topic=post.topic,
        status=post.status,
        final_text=post.final_text,
        summary=post.summary,
        sources=sources,
        linkedin_urn=post.linkedin_urn,
        linkedin_url=post.linkedin_url,
        published_at=post.published_at,
        created_at=post.created_at,
        updated_at=post.updated_at,
        drafts=[DraftOut.model_validate(d) for d in draft_rows],
        images=[serialize_image(img) for img in image_rows],
    )


@router.get("/threads/{thread_id}/posts", response_model=list[PostOut])
def list_thread_posts(thread_id: int, db: Session = Depends(get_db)) -> list[PostOut]:
    """List all posts scoped to a thread."""
    _get_thread_or_404(db, thread_id)
    posts = db.scalars(
        select(Post)
        .where(Post.thread_id == thread_id)
        .order_by(Post.created_at.desc(), Post.id.desc())
    ).all()
    return [serialize_post(db, p) for p in posts]


@router.get("/posts/{post_id}", response_model=PostOut)
def get_post(post_id: int, db: Session = Depends(get_db)) -> PostOut:
    """Fetch a single post with drafts and sources."""
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    return serialize_post(db, post)


@router.patch("/posts/{post_id}", response_model=PostOut)
def update_post(
    post_id: int, payload: PostUpdate, db: Session = Depends(get_db)
) -> PostOut:
    """Update post topic or save a manual human_edit draft version."""
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    now = utcnow_iso()
    if payload.topic is not None:
        post.topic = payload.topic.strip()
    if payload.final_text is not None:
        post.final_text = payload.final_text
        latest_version = db.scalar(
            select(Draft.version)
            .where(Draft.post_id == post.id)
            .order_by(Draft.version.desc())
            .limit(1)
        )
        db.add(
            Draft(
                post_id=post.id,
                version=(latest_version or 0) + 1,
                text=payload.final_text,
                origin="human_edit",
                created_at=now,
            )
        )
    post.updated_at = now
    db.commit()
    db.refresh(post)
    return serialize_post(db, post)


@router.get("/posts/{post_id}/drafts", response_model=list[DraftOut])
def list_post_drafts(post_id: int, db: Session = Depends(get_db)) -> list[DraftOut]:
    """List all draft versions for a post."""
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    drafts = db.scalars(
        select(Draft).where(Draft.post_id == post_id).order_by(Draft.version.asc())
    ).all()
    return [DraftOut.model_validate(d) for d in drafts]


@router.post("/posts/{post_id}/publish", response_model=PostPublishOut)
async def publish_saved_post(
    post_id: int, payload: PostPublishRequest, db: Session = Depends(get_db)
) -> PostPublishOut:
    """Publish a previously approved post to LinkedIn with explicit confirmation."""
    if payload.confirm_publish is not True:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit publish confirmation (confirm_publish=true) is required.",
        )

    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    if post.linkedin_urn and not post.linkedin_urn.startswith("urn:li:share:dryrun-"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Post {post.id} is already published ({post.linkedin_urn}).",
        )

    latest_draft = db.scalar(
        select(Draft).where(Draft.post_id == post.id).order_by(Draft.version.desc()).limit(1)
    )
    post_text = (post.final_text or (latest_draft.text if latest_draft else "")).strip()
    if not post_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Post has no text to publish.",
        )
    if len(post_text) > 3000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Post exceeds LinkedIn's 3,000-character limit ({len(post_text)} chars).",
        )

    stored = _load_db_settings(db)
    env = get_settings()
    dry_run_raw = stored.get("dry_run")
    dry_run = (dry_run_raw.lower() == "true") if dry_run_raw is not None else env.DRY_RUN

    now = utcnow_iso()
    if dry_run:
        if post.linkedin_urn and post.linkedin_urn.startswith("urn:li:share:dryrun-"):
            post.linkedin_urn = None
            post.linkedin_url = None
        if post.status == "published":
            post.status = "approved"
        post.final_text = post.final_text or post_text
        post.updated_at = now
        db.commit()
        db.refresh(post)
        return PostPublishOut(
            post=serialize_post(db, post),
            dry_run=True,
            message="Dry-run simulated (not posted to LinkedIn). Disable Dry Run in Settings to post live.",
        )

    images = db.scalars(
        select(Image)
        .where(Image.post_id == post.id)
        .order_by(Image.position.asc(), Image.id.asc())
    ).all()
    try:
        urn, url = await publish_post_to_linkedin(db, text=post_text, images=list(images))
    except LinkedInError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    post.status = "published"
    post.final_text = post_text
    post.linkedin_urn = urn
    post.linkedin_url = url
    post.published_at = now
    post.updated_at = now

    # Reflect published state on any existing draft_card message for this post
    cards = db.scalars(
        select(Message)
        .where(Message.thread_id == post.thread_id, Message.post_id == post.id, Message.role == "assistant")
        .order_by(Message.id.desc())
    ).all()
    for card in cards:
        if not card.meta_json:
            continue
        try:
            meta = json.loads(card.meta_json)
        except json.JSONDecodeError:
            continue
        if isinstance(meta, dict) and meta.get("type") == "draft_card":
            ver = latest_draft.version if latest_draft else int(meta.get("version") or 1)
            card.content = f"Published post (v{ver})."
            card.meta_json = json.dumps(
                {
                    "type": "draft_card",
                    "post_id": post.id,
                    "version": ver,
                    "preview": post_text[:280],
                }
            )
            break

    db.commit()
    db.refresh(post)
    return PostPublishOut(
        post=serialize_post(db, post),
        dry_run=False,
        message=f"Post published to LinkedIn: {urn}",
    )
