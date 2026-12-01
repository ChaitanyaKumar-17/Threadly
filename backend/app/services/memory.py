"""Thread-isolated memory services: profile loading, FTS5 retrieval, and post persistence."""

import json
import re
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.settings import DEFAULT_SETTING_VALUES, _load_db_settings
from app.config import get_settings
from app.models import Message, Post, Thread, utcnow_iso


def load_thread_profile(db: Session, thread: Thread) -> dict[str, Any]:
    """Merge global configuration defaults with thread-level overrides."""
    env = get_settings()
    stored = _load_db_settings(db)
    return {
        "mode": thread.mode,
        "tone": thread.tone or stored.get("default_tone") or DEFAULT_SETTING_VALUES["default_tone"],
        "style_guide": (
            thread.style_guide
            or stored.get("default_style_guide")
            or DEFAULT_SETTING_VALUES["default_style_guide"]
        ),
        "default_hashtags": (
            stored.get("default_hashtags") or DEFAULT_SETTING_VALUES["default_hashtags"]
        ),
        "emoji_policy": stored.get("emoji_policy") or DEFAULT_SETTING_VALUES["emoji_policy"],
        "series_marker_format": (
            stored.get("series_marker_format") or DEFAULT_SETTING_VALUES["series_marker_format"]
        ),
        "llm_model": stored.get("llm_model") or env.LLM_MODEL,
        "llm_fast_model": stored.get("llm_fast_model") or env.LLM_FAST_MODEL,
        "series_niche": thread.series_niche,
        "series_audience": thread.series_audience,
        "series_total_days": thread.series_total_days,
        "series_outline_json": thread.series_outline_json,
    }


def load_recent_thread_messages(
    db: Session, thread_id: int, limit: int = 20
) -> list[dict[str, Any]]:
    """Return the last N messages strictly scoped to thread_id."""
    rows = db.scalars(
        select(Message)
        .where(Message.thread_id == thread_id)
        .order_by(Message.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "post_id": m.post_id,
            "created_at": m.created_at,
        }
        for m in reversed(rows)
    ]


def load_recent_thread_posts(
    db: Session, thread_id: int, limit: int = 7
) -> list[dict[str, Any]]:
    """Return last N approved/published posts strictly scoped to thread_id."""
    rows = db.scalars(
        select(Post)
        .where(
            Post.thread_id == thread_id,
            Post.status.in_(("approved", "published")),
        )
        .order_by(Post.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": p.id,
            "day_number": p.day_number,
            "topic": p.topic or "",
            "summary": p.summary or (p.final_text or "")[:240],
            "status": p.status,
        }
        for p in reversed(rows)
    ]


def query_thread_fts(
    db: Session, thread_id: int, query_text: str, limit: int = 3
) -> list[dict[str, Any]]:
    """Search FTS5 strictly filtered by thread_id and return matching posts."""
    tokens = re.findall(r"[A-Za-z0-9_]{2,}", query_text)
    if not tokens:
        return []
    fts_expr = " OR ".join(f'"{t}"' for t in tokens[:8])
    rows = db.execute(
        text(
            "SELECT ref_id, content FROM search_index "
            "WHERE thread_id = :tid AND kind = 'post' AND search_index MATCH :q "
            "ORDER BY bm25(search_index) LIMIT :lim"
        ),
        {"tid": thread_id, "q": fts_expr, "lim": limit},
    ).fetchall()

    results: list[dict[str, Any]] = []
    for ref_id, content in rows:
        post = db.scalar(
            select(Post).where(Post.id == int(ref_id), Post.thread_id == thread_id)
        )
        if post is not None:
            results.append(
                {
                    "id": post.id,
                    "day_number": post.day_number,
                    "topic": post.topic or "",
                    "summary": post.summary or content[:240],
                }
            )
    return results


def index_search_item(
    db: Session, *, thread_id: int, kind: str, ref_id: int, content: str
) -> None:
    """Replace and insert an FTS5 row tagged with thread_id."""
    db.execute(
        text(
            "DELETE FROM search_index WHERE thread_id = :tid AND kind = :kind AND ref_id = :rid"
        ),
        {"tid": thread_id, "kind": kind, "rid": ref_id},
    )
    if content.strip():
        db.execute(
            text(
                "INSERT INTO search_index (content, kind, thread_id, ref_id) "
                "VALUES (:content, :kind, :tid, :rid)"
            ),
            {"content": content, "kind": kind, "tid": thread_id, "rid": ref_id},
        )


def save_post_memory_record(
    db: Session,
    *,
    thread_id: int,
    post_id: int,
    final_text: str,
    summary: str,
    sources: list[dict[str, Any]],
    status: str,
    linkedin_urn: str | None = None,
    linkedin_url: str | None = None,
) -> Post:
    """Persist approved/published post data and update FTS index strictly for thread_id."""
    post = db.scalar(select(Post).where(Post.id == post_id, Post.thread_id == thread_id))
    if post is None:
        raise ValueError(f"Post {post_id} not found in thread {thread_id}")

    now = utcnow_iso()
    post.final_text = final_text
    post.summary = summary
    post.sources_json = json.dumps(sources)
    post.status = status
    if linkedin_urn:
        post.linkedin_urn = linkedin_urn
        post.linkedin_url = linkedin_url
        post.published_at = now
    post.updated_at = now

    index_content = f"{post.topic or ''}\n{summary}\n{final_text}".strip()
    index_search_item(
        db, thread_id=thread_id, kind="post", ref_id=post.id, content=index_content
    )
    db.commit()
    db.refresh(post)
    return post
