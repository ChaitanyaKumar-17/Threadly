"""FTS5 search endpoints (thread-scoped or global UI display search)."""

import re

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Thread
from app.schemas import SearchResultOut

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=list[SearchResultOut])
def search_content(
    q: str = Query(default="", min_length=0),
    thread_id: int | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[SearchResultOut]:
    """Search messages and posts via FTS5.

    If thread_id is provided, restricts strictly to that thread.
    Global results are for UI display only and are never fed to the LLM.
    """
    tokens = re.findall(r"[A-Za-z0-9_]+", q)
    if not tokens:
        return []

    fts_expr = " OR ".join(f'"{t}"*' for t in tokens[:8])
    if thread_id is not None:
        sql = text(
            "SELECT thread_id, kind, ref_id, content "
            "FROM search_index "
            "WHERE thread_id = :tid AND search_index MATCH :q "
            "ORDER BY bm25(search_index) LIMIT :lim"
        )
        rows = db.execute(sql, {"tid": thread_id, "q": fts_expr, "lim": limit}).fetchall()
    else:
        sql = text(
            "SELECT thread_id, kind, ref_id, content "
            "FROM search_index "
            "WHERE search_index MATCH :q "
            "ORDER BY bm25(search_index) LIMIT :lim"
        )
        rows = db.execute(sql, {"q": fts_expr, "lim": limit}).fetchall()

    thread_cache: dict[int, Thread | None] = {}
    results: list[SearchResultOut] = []
    for row_tid, kind, ref_id, content in rows:
        tid = int(row_tid)
        if tid not in thread_cache:
            thread_cache[tid] = db.get(Thread, tid)
        thread = thread_cache[tid]
        if thread is None:
            continue

        text_content = str(content or "").strip()
        snippet = text_content[:260] + ("..." if len(text_content) > 260 else "")
        results.append(
            SearchResultOut(
                thread_id=tid,
                thread_title=thread.title,
                thread_mode="series" if thread.mode == "series" else "chat",
                kind=str(kind),
                ref_id=int(ref_id),
                snippet=snippet,
            )
        )
    return results
