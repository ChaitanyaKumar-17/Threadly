"""Thread CRUD API endpoints."""

import json
import sqlite3
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Draft, Image, Message, Post, Thread, utcnow_iso
from app.schemas import (
    ConvertToSeriesRequest,
    OutlineUpdate,
    ThreadCreate,
    ThreadOut,
    ThreadUpdate,
)
from app.services.memory import (
    CONVERSATION_WINDOW,
    POSTS_WINDOW,
    _set_meta_int,
    cleanup_thread_meta_keys,
    index_search_item,
)

router = APIRouter(prefix="/threads", tags=["threads"])


def _serialize_thread(db: Session, thread: Thread) -> ThreadOut:
    """Convert a Thread ORM object into ThreadOut with summary counts."""
    posts_count = db.scalar(
        select(func.count(Post.id)).where(Post.thread_id == thread.id)
    ) or 0
    pending_count = db.scalar(
        select(func.count(Post.id)).where(
            Post.thread_id == thread.id, Post.status == "in_review"
        )
    ) or 0
    current_day = (
        db.scalar(
            select(func.max(Post.day_number)).where(
                Post.thread_id == thread.id, Post.day_number.is_not(None)
            )
        )
        if thread.mode == "series"
        else None
    )

    return ThreadOut(
        id=thread.id,
        lg_thread_id=thread.lg_thread_id,
        title=thread.title,
        mode="series" if thread.mode == "series" else "chat",
        pinned=bool(thread.pinned),
        archived=bool(thread.archived),
        tone=thread.tone,
        style_guide=thread.style_guide,
        series_niche=thread.series_niche,
        series_audience=thread.series_audience,
        series_total_days=thread.series_total_days,
        series_outline_json=thread.series_outline_json,
        conversation_summary=thread.conversation_summary,
        posts_summary=thread.posts_summary,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        has_pending_review=pending_count > 0,
        current_day=current_day,
        posts_count=posts_count,
    )


def _get_thread_or_404(db: Session, thread_id: int) -> Thread:
    """Return Thread by id or raise 404."""
    thread = db.get(Thread, thread_id)
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")
    return thread


def _delete_checkpoints_for_thread(lg_thread_id: str) -> None:
    """Delete LangGraph SQLite checkpoint rows for a thread if checkpoint DB exists."""
    checkpoint_db = get_settings().resolved_checkpoint_db
    if not checkpoint_db.exists():
        return
    with sqlite3.connect(checkpoint_db) as conn:
        existing_tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        for table in ("checkpoints", "writes", "checkpoint_blobs", "checkpoint_writes"):
            if table in existing_tables:
                conn.execute(f"DELETE FROM {table} WHERE thread_id = ?", (lg_thread_id,))
        conn.commit()


@router.get("", response_model=list[ThreadOut])
def list_threads(
    archived: bool | None = Query(default=False),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ThreadOut]:
    """List threads ordered by pinned then recently updated."""
    stmt = select(Thread)
    if archived is not None:
        stmt = stmt.where(Thread.archived == (1 if archived else 0))

    if q and q.strip():
        needle = f"%{q.strip()}%"
        fts_rows = db.execute(
            text("SELECT DISTINCT thread_id FROM search_index WHERE search_index MATCH :q"),
            {"q": f'"{q.strip().replace(chr(34), "")}"*'},
        ).fetchall()
        matched_ids = [int(row[0]) for row in fts_rows if row[0] is not None]
        filters = [
            Thread.title.ilike(needle),
            Thread.series_niche.ilike(needle),
            Thread.series_audience.ilike(needle),
        ]
        if matched_ids:
            filters.append(Thread.id.in_(matched_ids))
        stmt = stmt.where(or_(*filters))

    stmt = stmt.order_by(Thread.pinned.desc(), Thread.updated_at.desc(), Thread.id.desc())
    threads = db.scalars(stmt).all()
    return [_serialize_thread(db, t) for t in threads]


