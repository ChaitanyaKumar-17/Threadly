"""Classify user intent into chat, post, series, or publish_request actions."""

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from app.graph.state import ThreadState
from app.services.llm import invoke_llm
from app.services.prompts import render_prompt

ALLOWED_INTENTS = {
    "new_post",
    "revise_post",
    "re_research",
    "next_day",
    "plan_series",
    "chat",
    "publish_request",
}
SERIES_ONLY_INTENTS = {"next_day", "plan_series"}


def _message_text(msg: Any) -> tuple[str, str]:
    """Return (role, text) for either dict or LangChain message object."""
    if isinstance(msg, dict):
        return str(msg.get("role", "user")), str(msg.get("content", ""))
    role = getattr(msg, "type", "user")
    return ("user" if role == "human" else str(role)), str(getattr(msg, "content", ""))


def parse_intent_json(raw: str, mode: str, has_current_draft: bool) -> dict[str, Any]:
    """Parse strict intent JSON from LLM output and enforce mode constraints."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return {
                "type": "chat",
                "topic": "",
                "instructions": "",
                "needs_research": False,
                "target_post_id": None,
            }
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            parsed = {}

    intent_type = str(parsed.get("type") or "chat").strip()
    if intent_type not in ALLOWED_INTENTS:
        intent_type = "chat"
    if mode != "series" and intent_type in SERIES_ONLY_INTENTS:
        intent_type = "chat"
    if intent_type == "revise_post" and not has_current_draft:
        intent_type = "new_post"

    return {
        "type": intent_type,
        "topic": str(parsed.get("topic") or "").strip(),
        "instructions": str(parsed.get("instructions") or "").strip(),
        "needs_research": bool(parsed.get("needs_research", intent_type in ("new_post", "re_research", "next_day"))),
        "target_post_id": parsed.get("target_post_id"),
    }


async def route_intent(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Determine what action the user's latest message requests."""
    messages = list(state.get("messages", []))
    recent = messages[-4:]
    user_message = _message_text(messages[-1])[1] if messages else ""
    recent_lines = []
    for msg in recent[:-1]:
        role, content = _message_text(msg)
        recent_lines.append(f"{role}: {content[:300]}")

    mode = state.get("mode", "chat")
    has_draft = bool(state.get("draft"))
    profile = state.get("thread_profile", {})

    prompt = render_prompt(
        "route_intent",
        mode=mode,
        has_current_draft=str(has_draft).lower(),
        recent_messages="\n".join(recent_lines) or "(none)",
        user_message=user_message,
    )

    raw = await invoke_llm(
        "fast",
        [HumanMessage(content=prompt)],
        fast_model_override=profile.get("llm_fast_model"),
    )
    intent = parse_intent_json(raw, mode=mode, has_current_draft=has_draft)

    topic = intent["topic"] or state.get("topic", "") or user_message[:120]
    updates: dict[str, Any] = {
        "intent": intent,
        "revision_count": 0,
        "human_decision": {},
    }
    if intent["type"] in ("new_post", "re_research", "next_day"):
        updates["topic"] = topic
        updates["critique"] = {"passed": True, "issues": []}
    if intent["type"] == "new_post":
        updates["day_number"] = None
    return updates
