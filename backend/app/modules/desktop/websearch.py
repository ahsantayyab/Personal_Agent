"""Free web lookups for questions Alexa can't answer from memory.

Uses the official, free, key-less DuckDuckGo Instant Answer API (no scraping; only the
search words are sent). It knows people, places, definitions and facts; for anything
else Alexa opens a Google search in the browser.
"""

import logging
from typing import Any
from urllib.parse import quote_plus

import httpx2 as httpx

logger = logging.getLogger("alexa.websearch")

HEADERS = {"User-Agent": "AlexaSNA/0.1 (local personal assistant)"}


def google_search_url(query: str) -> str:
    return f"https://www.google.com/search?q={quote_plus(query)}"


def _duckduckgo(client: httpx.Client, query: str) -> list[dict[str, Any]]:
    data = client.get(
        "https://api.duckduckgo.com/",
        params={"q": query, "format": "json", "no_html": 1, "skip_disambig": 1},
    ).json()
    results = []
    if data.get("Answer"):
        results.append({"title": query, "snippet": str(data["Answer"])[:500], "url": "", "source": "DuckDuckGo"})
    if data.get("AbstractText"):
        results.append(
            {
                "title": data.get("Heading") or query,
                "snippet": data["AbstractText"][:700],
                "url": data.get("AbstractURL") or "",
                "source": data.get("AbstractSource") or "DuckDuckGo",
            }
        )
    return results


def web_search(query: str, limit: int = 3) -> list[dict[str, Any]]:
    """Return up to `limit` short text snippets about `query` (may be empty)."""
    results: list[dict[str, Any]] = []
    with httpx.Client(timeout=8.0, headers=HEADERS, follow_redirects=True) as client:
        try:
            results.extend(_duckduckgo(client, query))
        except (httpx.HTTPError, ValueError) as exc:
            logger.info("Web lookup failed: %s", type(exc).__name__)
    seen, unique = set(), []
    for item in results:
        key = item["snippet"][:80]
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique[:limit]
