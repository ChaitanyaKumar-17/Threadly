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


MAX_SOURCES_FOR_PROMPT = 10
MAX_SNIPPET_CHARS = 450
MAX_FORMATTED_SOURCES_CHARS = 4500


def _format_sources_bounded(
    sources: list[dict[str, object]],
    *,
    max_sources: int = MAX_SOURCES_FOR_PROMPT,
    max_snippet_chars: int = MAX_SNIPPET_CHARS,
    max_total_chars: int = MAX_FORMATTED_SOURCES_CHARS,
) -> str:
    """Format search sources within a strict character budget to prevent TPM overflows."""
    blocks: list[str] = []
    total_chars = 0
    for src in sources[:max_sources]:
        snippet = str(src.get("snippet") or "").strip()
        if len(snippet) > max_snippet_chars:
            snippet = snippet[:max_snippet_chars].rsplit(" ", 1)[0] + "..."
        block = f"[{src['id']}] {src['title']}\nURL: {src['url']}\nSnippet: {snippet}"
        if blocks and total_chars + len(block) > max_total_chars:
            break
        blocks.append(block)
        total_chars += len(block) + 2
    return "\n\n".join(blocks)


def _fallback_distilled_notes(sources: list[dict[str, object]]) -> str:
    """Deterministic bullet summary when LLM distillation hits provider limits."""
    lines = []
    for src in sources[:5]:
        snippet = str(src.get("snippet") or "").strip()[:220].replace("\n", " ")
        lines.append(f"- {src['title']}: {snippet} [{src['id']}]")
    return "\n".join(lines)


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
    base_instructions = str(intent.get("instructions") or "").strip()
    human_feedback = str((state.get("human_decision") or {}).get("feedback") or "").strip()
    if human_action == "re_research" and human_feedback:
        focus_instructions = human_feedback
        query_instructions = (
            f"PRIMARY USER RESEARCH INSTRUCTION (MUST FOLLOW): {human_feedback}"
            + (f"\nBase post context: {base_instructions}" if base_instructions else "")
        )
    elif human_feedback:
        focus_instructions = human_feedback
        query_instructions = f"{base_instructions}\nExtra research focus: {human_feedback}".strip()
    else:
        focus_instructions = base_instructions
        query_instructions = base_instructions

    profile = state.get("thread_profile", {})
    query_prompt = render_prompt(
        "research_queries",
        topic=topic,
        instructions=query_instructions or "None",
    )
    raw_queries = await invoke_llm(
        "fast",
        [HumanMessage(content=query_prompt)],
        fast_model_override=profile.get("llm_fast_model"),
    )
    queries = _parse_queries_json(raw_queries, human_feedback or topic)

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

    bounded_sources = sources[:MAX_SOURCES_FOR_PROMPT]
    formatted_sources = _format_sources_bounded(bounded_sources)
    distill_prompt = render_prompt(
        "research_distill",
        topic=topic,
        focus_instructions=focus_instructions or "None",
        formatted_sources=formatted_sources,
    )
    try:
        notes = await invoke_llm(
            "fast",
            [HumanMessage(content=distill_prompt)],
            fast_model_override=profile.get("llm_fast_model"),
        )
    except Exception:
        # Retry with half as many snippets if TPM/size limit is hit; fall back cleanly if needed
        compact_prompt = render_prompt(
            "research_distill",
            topic=topic,
            focus_instructions=focus_instructions or "None",
            formatted_sources=_format_sources_bounded(
                bounded_sources, max_sources=5, max_snippet_chars=240, max_total_chars=2000
            ),
        )
        try:
            notes = await invoke_llm(
                "fast",
                [HumanMessage(content=compact_prompt)],
                fast_model_override=profile.get("llm_fast_model"),
            )
        except Exception:
            notes = _fallback_distilled_notes(bounded_sources)

    return {
        "search_queries": queries,
        "research_notes": notes.strip(),
        "sources": bounded_sources,
    }
