"""Thread message history, SSE streaming execution, and HITL resume endpoints."""

import json
import re
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.posts import serialize_post
from app.api.threads import _get_thread_or_404
from app.db import get_db
from app.models import Message, Post, Thread, utcnow_iso
from app.schemas import MessageCreate, MessageOut, ResumeDecision, ThreadStateOut
from app.services.memory import index_search_item
from app.services.ratelimit import SlidingWindowRateLimiter

router = APIRouter(prefix="/threads", tags=["messages"])
_default_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60)


def _enforce_rate_limit(request: Request, key_suffix: str) -> None:
    """Enforce sliding-window rate limit on graph execution endpoints."""
    limiter = getattr(request.app.state, "rate_limiter", None) or _default_rate_limiter
    client_ip = request.client.host if request.client else "local"
    if not limiter.check_and_record(f"{client_ip}:{key_suffix}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait a moment before sending more requests.",
        )


def _sse_event(event_type: str, data: dict[str, Any]) -> str:
    """Format a Server-Sent Event frame."""
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"


def _get_graph(request: Request) -> Any:
    """Return the compiled LangGraph app stored on FastAPI app.state."""
    graph = getattr(request.app.state, "graph", None)
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LangGraph runtime is not initialized.",
        )
    return graph


def _upsert_draft_card_message(
    db: Session,
    *,
    thread_id: int,
    post_id: int | None,
    version: int,
    draft_text: str,
    approved: bool = False,
) -> None:
    """Keep a single draft_card message per post instead of appending one per iteration."""
    content = (
        f"Approved post (v{version})."
        if approved
        else f"Draft v{version} is ready for review."
    )
    meta_payload = json.dumps(
        {
            "type": "draft_card",
            "post_id": post_id,
            "version": version,
            "preview": draft_text[:280],
        }
    )

    existing_cards: list[Message] = []
    if post_id is not None:
        candidates = db.scalars(
            select(Message)
            .where(
                Message.thread_id == thread_id,
                Message.role == "assistant",
                Message.post_id == post_id,
            )
            .order_by(Message.id.desc())
        ).all()
        for candidate in candidates:
            if not candidate.meta_json:
                continue
            try:
                parsed = json.loads(candidate.meta_json)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict) and parsed.get("type") == "draft_card":
                existing_cards.append(candidate)

    if existing_cards:
        latest_card = existing_cards[0]
        latest_card.content = content
        latest_card.meta_json = meta_payload
        for duplicate in existing_cards[1:]:
            db.delete(duplicate)
        db.commit()
        return

    db.add(
        Message(
            thread_id=thread_id,
            post_id=post_id,
            role="assistant",
            content=content,
            meta_json=meta_payload,
            created_at=utcnow_iso(),
        )
    )
    db.commit()


async def _get_pending_interrupt(graph: Any, lg_thread_id: str) -> dict[str, Any] | None:
    """Return the first active interrupt payload for a thread, if any."""
    config = {"configurable": {"thread_id": lg_thread_id}}
    snapshot = await graph.aget_state(config)
    if not snapshot or not snapshot.tasks:
        return None
    for task in snapshot.tasks:
        interrupts = getattr(task, "interrupts", None) or ()
        if interrupts:
            val = getattr(interrupts[0], "value", interrupts[0])
            return dict(val) if isinstance(val, dict) else {"value": val}
    return None


async def _get_or_recover_pending_interrupt(
    graph: Any, db: Session, thread: Thread
) -> dict[str, Any] | None:
    """Return active interrupt or re-seat human_review if latest post is in_review after a mid-run failure."""
    pending = await _get_pending_interrupt(graph, thread.lg_thread_id)
    if pending is not None:
        return pending

    latest_post = db.scalar(
        select(Post)
        .where(Post.thread_id == thread.id)
        .order_by(Post.id.desc())
        .limit(1)
    )
    if latest_post is None or latest_post.status != "in_review":
        return None

    serialized = serialize_post(db, latest_post)
    latest_draft = serialized.drafts[-1] if serialized.drafts else None
    draft_text = latest_post.final_text or (latest_draft.text if latest_draft else "")
    draft_version = latest_draft.version if latest_draft else 1

    lg_config: dict[str, Any] = {
        "configurable": {
            "thread_id": thread.lg_thread_id,
            "db_session": db,
        }
    }
    await graph.aupdate_state(
        lg_config,
        {
            "thread_id": thread.id,
            "mode": "series" if thread.mode == "series" else "chat",
            "current_post_id": latest_post.id,
            "day_number": latest_post.day_number,
            "topic": latest_post.topic or "",
            "draft": draft_text,
            "draft_version": draft_version,
            "sources": serialized.sources,
            "critique": {"passed": True, "issues": []},
            "revision_count": 0,
            "human_decision": {},
        },
        as_node="critique",
    )
    async for _ in graph.astream(None, config=lg_config, stream_mode="updates"):
        pass

    return await _get_pending_interrupt(graph, thread.lg_thread_id)


