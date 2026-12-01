"""Export endpoints for single threads or the full Threadly workspace (Markdown / JSON)."""

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.posts import serialize_post
from app.api.threads import _get_thread_or_404, _serialize_thread
from app.db import get_db
from app.models import Message, Post, Thread

router = APIRouter(tags=["export"])


def _build_thread_bundle(db: Session, thread: Thread) -> dict[str, Any]:
    """Assemble full exportable structure for one thread."""
    messages = db.scalars(
        select(Message)
        .where(Message.thread_id == thread.id)
        .order_by(Message.id.asc())
    ).all()
    posts = db.scalars(
        select(Post)
        .where(Post.thread_id == thread.id)
        .order_by(Post.created_at.asc(), Post.id.asc())
    ).all()

    return {
        "thread": _serialize_thread(db, thread).model_dump(),
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "post_id": m.post_id,
                "created_at": m.created_at,
            }
            for m in messages
        ],
        "posts": [serialize_post(db, p).model_dump() for p in posts],
    }


def _render_bundle_markdown(bundle: dict[str, Any]) -> str:
    """Format one thread export bundle as readable Markdown."""
    t = bundle["thread"]
    lines: list[str] = [
        f"# {t['title']}",
        "",
        f"- **Mode:** {t['mode']}",
        f"- **Created:** {t['created_at']}",
    ]
    if t.get("series_niche"):
        lines.append(f"- **Series Niche:** {t['series_niche']}")
    if t.get("series_audience"):
        lines.append(f"- **Audience:** {t['series_audience']}")
    if t.get("conversation_summary"):
        lines.extend(["", "## Conversation Summary", "", t["conversation_summary"]])
    if t.get("posts_summary"):
        lines.extend(["", "## Older Posts Summary", "", t["posts_summary"]])

    posts = bundle["posts"]
    if posts:
        lines.extend(["", "## Posts", ""])
        for p in posts:
            day_str = f"Day {p['day_number']} — " if p.get("day_number") else ""
            lines.append(f"### {day_str}{p.get('topic') or 'Untitled'} ({p['status']})")
            if p.get("linkedin_url"):
                lines.append(f"LinkedIn: {p['linkedin_url']}")
            lines.append("")
            text = p.get("final_text") or (p["drafts"][-1]["text"] if p.get("drafts") else "")
            lines.append(text)
            if p.get("sources"):
                lines.append("")
                lines.append("**Sources:**")
                for src in p["sources"]:
                    lines.append(f"- [{src.get('id')}] {src.get('title')} ({src.get('url')})")
            lines.append("")

    messages = bundle["messages"]
    if messages:
        lines.extend(["", "## Chat History", ""])
        for m in messages:
            lines.append(f"**{m['role']}** ({m['created_at']}):")
            lines.append(m["content"])
            lines.append("")

    return "\n".join(lines)


@router.get("/threads/{thread_id}/export")
def export_thread(
    thread_id: int,
    format: Literal["md", "json"] = Query(default="md"),
    db: Session = Depends(get_db),
) -> Response:
    """Export one thread as Markdown or JSON."""
    thread = _get_thread_or_404(db, thread_id)
    bundle = _build_thread_bundle(db, thread)

    if format == "json":
        return Response(
            content=json.dumps(bundle, indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="threadly-thread-{thread_id}.json"'
            },
        )

    md = _render_bundle_markdown(bundle)
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="threadly-thread-{thread_id}.md"'
        },
    )


@router.get("/export")
def export_all_threads(
    format: Literal["md", "json"] = Query(default="md"),
    db: Session = Depends(get_db),
) -> Response:
    """Export all Threadly threads as Markdown or JSON."""
    threads = db.scalars(select(Thread).order_by(Thread.id.asc())).all()
    bundles = [_build_thread_bundle(db, t) for t in threads]

    if format == "json":
        return Response(
            content=json.dumps({"threads": bundles}, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="threadly-export-all.json"'},
        )

    md = "\n\n---\n\n".join(_render_bundle_markdown(b) for b in bundles) or "# Threadly Export\n\nNo threads yet."
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="threadly-export-all.md"'},
    )
