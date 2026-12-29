"""Deterministic parser for action plan blocks."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

BLOCK_RE = re.compile(
    r"Vereinbarte\s+Maßnahme\s*:"
    r"(?:(?!Vereinbarte\s+Maßnahme).){0,1500}?"
    r"Zu\s+erledigen\s+bis\s*:"
    r"(?P<values>(?:(?!Vereinbarte\s+Maßnahme|Ihr\s+persönlicher).){0,300})",
    re.IGNORECASE | re.DOTALL,
)
DATE_RE = re.compile(r"\b(\d{1,2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{4})\b")
STATUS_RE = re.compile(r"\b(offen|erledigt|in\s+bearbeitung|in\s+umsetzung)\b", re.IGNORECASE)
TITLE_RE = re.compile(
    r"Vereinbarte\s+Maßnahme\s*:(.*?)(?:Verantwortliche\s+Person|Zu\s+erledigen\s+bis)",
    re.IGNORECASE | re.DOTALL,
)


def action_plan_title(raw_text: str) -> str | None:
    """Return the agreed measure of an action plan block as a one-line title."""
    match = TITLE_RE.search(raw_text)
    if not match:
        return None
    return " ".join(match.group(1).split())[:160] or None


def is_covered_by_plan(claim: dict[str, Any], plan_claims: list[dict[str, Any]]) -> bool:
    """Tell whether a task-like claim only repeats part of an action plan block."""
    if claim.get("claim_type") not in {"deadline", "appointment", "requirement"}:
        return False
    quote = " ".join(str(claim.get("raw_text", "")).split()).casefold()
    return any(
        quote in " ".join(plan["raw_text"].split()).casefold()
        and claim.get("normalized_value") in (None, plan["normalized_value"])
        for plan in plan_claims
    )


def extract_action_plan_claims(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create one claim per measure block, including blocks that cross a page break."""
    text = ""
    page_starts: list[tuple[int, int]] = []
    for page in pages:
        page_starts.append((len(text), int(page["page_number"])))
        text += str(page.get("text_content", "")) + "\n"

    claims: list[dict[str, Any]] = []
    for match in BLOCK_RE.finditer(text):
        values = match.group("values")
        end = match.start("values")
        due = None
        done = False
        found = DATE_RE.search(values)
        if found:
            day, month, year = map(int, found.groups())
            try:
                due = date(year, month, day).isoformat()
            except ValueError:
                due = None
            end += found.end()
            status = STATUS_RE.search(values[found.end():found.end() + 60])
            if status:
                end += status.end()
                done = status.group(1).casefold() == "erledigt"
        claims.append(
            {
                "claim_type": "status_update" if done else "deadline",
                "origin_category": "direct",
                "raw_text": text[match.start():end].strip(),
                "normalized_value": due,
                "page_number": [number for start, number in page_starts if start <= match.start()][-1],
                "line_hint": "action_plan",
                "confidence": 0.9 if due else 0.5,
                "rationale": "Matched action plan block.",
            }
        )
    return claims
