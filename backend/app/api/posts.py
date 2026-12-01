"""Post listing, detail, editing, and draft version history endpoints."""

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.images import serialize_image
from app.api.threads import _get_thread_or_404
from app.db import get_db
from app.models import Draft, Image, Post, utcnow_iso
from app.schemas import DraftOut, PostOut, PostUpdate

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
