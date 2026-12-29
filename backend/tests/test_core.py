"""Unit and integration tests for Phase 1 backend foundation (synthetic data only)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from app.db.database import connect, init_db
from app.providers.base import PolicyBlockedError
from app.providers.none_provider import NoneProvider
from app.services.case_service import (
    assert_ai_allowed,
    create_case,
    delete_document,
    import_local_document,
)
from app.services.extraction_service import (
    downgrade_unverified_quotes,
    extract_deterministic_claims,
    is_form_hint,
    repair_page_numbers,
    suggest_due_date,
    validate_extraction_payload,
)
from app.services.text_extraction import extract_pages_from_file


def test_import_deduplicates_and_cascades_delete(tmp_path: Path) -> None:
    db_path = tmp_path / "planner.db"
    storage_dir = tmp_path / "documents"
    sample_file = tmp_path / "synthetic_notice.txt"
    sample_file.write_text(
        "Aktenzeichen: SYN-2026-001\nBitte antworten Sie bis zum 15.01.2027.\n",
        encoding="utf-8",
    )

    conn = connect(db_path)
    init_db(conn)
    case = create_case(conn, title="Synthetic Test Case", category="care")

    doc1, created1 = import_local_document(
        conn, source_path=sample_file, storage_dir=storage_dir, case_id=case["id"]
    )
    doc2, created2 = import_local_document(
        conn, source_path=sample_file, storage_dir=storage_dir, case_id=case["id"]
    )
    assert created1 is True
    assert created2 is False
    assert doc1["id"] == doc2["id"]
    assert (storage_dir / doc1["storage_path"]).exists()

    pages = extract_pages_from_file(sample_file)
    assert len(pages) == 1
    assert pages[0].method == "embedded"

    conn.execute(
        """
        INSERT INTO document_texts (id, document_id, version, page_number, method, quality_score, needs_review, text_content)
        VALUES ('t1', ?, 1, 1, 'embedded', ?, ?, ?)
        """,
        (doc1["id"], pages[0].quality_score, int(pages[0].needs_review), pages[0].text_content),
    )
    conn.commit()

    assert delete_document(conn, document_id=doc1["id"], storage_dir=storage_dir) is True
    assert not (storage_dir / doc1["storage_path"]).exists()
    assert conn.execute("SELECT COUNT(*) FROM document_texts").fetchone()[0] == 0


def test_ai_policy_is_opt_in(tmp_path: Path) -> None:
    conn = connect(tmp_path / "planner.db")
    init_db(conn)
    case = create_case(conn, title="Sensitive Synthetic Case")

    with pytest.raises(PolicyBlockedError):
        assert_ai_allowed(conn, case["id"], ai_enabled_globally=False)

    with pytest.raises(PolicyBlockedError):
        assert_ai_allowed(conn, case["id"], ai_enabled_globally=True)


def test_deterministic_extraction_and_none_provider() -> None:
    pages = [
        {
            "page_number": 1,
            "text_content": (
                "Aktenzeichen: DEMO-42-AB\n"
                "Frist: Unterlagen bitte bis zum 20.02.2027 einreichen.\n"
                "Frist: Rückmeldung folgt ohne Datum.\n"
            ),
        }
    ]
    claims = extract_deterministic_claims(pages)
    assert any(c["claim_type"] == "reference" and c["normalized_value"] == "DEMO-42-AB" for c in claims)

    deadline_with_date = [c for c in claims if c["claim_type"] == "deadline" and c["normalized_value"] == "2027-02-20"]
    deadline_without_date = [c for c in claims if c["claim_type"] == "deadline" and c["normalized_value"] is None]
    assert len(deadline_with_date) == 1
    assert len(deadline_without_date) == 1
    assert deadline_without_date[0]["confidence"] <= 0.5

    payload = NoneProvider().extract(
        document_id="doc-1",
        pages=pages,
        prompt_version="v1",
        ai_processing_allowed=False,
    )
    assert validate_extraction_payload(payload, page_count=1) == []


def test_yearless_deadline_and_undated_requirement_remain_unambiguous() -> None:
    claims = extract_deterministic_claims([{
        "page_number": 1,
        "text_content": "Frist: Bitte bis zum 31.12. antworten.\nBitte senden Sie die Unterlagen ein.",
    }])
    assert claims[0]["normalized_value"] is None
    assert claims[1]["claim_type"] == "requirement"
    assert claims[1]["origin_category"] == "direct"
    mixed = extract_deterministic_claims([{
        "page_number": 1,
        "text_content": "Frist: Schreiben vom 01.01.2027, bitte bis zum 31.12. antworten.",
    }])
    assert mixed[0]["normalized_value"] is None


def test_ai_claims_require_existing_page_and_verbatim_source() -> None:
    pages = [{"page_number": 1, "text_content": "Bitte bis zum 15.01.2027 antworten."}]
    claim = {
        "claim_type": "deadline", "origin_category": "direct",
        "raw_text": "Bitte bis zum 15.01.2027 antworten.",
        "normalized_value": "2027-01-15", "page_number": 1, "confidence": 0.8, "rationale": None,
    }
    payload = {
        "schema_version": "extraction.v1", "claims": [claim], "warnings": [],
        "document_summary": {
            "document_type": "letter", "document_date": None, "sender": None,
            "recipient": None, "reference_numbers": [],
        },
    }
    assert validate_extraction_payload(payload, 1, pages) == []
    assert validate_extraction_payload({**payload, "claims": [{**claim, "page_number": 2}]}, 1, pages)
    assert validate_extraction_payload({**payload, "claims": [{**claim, "raw_text": "Erfunden"}]}, 1, pages)
    assert validate_extraction_payload({**payload, "claims": [{**claim, "normalized_value": "2035-01-01"}]}, 1, pages)

    multi_date_claim = {
        **claim,
        "raw_text": "Schreiben vom 01.01.2027, bitte bis zum 15.01.2027 antworten.",
    }
    multi_date_pages = [{"page_number": 1, "text_content": multi_date_claim["raw_text"]}]
    assert validate_extraction_payload(
        {**payload, "claims": [multi_date_claim]}, 1, multi_date_pages
    ) == []
    assert validate_extraction_payload(
        {**payload, "claims": [{**multi_date_claim, "normalized_value": "2027-01-16"}]},
        1,
        multi_date_pages,
    )

    iso_date_claim = {
        **claim,
        "raw_text": "Bitte bis zum 2027-01-15 antworten.",
    }
    iso_date_pages = [{"page_number": 1, "text_content": iso_date_claim["raw_text"]}]
    assert validate_extraction_payload(
        {**payload, "claims": [iso_date_claim]}, 1, iso_date_pages
    ) == []

    spaced_date_claim = {
        **claim,
        "raw_text": "Bitte bis zum 15. 01. 2027 antworten.",
    }
    spaced_date_pages = [{"page_number": 1, "text_content": spaced_date_claim["raw_text"]}]
    assert validate_extraction_payload(
        {**payload, "claims": [spaced_date_claim]}, 1, spaced_date_pages
    ) == []


@pytest.mark.parametrize("quote, expected_shapes, yearless", [
    ("Bitte bis zum 15/01/2027 antworten.", ["dd/dd/dddd"], False),
    ("Bitte bis zum 15.01. antworten.", [], True),
    ("Bitte bis zum 15. Januar antworten.", [], True),
    ("Bitte innerhalb von zwei Wochen antworten.", [], False),
])
def test_date_validation_diagnostics_identify_missing_source_dates(
    quote: str, expected_shapes: list[str], yearless: bool,
) -> None:
    pages = [{"page_number": 1, "text_content": "Datum: 15.01.2027\n" + quote}]
    payload = NoneProvider().extract(
        document_id="synthetic", pages=pages, prompt_version="extraction.v1",
        ai_processing_allowed=False,
    )
    payload["claims"] = [{
        "claim_type": "deadline", "origin_category": "direct", "raw_text": quote,
        "normalized_value": "2027-01-15", "page_number": 1,
        "confidence": 0.8, "rationale": None,
    }]
    diagnostics = []
    errors = validate_extraction_payload(payload, 1, pages, diagnostics=diagnostics)
    assert errors == ["claims[0].normalized_value is not supported by the source."]
    assert diagnostics == [{
        "claim_index": 0, "errors": errors,
        "reason": "no_recognized_source_date", "source_date_count": 0,
        "source_has_yearless_date": yearless,
        "normalized_date_in_page": True, "source_numeric_date_shapes": expected_shapes,
    }]


@pytest.mark.parametrize("text, expected", [
    ("Antrag bis zum 31.12. einreichen.", "2026-12-31"),
    ("Antrag bis zum 15. Januar einreichen.", "2027-01-15"),
    ("Termin im ersten Kalenderhalbjahr 2027 vereinbaren.", "2027-06-30"),
    ("Frist 29.02. beachten.", "2028-02-29"),
    ("Zwischen 01.03. und 31.03. einreichen.", None),
    ("Bitte bis zum 15.01.2027 antworten.", None),
])
def test_suggested_due_date_for_incomplete_dates(text: str, expected: str | None) -> None:
    assert suggest_due_date(text, date(2026, 12, 29)) == expected


def test_nonexistent_page_number_is_repaired_only_for_a_unique_quote() -> None:
    pages = [
        {"page_number": 1, "text_content": "Seite 2 von 4\nBitte Nachweis senden."},
        {"page_number": 2, "text_content": "Anlage"},
    ]
    payload = {"claims": [
        {"raw_text": "Bitte Nachweis senden.", "page_number": 4},
        {"raw_text": "Nicht enthalten.", "page_number": 4},
    ]}
    repair_page_numbers(payload, pages)
    assert [claim["page_number"] for claim in payload["claims"]] == [1, 4]


@pytest.mark.parametrize("text, hint", [
    ("Hinweis: Bitte schreiben Sie gut lesbar und übernehmen alle Felder", True),
    ("Bitte tragen Sie die Nummer des Vorgangs ein.", True),
    ("Hinweise: Bitte füllen Sie das Formular leserlich aus.", True),
    ("5) Ausfüllen des Antragsformulars für Dritte:", True),
    ("Bitte füllen Sie den Antrag leserlich aus und senden Sie ihn zurück.", False),
    ("Bitte leserlich ausfüllen, Frist beachten.", False),
    ("Bitte senden Sie den Antrag per Post an folgende Adresse:", False),
    ("Antrag ist von diesem zu unterschreiben.", False),
])
def test_form_hints_are_recognized_without_hiding_actions(text: str, hint: bool) -> None:
    assert is_form_hint(text) is hint


def test_non_verbatim_quote_is_demoted_instead_of_rejecting_the_response() -> None:
    pages = [{"page_number": 1, "text_content": "Bitte bis zum 15.01.2027 antworten."}]
    payload = NoneProvider().extract(
        document_id="synthetic", pages=pages, prompt_version="extraction.v1",
        ai_processing_allowed=False,
    )
    payload["claims"] = [{
        "claim_type": "deadline", "origin_category": "direct", "raw_text": "Antwort bis 15.01.2027",
        "normalized_value": "2027-01-15", "page_number": page, "confidence": 0.9, "rationale": None,
    } for page in (1, 7)]
    unverified = downgrade_unverified_quotes(payload, pages)
    assert unverified == [0, 1]
    assert validate_extraction_payload(payload, 1, pages, unverified=unverified) == []
    assert [
        (c["origin_category"], c["normalized_value"], c["confidence"], c["page_number"])
        for c in payload["claims"]
    ] == [("ai_recommendation", None, 0.3, 1), ("ai_recommendation", None, 0.3, None)]


def test_pdf_uses_ocr_only_for_low_quality_pages(tmp_path: Path, monkeypatch) -> None:
    fitz = pytest.importorskip("fitz")
    path = tmp_path / "synthetic.pdf"
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), "Synthetic embedded text " * 8)
        pdf.new_page()
        pdf.save(str(path))
    calls = []

    def fake_ocr(image_path, *, tesseract_path, language):
        assert image_path.is_file()
        calls.append((tesseract_path, language))
        return "Synthetic OCR text " * 10

    monkeypatch.setattr("app.services.text_extraction.run_tesseract_on_image", fake_ocr)
    pages = extract_pages_from_file(path, ocr_enabled=True, tesseract_path="fake", ocr_language="deu")
    assert [page.method for page in pages] == ["embedded", "tesseract_ocr"]
    assert calls == [("fake", "deu")]


def test_paperless_text_does_not_invent_page_or_auto_task(tmp_path: Path) -> None:
    from app.server import _extract_and_persist

    conn = connect(tmp_path / "planner.db")
    init_db(conn)
    case = create_case(conn, title="Synthetic")
    source = tmp_path / "paperless.txt"
    source.write_text(
        "Synthetisches Schreiben für einen ausschließlich fiktiven Vorgang.\n"
        "Frist: Bitte bis zum 15.01.2027 antworten.",
        encoding="utf-8",
    )
    doc, _ = import_local_document(
        conn, source_path=source, storage_dir=tmp_path / "docs", case_id=case["id"], source_type="paperless"
    )
    result = _extract_and_persist(conn, tmp_path / "docs", doc["id"], auto_create_tasks=True)
    assert result["page_count"] == 0
    assert conn.execute("SELECT page_number FROM document_claims").fetchone()[0] is None
    assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
    conn.close()


def test_conflict_requires_matching_subject(tmp_path: Path) -> None:
    from app.server import _extract_and_persist

    conn = connect(tmp_path / "planner.db")
    init_db(conn)
    case = create_case(conn, title="Synthetic")
    for index, text in enumerate((
        "Frist: Antrag bis zum 15.01.2027 einreichen.",
        "Frist: Nachweis bis zum 20.02.2027 einreichen.",
        "Frist: Antrag bis zum 25.02.2027 einreichen.",
    )):
        source = tmp_path / f"synthetic-{index}.txt"
        source.write_text(text, encoding="utf-8")
        doc, _ = import_local_document(conn, source_path=source, storage_dir=tmp_path / "docs", case_id=case["id"])
        _extract_and_persist(conn, tmp_path / "docs", doc["id"])
    assert conn.execute("SELECT COUNT(*) FROM contradictions").fetchone()[0] == 1
    conn.close()
