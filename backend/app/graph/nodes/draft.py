"""Draft a LinkedIn post using thread-scoped memory, research notes, and feedback."""

import json
import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from sqlalchemy import select

from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.models import Draft, Image, Post, utcnow_iso
from app.services.llm import invoke_llm
from app.services.memory import load_recent_thread_messages
from app.services.prompts import render_prompt
from app.services.storage import MAX_IMAGES_PER_POST


def _format_posts_memory(posts: list[dict[str, Any]]) -> str:
    """Format thread-scoped post summaries for writer memory injection."""
    if not posts:
        return "(none yet)"
    lines = []
    for post in posts:
        day_prefix = f"Day {post['day_number']} — " if post.get("day_number") else ""
        lines.append(f"- {day_prefix}{post.get('topic') or 'Untitled'}: {post.get('summary') or ''}")
    return "\n".join(lines)


def _strip_accidental_markdown(text: str) -> str:
    """Ensure draft is clean plain text without accidental Markdown headers or bold markers."""
    cleaned = text.strip()
    cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    return cleaned.strip()


def _next_series_day_number(db: Any, thread_id: int) -> int:
    """Return the next sequential day_number for a series thread."""
    existing_days = db.scalars(
        select(Post.day_number).where(
            Post.thread_id == thread_id,
            Post.day_number.is_not(None),
            Post.status != "rejected",
        )
    ).all()
    max_day = max((int(d) for d in existing_days if d is not None), default=0)
    return max_day + 1


def _enforce_series_marker(
    text: str, *, day_number: int, series_total: int, marker_format: str
) -> str:
    """Ensure series posts carry the exact Day X/total marker rather than a drifted day number."""
    try:
        expected = str(marker_format or "Day {day}/{total}").format(
            day=day_number, total=series_total
        )
    except Exception:
        expected = f"Day {day_number}/{series_total}"

    updated = re.sub(r"\bDay\s+\d+\s*/\s*\d+\b", expected, text, flags=re.IGNORECASE)
    updated = re.sub(
        r"\bDay\s+\d+\s+of\s+\d+\b", expected, updated, flags=re.IGNORECASE
    )
    if re.search(rf"\bday\s+{day_number}\b", updated, flags=re.IGNORECASE):
        return updated

    header_replaced, count = re.subn(
        r"(?m)^(Day\s+\d+\b(?:\s*[:\-—|])?)",
        expected,
        updated,
        count=1,
        flags=re.IGNORECASE,
    )
    if count > 0:
        return header_replaced

    return f"{expected}\n\n{updated}".strip()