async def _stream_graph_run(
    *,
    graph: Any,
    graph_input: Any,
    thread_id: int,
    lg_thread_id: str,
    initial_title: str,
    db: Session,
) -> AsyncIterator[str]:
    """Run LangGraph astream and emit structured Threadly SSE events."""
    lg_config: dict[str, Any] = {
        "configurable": {
            "thread_id": lg_thread_id,
            "db_session": db,
        }
    }

    latest_draft_info: dict[str, Any] | None = None
    persisted_reply = False

    try:
        async for chunk in graph.astream(graph_input, config=lg_config, stream_mode="updates"):
            if not isinstance(chunk, dict):
                continue

            for node_name, node_output in chunk.items():
                if node_name == "__interrupt__":
                    interrupt_obj = node_output[0] if isinstance(node_output, (list, tuple)) and node_output else node_output
                    payload = getattr(interrupt_obj, "value", interrupt_obj)
                    payload_dict = dict(payload) if isinstance(payload, dict) else {"value": payload}

                    # Upsert a single assistant draft_card message per post to avoid iteration clutter
                    if latest_draft_info or payload_dict.get("post_id"):
                        post_id = payload_dict.get("post_id") or (latest_draft_info or {}).get("post_id")
                        version = payload_dict.get("draft_version") or (latest_draft_info or {}).get("version", 1)
                        draft_text = payload_dict.get("draft") or (latest_draft_info or {}).get("draft", "")
                        _upsert_draft_card_message(
                            db,
                            thread_id=thread_id,
                            post_id=post_id,
                            version=int(version),
                            draft_text=draft_text,
                            approved=False,
                        )

                    yield _sse_event("interrupt", payload_dict)
                    continue

                yield _sse_event("node_started", {"node": node_name})

                if isinstance(node_output, dict):
                    if node_name == "draft" and node_output.get("draft"):
                        latest_draft_info = {
                            "post_id": node_output.get("current_post_id"),
                            "version": node_output.get("draft_version", 1),
                            "draft": node_output.get("draft", ""),
                        }
                        yield _sse_event("draft_ready", latest_draft_info)

                    reply = node_output.get("assistant_reply")
                    if isinstance(reply, str) and reply.strip() and node_name in (
                        "chat_reply",
                        "plan_series",
                        "save_memory",
                        "human_review",
                    ):
                        # Stream reply text in small token chunks for responsive UI
                        chunk_size = 48
                        for i in range(0, len(reply), chunk_size):
                            yield _sse_event("token", {"text": reply[i : i + chunk_size]})

                        msg = Message(
                            thread_id=thread_id,
                            post_id=node_output.get("current_post_id"),
                            role="assistant",
                            content=reply,
                            created_at=utcnow_iso(),
                        )
                        db.add(msg)
                        db.commit()
                        db.refresh(msg)
                        index_search_item(
                            db,
                            thread_id=thread_id,
                            kind="message",
                            ref_id=msg.id,
                            content=reply,
                        )
                        db.commit()
                        persisted_reply = True

                    if node_name == "save_memory" and node_output.get("current_post_id"):
                        db.expire_all()
                        saved_post = db.get(Post, int(node_output["current_post_id"]))
                        if saved_post is not None:
                            serialized = serialize_post(db, saved_post)
                            latest_ver = (
                                serialized.drafts[-1].version
                                if serialized.drafts
                                else 1
                            )
                            approved_text = serialized.final_text or (
                                serialized.drafts[-1].text if serialized.drafts else ""
                            )
                            _upsert_draft_card_message(
                                db,
                                thread_id=thread_id,
                                post_id=saved_post.id,
                                version=latest_ver,
                                draft_text=approved_text,
                                approved=True,
                            )

                    if node_output.get("ui_action") == "open_review":
                        yield _sse_event("open_review", {"thread_id": thread_id})

                yield _sse_event("node_finished", {"node": node_name})

        # Check if thread title was updated (e.g. auto-titling)
        db.expire_all()
        refreshed_thread = db.get(Thread, thread_id)
        if refreshed_thread is not None:
            refreshed_thread.updated_at = utcnow_iso()
            db.commit()
            if refreshed_thread.title != initial_title:
                yield _sse_event("title_updated", {"title": refreshed_thread.title})

        yield _sse_event("done", {"thread_id": thread_id, "persisted_reply": persisted_reply})
    except Exception as exc:
        db.expire_all()
        thread_row = db.get(Thread, thread_id)
        if thread_row is not None:
            try:
                await _get_or_recover_pending_interrupt(graph, db, thread_row)
            except Exception:
                pass
        yield _sse_event("error", {"detail": str(exc)})
        yield _sse_event("done", {"thread_id": thread_id, "error": True})


