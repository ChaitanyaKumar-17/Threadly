"""Generate or revise structured N-day series outlines."""

import json
import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.graph.nodes.db_context import node_db_session
from app.graph.state import ThreadState
from app.models import Thread, utcnow_iso
from app.services.llm import invoke_llm
from app.services.prompts import render_prompt


def _parse_outline_json(raw: str, total_days: int, niche: str) -> list[dict[str, Any]]:
    """Parse structured outline JSON array with safe fallback normalization."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    items: list[dict[str, Any]] = []

    parsed: object = None
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
            except json.JSONDecodeError:
                parsed = None

    if isinstance(parsed, list):
        for idx, raw_item in enumerate(parsed, start=1):
            if not isinstance(raw_item, dict):
                continue
            day_num = raw_item.get("day", idx)
            try:
                day_int = int(day_num)
            except (TypeError, ValueError):
                day_int = idx
            topic = str(raw_item.get("topic") or f"{niche} — Day {day_int}").strip()
            angle = str(raw_item.get("angle") or "Practical breakdown and takeaway").strip()
            items.append({"day": day_int, "topic": topic, "angle": angle})

    if not items:
        for d in range(1, total_days + 1):
            items.append(
                {
                    "day": d,
                    "topic": f"{niche} — Part {d}",
                    "angle": f"Core lesson #{d} with a concrete practitioner example.",
                }
            )
    return items[:total_days]


async def plan_series(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Generate or revise a structured N-day series outline and persist it on the thread."""
    thread_id = state["thread_id"]
    profile = state.get("thread_profile", {})
    intent = state.get("intent", {})

    total_days = int(profile.get("series_total_days") or 30)
    # Keep single-shot JSON generation practical if user requested a huge campaign;
    # still honor exact configured total_days up to 100.
    total_days = max(1, min(total_days, 100))
    niche = profile.get("series_niche") or intent.get("topic") or "LinkedIn Content Series"
    audience = profile.get("series_audience") or "Practitioners & engineers"
    tone = profile.get("tone") or "Clear, practitioner-focused"
    instructions = intent.get("instructions") or "Create a balanced progression."
    existing_outline = profile.get("series_outline_json") or "(none)"

    prompt = render_prompt(
        "plan_series",
        total_days=total_days,
        niche=niche,
        audience=audience,
        tone=tone,
        instructions=instructions,
        existing_outline=existing_outline,
    )
    raw = await invoke_llm(
        "writing",
        [HumanMessage(content=prompt)],
        model_override=profile.get("llm_model"),
    )
    outline = _parse_outline_json(raw, total_days=total_days, niche=niche)

    with node_db_session(config) as db:
        thread = db.get(Thread, thread_id)
        if thread is not None:
            thread.series_outline_json = json.dumps(outline)
            thread.updated_at = utcnow_iso()
            db.commit()

    preview_lines = "\n".join(
        f"- **Day {item['day']}:** {item['topic']} — _{item['angle']}_"
        for item in outline[:5]
    )
    more_note = (
        f"\n\n...and {len(outline) - 5} more days." if len(outline) > 5 else ""
    )
    reply = (
        f"Generated a **{len(outline)}-day series outline** for **{niche}** "
        f"and saved it to this thread:\n\n{preview_lines}{more_note}\n\n"
        "You can edit any day in the Series bar above, or click **Next day** to draft Day 1."
    )
    return {
        "assistant_reply": reply,
        "ui_action": "outline_updated",
        "messages": [AIMessage(content=reply)],
    }
