"""Task lifecycle, dependency cycle check, and audit logging."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any


VALID_STATUSES = {"open", "in_progress", "waiting", "done", "cancelled"}
VALID_ORIGINS = {"direct", "derived", "ai_recommendation"}
VALID_PRIORITIES = {"low", "medium", "high", "critical"}
_UNSET = object()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_task(
    conn: sqlite3.Connection,
    *,
    case_id: str | None,
    title: str,
    description: str | None = None,
    origin_category: str = "direct",
    priority: str = "medium",
    due_date: str | None = None,
    source_claim_id: str | None = None,
    rationale: str | None = None,
    confirmed_by_user: bool = False,
    commit: bool = True,
) -> dict[str, Any]:
    if origin_category not in VALID_ORIGINS:
        raise ValueError(f"Invalid origin_category: {origin_category}")
    if priority not in VALID_PRIORITIES:
        raise ValueError(f"Invalid priority: {priority}")

    task_id = str(uuid.uuid4())
    now = _utc_now()
    conn.execute(
        """
        INSERT INTO tasks (
            id, case_id, title, description, origin_category, status, priority,
            due_date, source_claim_id, rationale, confirmed_by_user, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            task_id,
            case_id,
            title.strip(),
            description,
            origin_category,
            priority,
            due_date,
            source_claim_id,
            rationale,
            int(confirmed_by_user),
            now,
            now,
        ),
    )
    conn.execute(
        """
        INSERT INTO task_actions (id, task_id, action_type, old_value, new_value, reason, created_at)
        VALUES (?, ?, 'created', NULL, 'open', ?, ?)
        """,
        (str(uuid.uuid4()), task_id, rationale or "Task created.", now),
    )
    if commit:
        conn.commit()
    return dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())


def update_task(
    conn: sqlite3.Connection,
    *,
    task_id: str,
    status: str | None = None,
    title: str | None = None,
    description: str | None = None,
    priority: str | None = None,
    due_date: str | None | object = _UNSET,
    confirmed_by_user: bool | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise KeyError(f"Task not found: {task_id}")
    current = dict(row)

    requires_reason = bool(current["confirmed_by_user"]) or current["status"] in {"done", "cancelled"}
    if requires_reason and not (reason and reason.strip()):
        raise ValueError("A reason is required when modifying a confirmed or completed task.")

    new_status = status if status is not None else current["status"]
    if new_status not in VALID_STATUSES:
        raise ValueError(f"Invalid status: {new_status}")

    new_priority = priority if priority is not None else current["priority"]
    if new_priority not in VALID_PRIORITIES:
        raise ValueError(f"Invalid priority: {new_priority}")

    new_title = title.strip() if title is not None else current["title"]
    new_description = description if description is not None else current["description"]
    if due_date is not _UNSET and due_date is not None and not isinstance(due_date, str):
        raise ValueError("due_date must be a string or null.")
    new_due = current["due_date"] if due_date is _UNSET else due_date
    new_confirmed = int(confirmed_by_user) if confirmed_by_user is not None else current["confirmed_by_user"]
    now = _utc_now()

    conn.execute(
        """
        UPDATE tasks
        SET title = ?, description = ?, status = ?, priority = ?, due_date = ?, confirmed_by_user = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_title, new_description, new_status, new_priority, new_due, new_confirmed, now, task_id),
    )
    action_type = "status_changed" if new_status != current["status"] else "edited"
    conn.execute(
        """
        INSERT INTO task_actions (id, task_id, action_type, old_value, new_value, reason, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (str(uuid.uuid4()), task_id, action_type, current["status"], new_status, reason, now),
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())


def has_dependency_cycle(
    conn: sqlite3.Connection, predecessor_id: str, successor_id: str
) -> bool:
    """Return True if adding predecessor -> successor would create a cycle."""
    if predecessor_id == successor_id:
        return True
    visited: set[str] = set()
    stack = [successor_id]
    while stack:
        current = stack.pop()
        if current == predecessor_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        rows = conn.execute(
            "SELECT successor_task_id FROM task_dependencies WHERE predecessor_task_id = ?",
            (current,),
        ).fetchall()
        stack.extend(row["successor_task_id"] for row in rows)
    return False


def add_dependency(
    conn: sqlite3.Connection,
    *,
    predecessor_task_id: str,
    successor_task_id: str,
    dependency_type: str = "blocks",
) -> dict[str, Any]:
    cycle = has_dependency_cycle(conn, predecessor_task_id, successor_task_id)
    conn.execute(
        """
        INSERT OR IGNORE INTO task_dependencies (predecessor_task_id, successor_task_id, dependency_type)
        VALUES (?, ?, ?)
        """,
        (predecessor_task_id, successor_task_id, dependency_type),
    )
    conn.commit()
    return {
        "predecessor_task_id": predecessor_task_id,
        "successor_task_id": successor_task_id,
        "dependency_type": dependency_type,
        "cycle_warning": cycle,
    }