@router.post("", response_model=ThreadOut, status_code=status.HTTP_201_CREATED)
def create_thread(payload: ThreadCreate, db: Session = Depends(get_db)) -> ThreadOut:
    """Create a new Quick-post or Series thread."""
    now = utcnow_iso()
    default_title = (
        payload.title.strip()
        if payload.title and payload.title.strip()
        else (
            payload.series_niche.strip()
            if payload.mode == "series" and payload.series_niche and payload.series_niche.strip()
            else ("New series" if payload.mode == "series" else "New quick post")
        )
    )

    thread = Thread(
        lg_thread_id=str(uuid.uuid4()),
        title=default_title[:255],
        mode=payload.mode,
        pinned=0,
        archived=0,
        tone=payload.tone,
        style_guide=payload.style_guide,
        series_niche=payload.series_niche,
        series_audience=payload.series_audience,
        series_total_days=payload.series_total_days,
        created_at=now,
        updated_at=now,
    )
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return _serialize_thread(db, thread)


@router.get("/{thread_id}", response_model=ThreadOut)
def get_thread(thread_id: int, db: Session = Depends(get_db)) -> ThreadOut:
    """Return a single thread by ID."""
    thread = _get_thread_or_404(db, thread_id)
    return _serialize_thread(db, thread)


@router.patch("/{thread_id}", response_model=ThreadOut)
def update_thread(
    thread_id: int, payload: ThreadUpdate, db: Session = Depends(get_db)
) -> ThreadOut:
    """Rename, pin, archive, or update thread overrides/series settings."""
    thread = _get_thread_or_404(db, thread_id)
    updates = payload.model_dump(exclude_unset=True)

    for field, value in updates.items():
        if field == "title" and isinstance(value, str):
            value = value.strip()
        elif field in ("pinned", "archived") and value is not None:
            value = 1 if value else 0
        setattr(thread, field, value)

    thread.updated_at = utcnow_iso()
    db.commit()
    db.refresh(thread)
    return _serialize_thread(db, thread)


@router.post("/{thread_id}/fork", response_model=ThreadOut, status_code=status.HTTP_201_CREATED)
def fork_thread(thread_id: int, db: Session = Depends(get_db)) -> ThreadOut:
    """Fork a thread's messages, summaries, and posts into an independent thread."""
    source = _get_thread_or_404(db, thread_id)
    now = utcnow_iso()

    forked = Thread(
        lg_thread_id=str(uuid.uuid4()),
        title=f"Fork of {source.title}"[:255],
        mode=source.mode,
        pinned=0,
        archived=0,
        tone=source.tone,
        style_guide=source.style_guide,
        series_niche=source.series_niche,
        series_audience=source.series_audience,
        series_total_days=source.series_total_days,
        series_outline_json=source.series_outline_json,
        conversation_summary=source.conversation_summary,
        posts_summary=source.posts_summary,
        created_at=now,
        updated_at=now,
    )
    db.add(forked)
    db.flush()

    source_posts = db.scalars(
        select(Post).where(Post.thread_id == source.id).order_by(Post.id.asc())
    ).all()
    post_id_map: dict[int, int] = {}
    copied_approved_posts: list[Post] = []

    for old_post in source_posts:
        new_status = "approved" if old_post.status == "published" else (
            "drafting" if old_post.status == "in_review" else old_post.status
        )
        new_post = Post(
            thread_id=forked.id,
            day_number=old_post.day_number,
            topic=old_post.topic,
            status=new_status,
            final_text=old_post.final_text,
            summary=old_post.summary,
            sources_json=old_post.sources_json,
            linkedin_urn=None,
            linkedin_url=None,
            published_at=None,
            created_at=old_post.created_at,
            updated_at=now,
        )
        db.add(new_post)
        db.flush()
        post_id_map[old_post.id] = new_post.id
        if new_post.status in ("approved", "published"):
            copied_approved_posts.append(new_post)

        old_drafts = db.scalars(
            select(Draft).where(Draft.post_id == old_post.id).order_by(Draft.version.asc())
        ).all()
        for old_draft in old_drafts:
            db.add(
                Draft(
                    post_id=new_post.id,
                    version=old_draft.version,
                    text=old_draft.text,
                    origin=old_draft.origin,
                    feedback=old_draft.feedback,
                    created_at=old_draft.created_at,
                )
            )

        if new_post.final_text or new_post.summary:
            index_search_item(
                db,
                thread_id=forked.id,
                kind="post",
                ref_id=new_post.id,
                content=f"{new_post.topic or ''}\n{new_post.summary or ''}\n{new_post.final_text or ''}".strip(),
            )

    source_messages = db.scalars(
        select(Message).where(Message.thread_id == source.id).order_by(Message.id.asc())
    ).all()
    copied_messages: list[Message] = []
    for old_msg in source_messages:
        new_meta = old_msg.meta_json
        if new_meta and old_msg.post_id in post_id_map:
            try:
                parsed_meta = json.loads(new_meta)
                if isinstance(parsed_meta, dict) and "post_id" in parsed_meta:
                    parsed_meta["post_id"] = post_id_map[old_msg.post_id]
                    new_meta = json.dumps(parsed_meta)
            except json.JSONDecodeError:
                pass

        new_msg = Message(
            thread_id=forked.id,
            post_id=post_id_map.get(old_msg.post_id) if old_msg.post_id else None,
            role=old_msg.role,
            content=old_msg.content,
            meta_json=new_meta,
            created_at=old_msg.created_at,
        )
        db.add(new_msg)
        db.flush()
        copied_messages.append(new_msg)
        index_search_item(
            db,
            thread_id=forked.id,
            kind="message",
            ref_id=new_msg.id,
            content=new_msg.content,
        )

    if source.conversation_summary and len(copied_messages) > CONVERSATION_WINDOW:
        _set_meta_int(
            db,
            f"_meta:thread:{forked.id}:conv_until",
            copied_messages[-CONVERSATION_WINDOW - 1].id,
        )
    if source.posts_summary and len(copied_approved_posts) > POSTS_WINDOW:
        _set_meta_int(
            db,
            f"_meta:thread:{forked.id}:posts_until",
            copied_approved_posts[-POSTS_WINDOW - 1].id,
        )

    db.commit()
    db.refresh(forked)
    return _serialize_thread(db, forked)