@router.get("/{thread_id}/messages", response_model=list[MessageOut])
def list_messages(
    thread_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    """Return paginated chat messages strictly scoped to thread_id."""
    _get_thread_or_404(db, thread_id)
    rows = db.scalars(
        select(Message)
        .where(Message.thread_id == thread_id)
        .order_by(Message.id.asc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [MessageOut.model_validate(m) for m in rows]


@router.post("/{thread_id}/messages")
async def send_message(
    thread_id: int,
    payload: MessageCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Persist user message and stream LangGraph execution via SSE."""
    _enforce_rate_limit(request, "messages")
    thread = _get_thread_or_404(db, thread_id)
    graph = _get_graph(request)

    user_msg = Message(
        thread_id=thread.id,
        role="user",
        content=payload.content.strip(),
        created_at=utcnow_iso(),
    )
    db.add(user_msg)
    thread.updated_at = utcnow_iso()
    db.commit()
    db.refresh(user_msg)
    index_search_item(
        db,
        thread_id=thread.id,
        kind="message",
        ref_id=user_msg.id,
        content=user_msg.content,
    )
    db.commit()

    pending = await _get_or_recover_pending_interrupt(graph, db, thread)
    if pending is not None:
        lowered_msg = user_msg.content.lower()
        resume_action = (
            "re_research"
            if re.search(
                r"\b(re-?research|research|search again|fresh sources|find sources)\b",
                lowered_msg,
            )
            else "regenerate"
        )
        graph_input: Any = Command(
            resume={"action": resume_action, "feedback": user_msg.content}
        )
    else:
        graph_input = {
            "thread_id": thread.id,
            "mode": thread.mode,
            "messages": [{"role": "user", "content": user_msg.content}],
        }

    return StreamingResponse(
        _stream_graph_run(
            graph=graph,
            graph_input=graph_input,
            thread_id=thread.id,
            lg_thread_id=thread.lg_thread_id,
            initial_title=thread.title,
            db=db,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{thread_id}/resume")
async def resume_thread(
    thread_id: int,
    decision: ResumeDecision,
    request: Request,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Resume a paused human_review interrupt with the human's decision via SSE."""
    _enforce_rate_limit(request, "resume")
    thread = _get_thread_or_404(db, thread_id)
    graph = _get_graph(request)

    pending = await _get_or_recover_pending_interrupt(graph, db, thread)
    if pending is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No pending review interrupt found for this thread.",
        )

    return StreamingResponse(
        _stream_graph_run(
            graph=graph,
            graph_input=Command(resume=decision.model_dump()),
            thread_id=thread.id,
            lg_thread_id=thread.lg_thread_id,
            initial_title=thread.title,
            db=db,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{thread_id}/state", response_model=ThreadStateOut)
async def get_thread_state(
    thread_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> ThreadStateOut:
    """Return pending interrupt payload (if any) and latest active post for a thread."""
    thread = _get_thread_or_404(db, thread_id)
    graph = _get_graph(request)
    pending = await _get_or_recover_pending_interrupt(graph, db, thread)

    post: Post | None = None
    if pending and pending.get("post_id"):
        post = db.scalar(
            select(Post).where(
                Post.id == int(pending["post_id"]), Post.thread_id == thread.id
            )
        )
    if post is None:
        post = db.scalar(
            select(Post)
            .where(Post.thread_id == thread.id)
            .order_by(Post.id.desc())
            .limit(1)
        )

    serialized_post = serialize_post(db, post) if post is not None else None
    if pending is not None and serialized_post is not None and serialized_post.drafts:
        latest_draft = serialized_post.drafts[-1]
        if latest_draft.version > int(pending.get("draft_version") or 0):
            pending = {
                **pending,
                "draft": latest_draft.text,
                "draft_version": latest_draft.version,
                "char_count": len(latest_draft.text),
            }

    return ThreadStateOut(
        thread_id=thread.id,
        lg_thread_id=thread.lg_thread_id,
        has_pending_interrupt=pending is not None,
        interrupt_payload=pending,
        current_post=serialized_post,
    )
