"""Generate search queries, execute Tavily search, and distill cited notes."""

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from app.graph.state import ThreadState
from app.services.llm import invoke_llm
from app.services.prompts import render_prompt
from app.services.search import SearchNotConfiguredError, run_research_queries


def _parse_queries_json(raw: str, fallback_topic: str) -> list[str]:
    """Parse 2-4 search query strings from LLM output."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            queries = [str(q).strip() for q in parsed if str(q).strip()]
            if queries:
                return queries[:4]
    except json.JSONDecodeError:
        pass
    match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, list):
                queries = [str(q).strip() for q in parsed if str(q).strip()]
                if queries:
                    return queries[:4]
        except json.JSONDecodeError:
            pass
    return [fallback_topic] if fallback_topic else ["LinkedIn engineering insights"]


async def research(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Run web research via Tavily and distill findings into [n]-cited bullets."""
    intent = state.get("intent", {})
    human_action = str((state.get("human_decision") or {}).get("action") or "")
    if human_action != "re_research" and intent.get("needs_research") is False:
        return {
            "search_queries": [],
            "research_notes": state.get("research_notes", "") if intent.get("type") != "new_post" else "",
            "sources": state.get("sources", []) if intent.get("type") != "new_post" else [],
        }

    topic = state.get("topic") or intent.get("topic") or "LinkedIn post topic"
    instructions = intent.get("instructions") or ""
    human_feedback = (state.get("human_decision") or {}).get("feedback", "")
    if human_feedback:
        instructions = f"{instructions}\nExtra research focus: {human_feedback}".strip()

    profile = state.get("thread_profile", {})
    query_prompt = render_prompt(
        "research_queries",
        topic=topic,
        instructions=instructions or "None",
    )
    raw_queries = await invoke_llm(
        "fast",
        [HumanMessage(content=query_prompt)],
        fast_model_override=profile.get("llm_fast_model"),
    )
    queries = _parse_queries_json(raw_queries, topic)

    try:
        sources = await run_research_queries(queries)
    except SearchNotConfiguredError as exc:
        return {
            "search_queries": queries,
            "research_notes": f"[Research skipped: {exc}]",
            "sources": [],
        }

    if not sources:
        return {
            "search_queries": queries,
            "research_notes": "No external sources were returned for these queries.",
            "sources": [],
        }

    formatted_sources = "\n\n".join(
        f"[{src['id']}] {src['title']}\nURL: {src['url']}\nSnippet: {src['snippet']}"
        for src in sources
    )
    distill_prompt = render_prompt(
        "research_distill",
        topic=topic,
        formatted_sources=formatted_sources,
    )
    notes = await invoke_llm(
        "fast",
        [HumanMessage(content=distill_prompt)],
        fast_model_override=profile.get("llm_fast_model"),
    )

    return {
        "search_queries": queries,
        "research_notes": notes.strip(),
        "sources": sources,
    }