async def draft(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Generate or revise a LinkedIn post draft and persist Draft vN in SQLite."""
    thread_id = state["thread_id"]
    mode = state.get("mode", "chat")
    profile = state.get("thread_profile", {})
    intent = state.get("intent", {})
    topic = state.get("topic") or intent.get("topic") or "LinkedIn Post"
    instructions = intent.get("instructions") or ""

    # Gather revision / critique feedback if looping
    revision_parts: list[str] = []
    previous_draft = state.get("draft", "")
    human_decision = state.get("human_decision") or {}
    human_action = str(human_decision.get("action") or "")
    human_feedback = str(human_decision.get("feedback") or "").strip()
    selected_text = str(human_decision.get("selected_text") or "").strip()
    critique = state.get("critique") or {}
    critique_issues = critique.get("issues") or []

    post_id = state.get("current_post_id")
    is_new_post_intent = intent.get("type") in ("new_post", "next_day") and not (
        human_action in ("regenerate", "update", "re_research") or critique_issues
    )
    day_number = state.get("day_number")
    series_total = profile.get("series_total_days") or 100

    with node_db_session(config) as db:
        existing_post: Post | None = None
        if post_id and not is_new_post_intent:
            existing_post = db.scalar(
                select(Post).where(Post.id == post_id, Post.thread_id == thread_id)
            )
        if mode == "series":
            if existing_post is not None:
                if day_number is None and existing_post.day_number is not None:
                    day_number = existing_post.day_number
                elif day_number is None:
                    day_number = _next_series_day_number(db, thread_id)
            elif day_number is None:
                day_number = _next_series_day_number(db, thread_id)

    if human_action == "update" and previous_draft:
        prompt = render_prompt(
            "update_post",
            current_draft=previous_draft,
            selected_text=selected_text or "(none — apply update only to the relevant part)",
            feedback=human_feedback or "Refine the requested part.",
            research_notes=(state.get("research_notes") or "(none)")[:2500],
        )
        human_update_parts = [
            f"Update instruction to apply strictly:\n{human_feedback or 'Refine the requested part.'}"
        ]
        if selected_text:
            human_update_parts.append(f"Target excerpt:\n{selected_text}")
        human_update_parts.append(
            "Keep all unaffected parts identical word-for-word and return ONLY the complete plain-text post."
        )
        lc_messages: list[Any] = [
            SystemMessage(content=prompt),
            HumanMessage(content="\n\n".join(human_update_parts)),
        ]
    else:
        if previous_draft and (
            intent.get("type") == "revise_post"
            or human_action in ("regenerate", "re_research")
            or (not critique.get("passed", True) and critique_issues)
        ):
            if human_action == "re_research":
                revision_parts.append(
                    "Previous draft (write a fresh post incorporating the updated research notes and human feedback below):\n"
                    f"{previous_draft[:1400]}"
                )
            elif human_action == "regenerate":
                revision_parts.append(
                    "Previous draft (rewrite cleanly rather than repeating its structure; follow all human feedback below):\n"
                    f"{previous_draft[:1400]}"
                )
            else:
                revision_parts.append(f"Previous draft:\n{previous_draft}")
        if human_feedback:
            revision_parts.append(f"Human feedback to apply:\n{human_feedback}")
        if critique_issues and not critique.get("passed", True):
            revision_parts.append(
                "Critique issues to fix:\n" + "\n".join(f"- {issue}" for issue in critique_issues)
            )

        series_marker = (
            str(profile.get("series_marker_format") or "Day {day}/{total}").format(
                day=day_number or 1,
                total=series_total,
            )
            if mode == "series"
            else "NONE (do not include any Day N/M marker)"
        )
        series_context = (
            f"Niche={profile.get('series_niche') or 'General'}, "
            f"Audience={profile.get('series_audience') or 'Professionals'}, "
            f"Day={day_number or 1}/{series_total}"
            if mode == "series"
            else "Quick-post thread (no series)"
        )

        effective_instructions = (
            human_feedback
            if human_feedback and human_action in ("regenerate", "re_research")
            else (instructions or "Write a clear, insightful LinkedIn post.")
        )

        prompt = render_prompt(
            "draft_post",
            mode=mode,
            tone=profile.get("tone", ""),
            style_guide=profile.get("style_guide", ""),
            default_hashtags=profile.get("default_hashtags", ""),
            emoji_policy=profile.get("emoji_policy", "none"),
            series_context=series_context,
            conversation_summary=state.get("conversation_summary") or "(none)",
            posts_summary=state.get("posts_summary") or "(none)",
            recent_posts=_format_posts_memory(state.get("recent_posts", [])),
            related_posts=_format_posts_memory(state.get("related_posts", [])),
            research_notes=(state.get("research_notes") or "(no external research used)")[:3500],
            topic=topic,
            instructions=effective_instructions,
            revision_context="\n\n".join(revision_parts),
            series_marker=series_marker,
        )

        history_limit = 4 if human_action in ("regenerate", "re_research") else 10
        history_clip = 400 if human_action in ("regenerate", "re_research") else 600
        with node_db_session(config) as db:
            history = load_recent_thread_messages(db, thread_id, limit=history_limit)

        lc_messages = [SystemMessage(content=prompt)]
        for item in history:
            clipped = str(item["content"] or "")[:history_clip]
            if item["role"] == "user":
                lc_messages.append(HumanMessage(content=clipped))
            elif item["role"] == "assistant":
                lc_messages.append(AIMessage(content=clipped))

        if human_feedback:
            if human_action == "re_research":
                final_user_prompt = (
                    f"Topic: {topic}\n\n"
                    f"Mandatory user instruction to follow strictly:\n{human_feedback}\n\n"
                    "Incorporate the updated RESEARCH NOTES above, fulfill the instruction strictly, "
                    "and return ONLY the complete plain-text LinkedIn post."
                )
            else:
                final_user_prompt = (
                    f"Topic: {topic}\n\n"
                    f"Mandatory user instruction to follow strictly:\n{human_feedback}\n\n"
                    "Follow this instruction strictly and return ONLY the complete plain-text LinkedIn post."
                )
        else:
            final_user_prompt = f"Write the LinkedIn post about: {topic}"

        lc_messages.append(HumanMessage(content=final_user_prompt))

    raw_draft = await invoke_llm(
        "writing",
        lc_messages,
        model_override=profile.get("llm_model"),
    )
    draft_text = _strip_accidental_markdown(raw_draft)
    if mode == "series" and day_number is not None:
        draft_text = _enforce_series_marker(
            draft_text,
            day_number=day_number,
            series_total=series_total,
            marker_format=str(profile.get("series_marker_format") or "Day {day}/{total}"),
        )

    sources = state.get("sources", [])
    with node_db_session(config) as db:
        now = utcnow_iso()

        post: Post | None = None
        if post_id and not is_new_post_intent:
            post = db.scalar(
                select(Post).where(Post.id == post_id, Post.thread_id == thread_id)
            )

        if post is None:
            # Clear day_number from any previously rejected post on the same day to avoid uq_post_day collision
            if day_number is not None:
                rejected_same_day = db.scalar(
                    select(Post).where(
                        Post.thread_id == thread_id,
                        Post.day_number == day_number,
                        Post.status == "rejected",
                    )
                )
                if rejected_same_day is not None:
                    rejected_same_day.day_number = None
                    db.flush()

            post = Post(
                thread_id=thread_id,
                day_number=day_number,
                topic=topic,
                status="in_review",
                sources_json=json.dumps(sources),
                created_at=now,
                updated_at=now,
            )
            db.add(post)
            db.flush()

            # Attach any images staged from the composer (post_id IS NULL) to this new post
            staged_images = db.scalars(
                select(Image)
                .where(Image.thread_id == thread_id, Image.post_id.is_(None))
                .order_by(Image.position.asc(), Image.id.asc())
                .limit(MAX_IMAGES_PER_POST)
            ).all()
            for idx, img in enumerate(staged_images):
                img.post_id = post.id
                img.position = idx
        else:
            post.topic = topic
            if mode == "series" and day_number is not None and post.day_number is None:
                post.day_number = day_number
            post.status = "in_review"
            if sources:
                post.sources_json = json.dumps(sources)
            post.updated_at = now

        latest_version = db.scalar(
            select(Draft.version)
            .where(Draft.post_id == post.id)
            .order_by(Draft.version.desc())
            .limit(1)
        )
        next_version = (latest_version or 0) + 1
        draft_row = Draft(
            post_id=post.id,
            version=next_version,
            text=draft_text,
            origin="ai",
            feedback=human_feedback or None,
            created_at=now,
        )
        db.add(draft_row)
        db.commit()
        db.refresh(post)
        saved_post_id = post.id

    new_revision_count = state.get("revision_count", 0)
    if critique_issues and not critique.get("passed", True):
        new_revision_count += 1

    return {
        "current_post_id": saved_post_id,
        "day_number": day_number,
        "draft": draft_text,
        "draft_version": next_version,
        "revision_count": new_revision_count,
    }
