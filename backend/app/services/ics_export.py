"""RFC-5545 compliant ICS calendar export for events and dated tasks."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone


def _escape_ics(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _format_date(value: str) -> str | None:
    cleaned = value.strip()[:10].replace("-", "")
    if len(cleaned) == 8 and cleaned.isdigit():
        return cleaned
    return None


def export_case_ics(conn: sqlite3.Connection, case_id: str) -> str:
    """Generate an RFC-5545 calendar string for a case's dated tasks and events."""
    now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//ER Document Action Planner//MVP//DE",
        "CALSCALE:GREGORIAN",
    ]

    events = conn.execute(
        "SELECT id, title, starts_at, status FROM events WHERE case_id = ? AND status = 'active'",
        (case_id,),
    ).fetchall()
    for ev in events:
        dt = _format_date(ev["starts_at"] or "")
        if not dt:
            continue
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:event-{ev['id']}@er-dap.local",
                f"DTSTAMP:{now_stamp}",
                f"DTSTART;VALUE=DATE:{dt}",
                f"SUMMARY:{_escape_ics(ev['title'])}",
                "END:VEVENT",
            ]
        )

    tasks = conn.execute(
        "SELECT id, title, due_date, origin_category, status FROM tasks WHERE case_id = ? AND due_date IS NOT NULL AND status != 'cancelled'",
        (case_id,),
    ).fetchall()
    for task in tasks:
        dt = _format_date(task["due_date"] or "")
        if not dt:
            continue
        summary = f"[{task['origin_category']}] {task['title']}"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:task-{task['id']}@er-dap.local",
                f"DTSTAMP:{now_stamp}",
                f"DTSTART;VALUE=DATE:{dt}",
                f"SUMMARY:{_escape_ics(summary)}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
