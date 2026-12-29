"""Integration tests for tasks, contradictions, ICS export, and HTTP server."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from app.config import Settings
from app.db.database import connect, init_db
from app.server import create_server
from app.services.case_service import create_case
from app.services.ics_export import export_case_ics
from app.services.task_service import add_dependency, create_task, update_task


def _request(url: str, method: str = "GET", payload: dict | None = None) -> tuple[int, str]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req) as resp:
        return resp.status, resp.read().decode("utf-8")


def test_task_reason_required_and_cycle_warning(tmp_path: Path) -> None:
    conn = connect(tmp_path / "planner.db")
    init_db(conn)
    case = create_case(conn, title="Synthetic Task Case")

    t1 = create_task(conn, case_id=case["id"], title="First step", due_date="2027-01-20", confirmed_by_user=True)
    t2 = create_task(conn, case_id=case["id"], title="Second step")

    with pytest.raises(ValueError, match="reason"):
        update_task(conn, task_id=t1["id"], status="done")

    updated = update_task(conn, task_id=t1["id"], status="done", reason="Completed in review")
    assert updated["status"] == "done"

    dep1 = add_dependency(conn, predecessor_task_id=t1["id"], successor_task_id=t2["id"])
    assert dep1["cycle_warning"] is False
    dep2 = add_dependency(conn, predecessor_task_id=t2["id"], successor_task_id=t1["id"])
    assert dep2["cycle_warning"] is True

    ics = export_case_ics(conn, case["id"])
    assert "BEGIN:VCALENDAR" in ics
    assert "DTSTART;VALUE=DATE:20270120" in ics
    update_task(conn, task_id=t1["id"], title="Updated", reason="Synthetic change")
    assert conn.execute("SELECT due_date FROM tasks WHERE id = ?", (t1["id"],)).fetchone()[0] == "2027-01-20"
    update_task(conn, task_id=t1["id"], due_date=None, reason="Date cleared")
    assert conn.execute("SELECT due_date FROM tasks WHERE id = ?", (t1["id"],)).fetchone()[0] is None


def test_live_http_api_and_frontend_roundtrip(tmp_path: Path) -> None:
    settings = Settings(
        database_path=tmp_path / "planner.db",
        storage_dir=tmp_path / "docs",
        ai_provider="none",
        ai_enabled_globally=False,
        max_upload_bytes=1024 * 1024,
        ocr_language="deu",
    )
    server = create_server(host="127.0.0.1", port=0, settings=settings)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        status, html = _request(f"{base}/")
        assert status == 200
        assert "ER Document Action Planner" in html

        status, logo = _request(f"{base}/logo.svg")
        assert status == 200
        assert "<svg" in logo

        status, body = _request(f"{base}/api/v1/health")
        assert status == 200
        assert json.loads(body)["status"] == "ok"

        status, body = _request(f"{base}/api/v1/cases", "POST", {"title": "HTTP Test Case", "category": "care"})
        assert status == 201
        case_id = json.loads(body)["id"]

        # Import two synthetic documents with conflicting deadlines
        status, _ = _request(
            f"{base}/api/v1/imports/local",
            "POST",
            {
                "case_id": case_id,
                "filename": "doc_a.txt",
                "content": "Aktenzeichen: HTTP-01\nFrist: bitte bis zum 10.02.2027 antworten.",
            },
        )
        assert status == 201
        status, body = _request(
            f"{base}/api/v1/imports/local",
            "POST",
            {
                "case_id": case_id,
                "filename": "doc_b.txt",
                "content": "Aktenzeichen: HTTP-01\nFrist: bitte bis zum 25.02.2027 antworten.",
            },
        )
        assert status == 201
        assert json.loads(body)["extraction"]["contradictions_created"] >= 1

        status, body = _request(f"{base}/api/v1/review/queue")
        assert status == 200
        claims = json.loads(body)["items"]
        deadline_claim = next(c for c in claims if c["claim_type"] == "deadline")

        status, body = _request(
            f"{base}/api/v1/claims/{deadline_claim['id']}/review",
            "POST",
            {"decision": "confirmed", "create_task": True},
        )
        assert status == 200
        assert json.loads(body)["task"] is not None

        status, ics = _request(f"{base}/api/v1/cases/{case_id}/export.ics")
        assert status == 200
        assert "BEGIN:VEVENT" in ics

        status, _ = _request(f"{base}/api/v1/cases/{case_id}", "DELETE")
        assert status == 200
    finally:
        server.shutdown()
        server.server_close()


def test_reindex_attachment_and_document_deletion(tmp_path: Path) -> None:
    from app.services.settings_service import update_settings

    settings = Settings(tmp_path / "planner.db", tmp_path / "docs", "none", False, 1024 * 1024, "deu")
    update_settings(tmp_path / "settings.json", {"auto_create_direct_deadline_tasks": True})
    server = create_server(host="127.0.0.1", port=0, settings=settings)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        _, body = _request(f"{base}/api/v1/cases", "POST", {"title": "Synthetic"})
        case_id = json.loads(body)["id"]
        _, body = _request(f"{base}/api/v1/imports/local", "POST", {
            "filename": "synthetic.txt", "case_id": case_id,
            "content": "Synthetisches Schreiben für einen ausschließlich fiktiven Testvorgang.\n"
            "Frist: Bitte bis zum 15.01.2027 antworten.",
        })
        doc_id = json.loads(body)["document"]["id"]
        _request(f"{base}/api/v1/cases/{case_id}/index", "POST", {})
        _, body = _request(f"{base}/api/v1/tasks")
        tasks = json.loads(body)["items"]
        assert len(tasks) == 1
        assert tasks[0]["source_claim_id"] is not None
        task_id = tasks[0]["id"]
        _request(f"{base}/api/v1/claims/{tasks[0]['source_claim_id']}/review", "POST", {
            "decision": "confirmed", "create_task": True, "due_date": None,
        })
        _, body = _request(f"{base}/api/v1/tasks")
        reviewed = json.loads(body)["items"]
        assert len(reviewed) == 1
        assert reviewed[0]["due_date"] is None
        assert reviewed[0]["confirmed_by_user"] == 1
        status, _ = _request(f"{base}/api/v1/tasks/{task_id}/attachments", "POST", {
            "filename": "example.txt", "content_base64": "dGVzdA==",
        })
        assert status == 201
        _, body = _request(f"{base}/api/v1/tasks/{task_id}/attachments")
        assert len(json.loads(body)["items"]) == 1
        _request(f"{base}/api/v1/documents/{doc_id}", "DELETE")
        _, body = _request(f"{base}/api/v1/tasks")
        assert json.loads(body)["items"] == []
        assert not list((settings.storage_dir / "attachments").iterdir())
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_invalid_ai_output_is_not_persisted(tmp_path: Path, monkeypatch) -> None:
    from app.providers.foundry_provider import FoundryProvider
    from app.server import _extract_and_persist
    from app.services.case_service import import_local_document
    from app.services.settings_service import AppSettings

    class FakeProvider(FoundryProvider):
        def extract(self, **kwargs):
            return {
                "schema_version": "wrong",
                "claims": [{
                    "claim_type": "deadline", "origin_category": "direct",
                    "raw_text": "Erfunden", "normalized_value": "2035-01-01", "page_number": 99,
                }],
            }

    monkeypatch.setattr("app.server.FoundryProvider", FakeProvider)
    monkeypatch.setattr("app.server.get_secret", lambda *args: "synthetic")
    conn = connect(tmp_path / "planner.db")
    init_db(conn)
    case = create_case(conn, title="Synthetic", ai_processing_allowed=True)
    source = tmp_path / "sample.txt"
    source.write_text("Bitte senden Sie den synthetischen Nachweis.", encoding="utf-8")
    doc, _ = import_local_document(conn, source_path=source, storage_dir=tmp_path / "docs", case_id=case["id"])
    cfg = AppSettings(ai_provider="foundry", ai_enabled_globally=True, foundry_endpoint="https://example.invalid")
    result = _extract_and_persist(
        conn, tmp_path / "docs", doc["id"], app_cfg=cfg, run_ai=True, auto_create_tasks=True,
    )
    assert result["ai_status"] == "failed"
    assert result["ai_error"].startswith("Invalid AI extraction")
    assert [row["raw_text"] for row in conn.execute("SELECT raw_text FROM document_claims")] == [
        "Bitte senden Sie den synthetischen Nachweis.",
    ]
    assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
    conn.close()


@pytest.mark.parametrize("debug_enabled", [False, True])
@pytest.mark.parametrize("normalized_value", ["2027-01-15", "2035-01-01"])
def test_ai_validation_debug_log(
    tmp_path: Path, monkeypatch, debug_enabled: bool, normalized_value: str,
) -> None:
    import io

    from app.providers.base import ProviderError
    from app.server import _extract_and_persist
    from app.services.case_service import import_local_document
    from app.services.settings_service import AppSettings

    text = "SYNTHETIC-PRIVATE-TEXT: Bitte bis zum 15.01.2027 antworten."
    payload = {
        "schema_version": "extraction.v1",
        "document_summary": {
            "document_type": "letter", "document_date": None, "sender": "SYNTHETIC-SENDER",
            "recipient": None, "reference_numbers": [],
        },
        "claims": [{
            "claim_type": "deadline", "origin_category": "direct", "raw_text": text,
            "normalized_value": normalized_value, "page_number": 1, "confidence": 0.8,
            "rationale": "SYNTHETIC-PRIVATE-RATIONALE",
        }],
        "warnings": ["SYNTHETIC-PRIVATE-WARNING"],
    }

    class FakeResponse(io.BytesIO):
        status = 200

    response_body = json.dumps({
        "choices": [{"message": {"content": json.dumps(payload)}}],
    }).encode("utf-8")
    monkeypatch.setattr(
        "app.providers.foundry_provider.urllib.request.urlopen",
        lambda *args, **kwargs: FakeResponse(response_body),
    )
    monkeypatch.setattr("app.server.get_secret", lambda *args: "SYNTHETIC-API-KEY")
    conn = connect(tmp_path / "planner.db")
    init_db(conn)
    case = create_case(conn, title="Synthetic", ai_processing_allowed=True)
    source = tmp_path / "sample.txt"
    source.write_text(text, encoding="utf-8")
    doc, _ = import_local_document(
        conn, source_path=source, storage_dir=tmp_path / "docs", case_id=case["id"],
    )
    cfg = AppSettings(
        ai_provider="foundry", ai_enabled_globally=True,
        foundry_endpoint="https://example.invalid", ai_debug_log=debug_enabled,
    )
    valid = normalized_value == "2027-01-15"
    try:
        for _ in range(2):
            result = _extract_and_persist(
                conn, tmp_path / "docs", doc["id"], app_cfg=cfg, run_ai=True,
            )
            assert result["ai_status"] == "used"
            assert result["ai_dates_discarded"] == (0 if valid else 1)
        if not valid:
            assert conn.execute(
                "SELECT COUNT(*) FROM document_claims WHERE normalized_value = ?", (normalized_value,)
            ).fetchone()[0] == 0
        log_path = tmp_path / "ai_debug.log"
        if not debug_enabled:
            assert not log_path.exists()
            return
        log_text = log_path.read_text(encoding="utf-8")
        records = [json.loads(line) for line in log_text.splitlines()]
        assert [record["status"] for record in records] == [
            "received", "validation_passed",
        ] * 2
        assert records[0]["run_id"] == records[1]["run_id"]
        assert records[2]["run_id"] == records[3]["run_id"]
        assert records[0]["run_id"] != records[2]["run_id"]
        assert records[1]["document_id"] == doc["id"]
        assert records[1]["errors"] == []
        assert records[1]["claim_diagnostics"] == []
        if valid:
            assert records[1]["discarded_dates"] == []
        else:
            detail = records[1]["discarded_dates"][0]
            assert detail["claim_index"] == 0
            assert detail["reason"] == "date_mismatch"
            assert detail["source_date_count"] == 1
            assert detail["normalized_date_in_page"] is False
            assert detail["source_numeric_date_shapes"] == ["dd.dd.dddd"]
        for sensitive in (
            text, normalized_value, "15.01.2027", "SYNTHETIC-SENDER",
            "SYNTHETIC-PRIVATE-RATIONALE", "SYNTHETIC-PRIVATE-WARNING", "SYNTHETIC-API-KEY",
        ):
            assert sensitive not in log_text
    finally:
        conn.close()


def test_ai_debug_log_write_failure_is_reported(tmp_path: Path, caplog) -> None:
    from app.providers.foundry_provider import FoundryProvider

    provider = FoundryProvider(endpoint="https://example.invalid", debug_log_path=tmp_path)
    provider.log_validation_result(document_id="synthetic", errors=[], diagnostics=[])
    assert "Could not write AI debug log (IsADirectoryError)." in caplog.text


def test_failed_import_is_retried(tmp_path: Path) -> None:
    settings = Settings(tmp_path / "planner.db", tmp_path / "docs", "none", False, 1024 * 1024, "deu")
    server = create_server(host="127.0.0.1", port=0, settings=settings)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    payload = {"filename": "synthetic.unsupported", "content": "Synthetic document."}
    try:
        for _ in range(2):
            with pytest.raises(urllib.error.HTTPError) as error:
                _request(f"{base}/api/v1/imports/local", "POST", payload)
            assert error.value.code == 400
        conn = connect(settings.database_path)
        assert conn.execute("SELECT status FROM documents").fetchone()[0] == "failed"
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_failed_import_can_recover(tmp_path: Path, monkeypatch) -> None:
    import app.server as server_module

    original = server_module._extract_and_persist
    attempts = 0

    def fail_once(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("Synthetic extraction failure.")
        return original(*args, **kwargs)

    monkeypatch.setattr(server_module, "_extract_and_persist", fail_once)
    settings = Settings(tmp_path / "planner.db", tmp_path / "docs", "none", False, 1024 * 1024, "deu")
    server = create_server(host="127.0.0.1", port=0, settings=settings)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    payload = {"filename": "synthetic.txt", "content": "Frist: Bitte bis zum 15.01.2027 antworten."}
    try:
        with pytest.raises(urllib.error.HTTPError):
            _request(f"{base}/api/v1/imports/local", "POST", payload)
        status, body = _request(f"{base}/api/v1/imports/local", "POST", payload)
        assert status == 200
        assert json.loads(body)["extraction"]["claims_created"] == 1
        assert attempts == 2
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_ai_opt_in_rejects_string_boolean(tmp_path: Path) -> None:
    settings = Settings(tmp_path / "planner.db", tmp_path / "docs", "none", False, 1024 * 1024, "deu")
    server = create_server(host="127.0.0.1", port=0, settings=settings)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with pytest.raises(urllib.error.HTTPError) as error:
            _request(f"{base}/api/v1/cases", "POST", {"title": "Synthetic", "ai_processing_allowed": "false"})
        assert error.value.code == 400
        _, body = _request(f"{base}/api/v1/cases")
        assert json.loads(body)["items"] == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
