"""Rule-based and LLM-based self-critique of post drafts."""

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from app.graph.state import ThreadState
from app.services.llm import invoke_llm
from app.services.prompts import render_prompt

BANNED_PHRASES = (
    "unlock the power of",
    "in today's fast-paced world",
    "delve into",
    "game-changer",
    "game changer",
    "revolutionize",
)


def run_rule_critique(
    draft_text: str, *, mode: str, day_number: int | None
) -> list[str]:
    """Evaluate deterministic formatting and LinkedIn policy rules."""
    issues: list[str] = []
    char_count = len(draft_text)
    if char_count > 3000:
        issues.append(f"Post exceeds LinkedIn's 3,000 character hard limit ({char_count} chars).")
    elif char_count < 120:
        issues.append(f"Post is too short ({char_count} chars); expand with a concrete takeaway.")

    hashtags = re.findall(r"(?<!\w)#\w+", draft_text)
    if len(hashtags) > 5:
        issues.append(f"Too many hashtags ({len(hashtags)}); keep 3-5 hashtags.")

    lowered = draft_text.lower()
    for phrase in BANNED_PHRASES:
        if phrase in lowered:
            issues.append(f"Avoid generic phrase '{phrase}'.")

    if "**" in draft_text or re.search(r"^#{1,6}\s+", draft_text, flags=re.MULTILINE) or "```" in draft_text:
        issues.append("Remove Markdown syntax (**bold**, ## headings, or code fences); LinkedIn is plain text.")

    if mode == "series" and day_number is not None:
        mismatched = [
            m.group(0)
            for m in re.finditer(r"\bday\s+(\d+)\s*/\s*\d+\b", lowered)
            if int(m.group(1)) != day_number
        ]
        if mismatched:
            issues.append(f"Replace {mismatched[0]} with the exact marker for Day {day_number}.")
        if f"day {day_number}" not in lowered:
            issues.append(f"Include the series marker for Day {day_number}.")

    return issues


def _parse_critique_json(raw: str) -> dict[str, Any]:
    """Parse LLM critique JSON cleanly."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return {
                "passed": bool(parsed.get("passed", True)),
                "issues": [str(x) for x in parsed.get("issues", []) if str(x).strip()],
            }
    except json.JSONDecodeError:
        pass
    return {"passed": True, "issues": []}


async def critique(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Run rule checks plus fast LLM review against thread memory and research notes."""
    draft_text = state.get("draft", "")
    mode = state.get("mode", "chat")
    day_number = state.get("day_number")
    profile = state.get("thread_profile", {})

    issues = run_rule_critique(draft_text, mode=mode, day_number=day_number)

    human_decision = state.get("human_decision") or {}
    human_action = str(human_decision.get("action") or "")
    human_feedback = str(human_decision.get("feedback") or "").strip()
    intent = state.get("intent") or {}
    user_instructions = human_feedback or str(intent.get("instructions") or "").strip() or "(none)"

    recent_posts = "\n".join(
        f"- {p.get('topic') or ''}: {p.get('summary') or ''}"
        for p in state.get("recent_posts", [])
    ) or "(none)"

    prompt = render_prompt(
        "critique_post",
        draft=draft_text,
        review_action=human_action or str(intent.get("type") or "new_post"),
        user_instructions=user_instructions,
        recent_posts=recent_posts,
        research_notes=(state.get("research_notes") or "(none)")[:3000],
    )
    raw = await invoke_llm(
        "fast",
        [HumanMessage(content=prompt)],
        fast_model_override=profile.get("llm_fast_model"),
    )
    llm_result = _parse_critique_json(raw)
    if not llm_result["passed"]:
        issues.extend(llm_result["issues"])

    return {
        "critique": {
            "passed": len(issues) == 0,
            "issues": issues,
        }
    }
