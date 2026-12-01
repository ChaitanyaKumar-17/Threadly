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

    if human_action == "update" and previous_draft:
        prompt = render_prompt(
            "update_post",
            current_draft=previous_draft,
            selected_text=selected_text or "(none — apply update only to the relevant part)",
            feedback=human_feedback or "Refine the requested part.",
            research_notes=state.get("research_notes") or "(none)",
        )
        lc_messages: list[Any] = [
            SystemMessage(content=prompt),
            HumanMessage(
                content="Apply ONLY the requested partial update and return the complete plain-text post."
            ),
        ]
    else:
        if previous_draft and (
            intent.get("type") == "revise_post"
            or human_action == "regenerate"
            or (not critique.get("passed", True) and critique_issues)
        ):
            revision_parts.append(f"Previous draft:\n{previous_draft}")
        if human_feedback:
            revision_parts.append(f"Human feedback to apply:\n{human_feedback}")
        if critique_issues and not critique.get("passed", True):
            revision_parts.append(
                "Critique issues to fix:\n" + "\n".join(f"- {issue}" for issue in critique_issues)
            )

        day_number = state.get("day_number")
        series_total = profile.get("series_total_days") or 100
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
            research_notes=state.get("research_notes") or "(no external research used)",
            topic=topic,
            instructions=instructions or "Write a clear, insightful LinkedIn post.",
            revision_context="\n\n".join(revision_parts),
            series_marker=series_marker,
        )

        with node_db_session(config) as db:
            history = load_recent_thread_messages(db, thread_id, limit=20)

        lc_messages = [SystemMessage(content=prompt)]
        for item in history:
            if item["role"] == "user":
                lc_messages.append(HumanMessage(content=item["content"]))
            elif item["role"] == "assistant":
                lc_messages.append(AIMessage(content=item["content"]))
        lc_messages.append(HumanMessage(content=f"Write the LinkedIn post about: {topic}"))

    raw_draft = await invoke_llm(
        "writing",
        lc_messages,
        model_override=profile.get("llm_model"),
    )
    draft_text = _strip_accidental_markdown(raw_draft)

    sources = state.get("sources", [])
    with node_db_session(config) as db:
        now = utcnow_iso()
        post_id = state.get("current_post_id")
        is_new_post_intent = intent.get("type") in ("new_post", "next_day") and not (
            human_action in ("regenerate", "update") or critique_issues
        )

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
        "draft": draft_text,
        "draft_version": next_version,
        "revision_count": new_revision_count,
        "human_decision": {},
    }
