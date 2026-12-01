"""Thread-isolated memory services: profile loading, FTS5 retrieval, and post persistence."""

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.settings import DEFAULT_SETTING_VALUES, _load_db_settings
from app.config import get_settings
from app.models import Message, Post, Setting, Thread, utcnow_iso
from app.services.llm import invoke_llm
from app.services.prompts import render_prompt

CONVERSATION_WINDOW = 20
CONVERSATION_MSG_THRESHOLD = 30
CONVERSATION_CHAR_THRESHOLD = 24000
POSTS_WINDOW = 7
POSTS_COUNT_THRESHOLD = 15
POSTS_CHAR_THRESHOLD = 6000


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


def _get_meta_int(db: Session, key: str) -> int:
    """Read an integer checkpoint key from the settings table."""
    row = db.get(Setting, key)
    if row and row.value:
        try:
            return int(row.value)
        except ValueError:
            return 0
    return 0


def _set_meta_int(db: Session, key: str, value: int) -> None:
    """Persist an integer checkpoint key in the settings table."""
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=str(value)))
    else:
        row.value = str(value)


def cleanup_thread_meta_keys(db: Session, thread_id: int) -> None:
    """Delete per-thread memory compression cursor keys."""
    for suffix in ("conv_until", "posts_until"):
        row = db.get(Setting, f"_meta:thread:{thread_id}:{suffix}")
        if row is not None:
            db.delete(row)


async def maybe_compress_conversation_memory(
    db: Session,
    thread: Thread,
    *,
    fast_model_override: str | None = None,
) -> bool:
    """Compress messages older than the last 20 into thread.conversation_summary."""
    all_messages = db.scalars(
        select(Message)
        .where(Message.thread_id == thread.id)
        .order_by(Message.id.asc())
    ).all()

    if len(all_messages) <= CONVERSATION_WINDOW:
        return False

    total_chars = sum(len(m.content) for m in all_messages)
    if (
        len(all_messages) <= CONVERSATION_MSG_THRESHOLD
        and total_chars <= CONVERSATION_CHAR_THRESHOLD
    ):
        return False

    meta_key = f"_meta:thread:{thread.id}:conv_until"
    last_until_id = _get_meta_int(db, meta_key)
    older_messages = all_messages[:-CONVERSATION_WINDOW]
    to_compress = [m for m in older_messages if m.id > last_until_id]
    if not to_compress:
        return False

    messages_text = "\n".join(
        f"[{m.role}] {m.content.strip()}" for m in to_compress if m.content.strip()
    )
    if not messages_text:
        _set_meta_int(db, meta_key, to_compress[-1].id)
        db.commit()
        return False

    prompt = render_prompt(
        "summarize_conversation",
        existing_summary=thread.conversation_summary or "(none)",
        messages_text=messages_text,
    )
    try:
        new_summary = (
            await invoke_llm(
                "fast",
                [HumanMessage(content=prompt)],
                fast_model_override=fast_model_override,
            )
        ).strip()
    except Exception:
        # Deterministic fallback preserves older user statements if LLM is unavailable
        user_lines = [
            f"- {m.content.strip()[:160]}"
            for m in to_compress
            if m.role == "user" and m.content.strip()
        ]
        combined = "\n".join(
            part for part in (thread.conversation_summary, *user_lines) if part
        )
        new_summary = combined[-2000:]

    if new_summary:
        thread.conversation_summary = new_summary
        thread.updated_at = utcnow_iso()
    _set_meta_int(db, meta_key, to_compress[-1].id)
    db.commit()
    return True


async def maybe_compress_posts_memory(
    db: Session,
    thread: Thread,
    *,
    fast_model_override: str | None = None,
) -> bool:
    """Compress approved/published posts older than the last 7 into thread.posts_summary."""
    all_posts = db.scalars(
        select(Post)
        .where(
            Post.thread_id == thread.id,
            Post.status.in_(("approved", "published")),
        )
        .order_by(Post.id.asc())
    ).all()

    if len(all_posts) <= POSTS_WINDOW:
        return False

    total_chars = sum(len(p.summary or p.final_text or "") for p in all_posts)
    if (
        len(all_posts) <= POSTS_COUNT_THRESHOLD
        and total_chars <= POSTS_CHAR_THRESHOLD
    ):
        return False

    meta_key = f"_meta:thread:{thread.id}:posts_until"
    last_until_id = _get_meta_int(db, meta_key)
    older_posts = all_posts[:-POSTS_WINDOW]
    to_compress = [p for p in older_posts if p.id > last_until_id]
    if not to_compress:
        return False

    posts_text = "\n".join(
        f"- {'Day ' + str(p.day_number) + ' — ' if p.day_number else ''}"
        f"{p.topic or 'Untitled'}: {p.summary or (p.final_text or '')[:240]}"
        for p in to_compress
    )

    prompt = render_prompt(
        "summarize_posts",
        existing_posts_summary=thread.posts_summary or "(none)",
        posts_text=posts_text,
    )
    try:
        new_summary = (
            await invoke_llm(
                "fast",
                [HumanMessage(content=prompt)],
                fast_model_override=fast_model_override,
            )
        ).strip()
    except Exception:
        new_summary = "\n".join(
            part for part in (thread.posts_summary, posts_text) if part
        )[-2500:]

    if new_summary:
        thread.posts_summary = new_summary
        thread.updated_at = utcnow_iso()
    _set_meta_int(db, meta_key, to_compress[-1].id)
    db.commit()
    return True

