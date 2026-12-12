"""Search YouTube with yt-dlp (no API key). Returns plain dicts; nothing is downloaded."""

import logging
from typing import Any

logger = logging.getLogger("alexa.youtube")


def search_youtube(query: str, limit: int = 5) -> list[dict[str, Any]]:
    import yt_dlp  # imported lazily: only needed when the user asks for YouTube

    options = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "socket_timeout": 10,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
    results = []
    for entry in (info or {}).get("entries") or []:
        video_id = entry.get("id")
        if not video_id or entry.get("ie_key", "Youtube") not in ("Youtube", None):
            continue
        results.append(
            {
                "id": video_id,
                "title": (entry.get("title") or "Untitled")[:200],
                "channel": (entry.get("channel") or entry.get("uploader") or "")[:100],
                "duration": entry.get("duration"),
            }
        )
    return results[:limit]
