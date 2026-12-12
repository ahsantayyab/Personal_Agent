"""Serve the built frontend (single-page app) from FastAPI.

In development the Vite dev server serves the frontend instead, so this is a no-op
when `frontend/dist` does not exist.
"""

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

logger = logging.getLogger("alexa.frontend")


def mount_frontend(app: FastAPI, dist_dir: Path) -> None:
    dist = dist_dir.resolve()
    index_file = dist / "index.html"
    if not index_file.is_file():
        logger.info("No frontend build at %s - serving API only", dist)
        return

    assets_dir = dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str) -> FileResponse:
        # Unknown API routes must stay JSON 404s, not the HTML app.
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")

        if full_path:
            candidate = (dist / full_path).resolve()
            # is_relative_to blocks path traversal outside the dist folder.
            if candidate.is_relative_to(dist) and candidate.is_file():
                return FileResponse(candidate)

        # Client-side routes (e.g. /tasks) all load the app shell.
        return FileResponse(index_file)