@router.put("/{thread_id}/outline", response_model=ThreadOut)
def update_series_outline(
    thread_id: int, payload: OutlineUpdate, db: Session = Depends(get_db)
) -> ThreadOut:
    """Save the user-edited series outline JSON on a series thread."""
    thread = _get_thread_or_404(db, thread_id)
    if thread.mode != "series":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Outline can only be saved on series threads.",
        )

    normalized = [
        {"day": item.day, "topic": item.topic.strip(), "angle": item.angle.strip()}
        for item in sorted(payload.items, key=lambda x: x.day)
    ]
    thread.series_outline_json = json.dumps(normalized)
    thread.updated_at = utcnow_iso()
    db.commit()
    db.refresh(thread)
    return _serialize_thread(db, thread)


@router.post("/{thread_id}/convert-to-series", response_model=ThreadOut)
def convert_to_series(
    thread_id: int, payload: ConvertToSeriesRequest, db: Session = Depends(get_db)
) -> ThreadOut:
    """Convert a Quick-post thread into a Series thread while preserving its memory."""
    thread = _get_thread_or_404(db, thread_id)
    thread.mode = "series"
    thread.series_niche = payload.series_niche.strip()
    thread.series_audience = (
        payload.series_audience.strip() if payload.series_audience else None
    )
    thread.series_total_days = payload.series_total_days
    if payload.tone is not None:
        thread.tone = payload.tone.strip() or None
    thread.updated_at = utcnow_iso()
    db.commit()
    db.refresh(thread)
    return _serialize_thread(db, thread)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thread(thread_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a thread and cascade to messages, posts, drafts, images, FTS rows, and checkpoints."""
    thread = _get_thread_or_404(db, thread_id)
    lg_thread_id = thread.lg_thread_id

    image_paths = db.scalars(
        select(Image.path).where(Image.thread_id == thread_id)
    ).all()

    db.execute(text("DELETE FROM search_index WHERE thread_id = :tid"), {"tid": thread_id})
    cleanup_thread_meta_keys(db, thread_id)
    db.delete(thread)
    db.commit()

    upload_root = get_settings().resolved_upload_dir.resolve()
    for raw_path in image_paths:
        try:
            candidate = Path(raw_path).resolve()
            if candidate.is_relative_to(upload_root) and candidate.is_file():
                candidate.unlink()
        except OSError:
            pass

    _delete_checkpoints_for_thread(lg_thread_id)
