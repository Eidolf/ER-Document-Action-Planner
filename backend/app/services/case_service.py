"""Case, document import (with SHA-256 dedup), and cascading deletion service."""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.providers.base import PolicyBlockedError


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_case(
    conn: sqlite3.Connection,
    *,
    title: str,
    category: str = "other",
    sensitivity_tier: int = 2,
    ai_processing_allowed: bool = False,
) -> dict[str, Any]:
    case_id = str(uuid.uuid4())
    now = _utc_now()
    conn.execute(
        """
        INSERT INTO cases (id, title, category, status, sensitivity_tier, ai_processing_allowed, created_at, updated_at)
        VALUES (?, ?, ?, 'active', ?, ?, ?, ?)
        """,
        (case_id, title, category, sensitivity_tier, int(ai_processing_allowed), now, now),
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone())


def import_local_document(
    conn: sqlite3.Connection,
    *,
    source_path: Path,
    storage_dir: Path,
    case_id: str | None = None,
    source_type: str = "local_file",
) -> tuple[dict[str, Any], bool]:
    """Import a local document with SHA-256 deduplication.

    Returns (document_row, created). If the file hash already exists, no
    duplicate document row or copy is created.
    """
    file_hash = sha256_file(source_path)
    existing = conn.execute("SELECT * FROM documents WHERE sha256 = ?", (file_hash,)).fetchone()
    if existing is not None:
        return dict(existing), False

    document_id = str(uuid.uuid4())
    storage_dir.mkdir(parents=True, exist_ok=True)
    target_name = f"{document_id}{source_path.suffix.lower()}"
    target_path = storage_dir / target_name
    shutil.copy2(source_path, target_path)

    now = _utc_now()
    conn.execute(
        """
        INSERT INTO documents (
            id, case_id, filename, sha256, source_type, page_count, status, storage_path, imported_at
        )
        VALUES (?, ?, ?, ?, ?, 0, 'imported', ?, ?)
        """,
        (document_id, case_id, source_path.name, file_hash, source_type, target_name, now),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    return dict(row), True


def assert_ai_allowed(conn: sqlite3.Connection, case_id: str, ai_enabled_globally: bool) -> None:
    """Enforce global and per-case opt-in before calling any external AI provider."""
    if not ai_enabled_globally:
        raise PolicyBlockedError("Global AI processing is disabled.")
    row = conn.execute("SELECT ai_processing_allowed FROM cases WHERE id = ?", (case_id,)).fetchone()
    if row is None or not bool(row["ai_processing_allowed"]):
        raise PolicyBlockedError("AI processing is disabled for this case.")


def delete_document(conn: sqlite3.Connection, *, document_id: str, storage_dir: Path) -> bool:
    """Delete a document, its stored file, and all cascading DB rows."""
    row = conn.execute("SELECT storage_path FROM documents WHERE id = ?", (document_id,)).fetchone()
    if row is None:
        return False
    stored_file = storage_dir / row["storage_path"]
    tasks = conn.execute(
        """SELECT t.id FROM tasks t JOIN document_claims c ON c.id = t.source_claim_id
           WHERE c.document_id = ?""",
        (document_id,),
    ).fetchall()
    for task in tasks:
        delete_task(conn, task_id=task["id"], storage_dir=storage_dir, commit=False)
    for table in ("events", "contacts"):
        conn.execute(
            f"DELETE FROM {table} WHERE source_claim_id IN "
            "(SELECT id FROM document_claims WHERE document_id = ?)",
            (document_id,),
        )
    if stored_file.exists():
        stored_file.unlink()
    conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    conn.commit()
    return True


def delete_task(
    conn: sqlite3.Connection, *, task_id: str, storage_dir: Path, commit: bool = True
) -> bool:
    if conn.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone() is None:
        return False
    attachments = conn.execute(
        "SELECT storage_path FROM task_attachments WHERE task_id = ?", (task_id,)
    ).fetchall()
    for attachment in attachments:
        path = storage_dir / "attachments" / attachment["storage_path"]
        if path.exists():
            path.unlink()
    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    if commit:
        conn.commit()
    return True


def delete_claim(
    conn: sqlite3.Connection, *, claim_id: str, storage_dir: Path, commit: bool = True
) -> bool:
    if conn.execute("SELECT 1 FROM document_claims WHERE id = ?", (claim_id,)).fetchone() is None:
        return False
    tasks = conn.execute("SELECT id FROM tasks WHERE source_claim_id = ?", (claim_id,)).fetchall()
    for task in tasks:
        delete_task(conn, task_id=task["id"], storage_dir=storage_dir, commit=False)
    for table in ("events", "contacts"):
        conn.execute(f"DELETE FROM {table} WHERE source_claim_id = ?", (claim_id,))
    conn.execute("DELETE FROM document_claims WHERE id = ?", (claim_id,))
    if commit:
        conn.commit()
    return True
