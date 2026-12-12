"""Daily copy of the SQLite database (online backup API: safe while Alexa is running)."""

import logging
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("alexa.backup")


def backup_database(database_url: str, dest_dir: Path, now: datetime, keep: int = 7) -> Path | None:
    if not database_url.startswith("sqlite:///"):
        return None  # other databases have their own backup tools
    source = Path(database_url.removeprefix("sqlite:///"))
    if not source.exists():
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / f"alexa-{now:%Y%m%d-%H%M%S}.db"
    # closing(): sqlite3's own context manager only commits; it never closes the file.
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    # Keep only the newest `keep` backups (these files are Alexa's own copies).
    for old in sorted(dest_dir.glob("alexa-*.db"))[:-keep]:
        old.unlink()
    logger.info("Database backed up to %s", target.name)
    return target
