"""Action plan blocks and contacts (synthetic data only)."""

from __future__ import annotations

from pathlib import Path

from app.db.database import connect, init_db
from app.server import _extract_and_persist
from app.services.action_plan import action_plan_title, extract_action_plan_claims
from app.services.case_service import create_case, delete_document, import_local_document
from app.services.contacts import build_vcard, extract_contacts

BLOCK = """Projektübersicht:

Abschluss der Unterlagen.
Vereinbarte Maßnahme:

Unterlagen für das Projekt zusammenstellen und zur weiteren
Bearbeitung einreichen.

Verantwortliche Person: Zu erledigen bis: Stand der Umsetzung:
Erika Muster 15.03.2027 offen
"""

CONTACT_TEXT = """Beispiel GmbH
Frau Erika Muster
Beispielweg 3
12345 Musterstadt
Telefon: 0123 456-78
Fax: 0123 456-79
E-Mail: beratung@example.invalid
"""


def test_action_plan_blocks_are_extracted_with_date_and_title() -> None:
    pages = [
        {"page_number": 1, "text_content": BLOCK + BLOCK.replace("15.03.2027 offen", "01.02.2027 erledigt")},
        {"page_number": 2, "text_content": "Vereinbarte Maßnahme:\nUnterlagen prüfen."},
        {"page_number": 3, "text_content": "Zu erledigen bis:\nStand der Umsetzung:\n30.04.2027\noffen"},
    ]
    claims = extract_action_plan_claims(pages)
    assert [(c["claim_type"], c["normalized_value"], c["page_number"]) for c in claims] == [
        ("deadline", "2027-03-15", 1),
        ("status_update", "2027-02-01", 1),
        ("deadline", "2027-04-30", 2),
    ]
    assert action_plan_title(claims[0]["raw_text"]) == (
        "Unterlagen für das Projekt zusammenstellen und zur weiteren Bearbeitung einreichen."
    )
    assert claims[0]["raw_text"].endswith("15.03.2027 offen")


def test_contacts_are_stored_once_exported_and_deleted_with_document(tmp_path: Path) -> None:
    contact = extract_contacts([{"page_number": 1, "text_content": CONTACT_TEXT}])[0]
    assert contact == {
        "name": "Frau Erika Muster", "organization": "Beispiel GmbH",
        "phone": "0123 456-78", "fax": "0123 456-79", "email": "beratung@example.invalid",
        "address": "Beispielweg 3, 12345 Musterstadt",
    }
    vcard = build_vcard(contact)
    assert "N;CHARSET=UTF-8:Muster;Erika;;Frau;\r\n" in vcard
    assert "ADR;WORK;CHARSET=UTF-8:;;Beispielweg 3;Musterstadt;;12345;\r\n" in vcard

    conn = connect(tmp_path / "planner.db")
    init_db(conn)
    init_db(conn)
    case = create_case(conn, title="Synthetic")
    source = tmp_path / "plan.txt"
    source.write_text(BLOCK + "\n" + CONTACT_TEXT, encoding="utf-8")
    doc, _ = import_local_document(conn, source_path=source, storage_dir=tmp_path / "docs", case_id=case["id"])
    first = _extract_and_persist(conn, tmp_path / "docs", doc["id"], auto_create_tasks=True)
    second = _extract_and_persist(conn, tmp_path / "docs", doc["id"])
    assert (first["contacts_created"], second["contacts_created"], second["claims_created"]) == (1, 0, 0)
    assert conn.execute("SELECT document_id FROM contacts").fetchone()[0] == doc["id"]
    # The measure line also matches the line-based rules and must not appear twice.
    assert conn.execute("SELECT COUNT(*) FROM document_claims").fetchone()[0] == 1
    assert conn.execute("SELECT due_date FROM tasks WHERE title LIKE 'Unterlagen für das Projekt%'").fetchone()[0] == "2027-03-15"
    delete_document(conn, document_id=doc["id"], storage_dir=tmp_path / "docs")
    assert conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] == 0
    conn.close()
