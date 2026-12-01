"""Tavily web search client for grounded LinkedIn post research."""

from typing import Literal

import httpx

from app.config import get_settings

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


class SearchNotConfiguredError(RuntimeError):
    """Raised when TAVILY_API_KEY is missing."""


async def tavily_search(
    query: str,
    *,
    search_depth: Literal["basic", "advanced"] = "basic",
    max_results: int | None = None,
) -> list[dict[str, str]]:
    """Query Tavily Search API and return normalized source snippets."""
    settings = get_settings()
    if not settings.TAVILY_API_KEY:
        raise SearchNotConfiguredError(
            "TAVILY_API_KEY is not set. Add it to .env for web research."
        )

    payload = {
        "query": query,
        "search_depth": search_depth,
        "max_results": max_results or settings.SEARCH_MAX_RESULTS,
        "include_answer": False,
        "include_raw_content": False,
    }
    headers = {
        "Authorization": f"Bearer {settings.TAVILY_API_KEY}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(TAVILY_SEARCH_URL, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

    results: list[dict[str, str]] = []
    for item in data.get("results", []):
        url = str(item.get("url") or "").strip()
        if not url:
            continue
        results.append(
            {
                "title": str(item.get("title") or url).strip(),
                "url": url,
                "snippet": str(item.get("content") or "").strip(),
            }
        )
    return results


async def run_research_queries(queries: list[str]) -> list[dict[str, object]]:
    """Run primary (advanced) + follow-up (basic) queries and deduplicate by URL."""
    seen_urls: set[str] = set()
    sources: list[dict[str, object]] = []

    for idx, query in enumerate(queries[:4]):
        depth: Literal["basic", "advanced"] = "advanced" if idx == 0 else "basic"
        hits = await tavily_search(query, search_depth=depth)
        for hit in hits:
            if hit["url"] in seen_urls:
                continue
            seen_urls.add(hit["url"])
            sources.append(
                {
                    "id": len(sources) + 1,
                    "title": hit["title"],
                    "url": hit["url"],
                    "snippet": hit["snippet"],
                }
            )
    return sources
