"""Deterministic contradiction detection across claims in a case."""

from __future__ import annotations

import sqlite3
import re
import uuid
from typing import Any


def _deadline_subject(text: str) -> str:
    text = re.sub(r"\b\d{1,2}\.\d{1,2}\.\d{4}\b", " ", text.casefold())
    return " ".join(re.findall(r"\w+", text))


def detect_case_contradictions(conn: sqlite3.Connection, case_id: str) -> list[dict[str, Any]]:
    """Detect simple deadline/reference conflicts across distinct documents in a case."""
    rows = conn.execute(
        """
        SELECT id, document_id, claim_type, normalized_value, raw_text
        FROM document_claims
        WHERE case_id = ? AND claim_type = 'deadline' AND normalized_value IS NOT NULL
              AND review_status != 'rejected'
        ORDER BY document_id
        """,
        (case_id,),
    ).fetchall()

    created: list[dict[str, Any]] = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            if a["document_id"] == b["document_id"]:
                continue
            subject = _deadline_subject(a["raw_text"])
            if len(subject) < 15 or subject != _deadline_subject(b["raw_text"]):
                continue
            if a["normalized_value"] != b["normalized_value"]:
                existing = conn.execute(
                    """
                    SELECT id FROM contradictions
                    WHERE case_id = ? AND ((claim_a_id = ? AND claim_b_id = ?) OR (claim_a_id = ? AND claim_b_id = ?))
                    """,
                    (case_id, a["id"], b["id"], b["id"], a["id"]),
                ).fetchone()
                if existing is not None:
                    continue
                cid = str(uuid.uuid4())
                summary = (
                    f"Möglicherweise abweichende Fristwerte für dieselbe Formulierung: "
                    f"{a['normalized_value']} vs. {b['normalized_value']}"
                )
                conn.execute(
                    """
                    INSERT INTO contradictions (id, case_id, claim_a_id, claim_b_id, summary, status)
                    VALUES (?, ?, ?, ?, ?, 'open')
                    """,
                    (cid, case_id, a["id"], b["id"], summary),
                )
                created.append({"id": cid, "case_id": case_id, "summary": summary, "status": "open"})
    if created:
        conn.commit()
    return created
