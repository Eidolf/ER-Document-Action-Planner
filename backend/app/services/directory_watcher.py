"""Automatic directory scanner and optional background watcher."""

from __future__ import annotations

import sqlite3
import logging
import threading
from pathlib import Path
from typing import Any, Callable

from app.services.case_service import import_local_document

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf"}
logger = logging.getLogger(__name__)


def scan_watch_directory(
    conn: sqlite3.Connection,
    *,
    watch_dir: Path,
    storage_dir: Path,
    extract_fn: Callable[[sqlite3.Connection, Path, str], dict[str, Any]],
    case_id: str | None = None,
) -> dict[str, Any]:
    """Scan watch_dir for supported files, deduplicate by SHA-256, and extract new ones."""
    if not watch_dir.is_dir():
        return {"scanned": 0, "imported": 0, "duplicates": 0, "errors": [f"Directory not found: {watch_dir}"]}

    scanned = 0
    imported = 0
    duplicates = 0
    errors: list[str] = []

    for entry in sorted(watch_dir.iterdir()):
        if not entry.is_file() or entry.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        scanned += 1
        doc = None
        created = False
        try:
            doc, created = import_local_document(
                conn,
                source_path=entry,
                storage_dir=storage_dir,
                case_id=case_id,
                source_type="local_dir",
            )
            if created or doc["status"] == "failed":
                extract_fn(conn, storage_dir, doc["id"])
                imported += 1
            else:
                duplicates += 1
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            if doc is not None and (created or doc["status"] == "failed"):
                conn.execute("UPDATE documents SET status = 'failed' WHERE id = ?", (doc["id"],))
                conn.commit()
            errors.append(f"{entry.name}: {exc}")

    return {
        "scanned": scanned,
        "imported": imported,
        "duplicates": duplicates,
        "errors": errors,
    }


class DirectoryWatcherThread(threading.Thread):
    """Lightweight daemon thread that periodically invokes scan_fn."""

    def __init__(self, interval_seconds: int, scan_fn: Callable[[], None]) -> None:
        super().__init__(daemon=True)
        self._interval = max(5, int(interval_seconds))
        self._scan_fn = scan_fn
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._scan_fn()
            except Exception:  # noqa: BLE001
                logger.error("Directory watcher failed; check the configured directory and application state.")
            self._stop_event.wait(self._interval)
