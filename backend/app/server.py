"""Self-contained HTTP server serving the /api/v1 REST API and static frontend.

Run with:
    cd backend && python3 -m app.server
"""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
import os
import re
import sqlite3
import sys
import tempfile
import uuid
from datetime import date, datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.config import Settings
from app.db.database import connect, init_db
from app.providers.base import PolicyBlockedError, ProviderError
from app.providers.foundry_provider import FoundryProvider
from app.services.action_plan import action_plan_title, is_covered_by_plan
from app.services.case_service import create_case, delete_claim, delete_document, delete_task, import_local_document
from app.services.contacts import FIELDS as CONTACT_FIELDS
from app.services.contacts import build_vcard, extract_contacts, insert_contact, save_new_contacts
from app.services.directory_watcher import DirectoryWatcherThread, scan_watch_directory
from app.services.extraction_service import (
    discard_unsupported_dates,
    downgrade_unverified_quotes,
    extract_deterministic_claims,
    is_form_hint,
    repair_page_numbers,
    suggest_due_date,
    validate_extraction_payload,
)
from app.services.ics_export import export_case_ics
from app.services.matching_service import detect_case_contradictions
from app.services.ocr_service import check_tesseract
from app.services.paperless_client import (
    PaperlessError,
    fetch_paperless_documents,
    fetch_paperless_metadata,
    fetch_paperless_pdf_bytes,
)
from app.services.secret_store import SecretStoreError, get_secret, has_secret, set_secret
from app.services.settings_service import (
    AppSettings,
    DEFAULT_PORT,
    asdict,
    load_settings,
    update_settings,
)
from app.services.task_service import add_dependency, create_task, update_task
from app.services.text_extraction import extract_pages_from_file


def _resolve_frontend_dir() -> Path:
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        return Path(bundle_dir) / "frontend"
    return Path(__file__).resolve().parents[2] / "frontend"


FRONTEND_DIR = _resolve_frontend_dir()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _settings_path(settings: Settings) -> Path:
    return settings.database_path.parent / "settings.json"


def _error_payload(code: str, message: str, details: dict[str, Any] | None = None) -> bytes:
    return json.dumps(
        {"error": {"code": code, "message": message, "details": details or {}}}
    ).encode("utf-8")


def _boolean_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    raise ValueError("Flag must be a boolean or 0/1.")


def _public_settings(app_cfg: AppSettings, data_dir: Path) -> dict[str, Any]:
    payload = asdict(app_cfg)
    errors = []
    for field, name, env_var in (
        ("has_paperless_token", "paperless_token", app_cfg.paperless_token_env),
        ("has_foundry_api_key", "foundry_api_key", app_cfg.foundry_api_key_env),
    ):
        try:
            payload[field] = has_secret(data_dir, name, env_var)
        except SecretStoreError as exc:
            payload[field] = False
            errors.append(str(exc))
    payload["secret_store_error"] = "; ".join(dict.fromkeys(errors))
    return payload


def _extract_and_persist(
    conn: sqlite3.Connection,
    storage_dir: Path,
    document_id: str,
    *,
    auto_create_tasks: bool = False,
    app_cfg: AppSettings | None = None,
    data_dir: Path | None = None,
    run_ai: bool = False,
) -> dict[str, Any]:
    doc = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    if doc is None:
        raise KeyError(f"Document not found: {document_id}")

    file_path = storage_dir / doc["storage_path"]
    cfg = app_cfg or AppSettings()
    pages = extract_pages_from_file(
        file_path, ocr_enabled=cfg.ocr_enabled,
        tesseract_path=cfg.tesseract_path, ocr_language=cfg.ocr_language,
    )

    next_ver = (
        conn.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM document_texts WHERE document_id = ?",
            (document_id,),
        ).fetchone()[0]
    )

    page_dicts: list[dict[str, Any]] = []
    any_review = False
    for page in pages:
        any_review = any_review or page.needs_review
        conn.execute(
            """
            INSERT INTO document_texts (id, document_id, version, page_number, method, quality_score, needs_review, text_content)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                document_id,
                next_ver,
                page.page_number,
                "paperless_ocr" if doc["source_type"] == "paperless" else page.method,
                page.quality_score,
                int(page.needs_review),
                page.text_content,
            ),
        )
        page_dicts.append(
            {
                "page_number": page.page_number,
                "text_content": page.text_content,
            }
        )

    claims = extract_deterministic_claims(page_dicts)
    for claim in claims:
        claim["source"] = "rules"
    plan_claims = [c for c in claims if c.get("line_hint") == "action_plan"]
    ai_status = "not_requested" if not run_ai else "skipped_disabled"
    ai_claims_created = 0
    ai_dates_discarded = 0
    ai_error: str | None = None

    if run_ai and app_cfg is not None and app_cfg.ai_enabled_globally and app_cfg.ai_provider == "local":
        raise ProviderError("Local AI provider is not implemented.")
    if run_ai and app_cfg is not None and app_cfg.ai_provider == "foundry" and app_cfg.ai_enabled_globally:
        case_allowed = False
        if doc["case_id"]:
            c_row = conn.execute("SELECT ai_processing_allowed FROM cases WHERE id = ?", (doc["case_id"],)).fetchone()
            case_allowed = bool(c_row and c_row["ai_processing_allowed"])
        if not case_allowed:
            raise PolicyBlockedError("AI processing is disabled for this case.")
        else:
            api_key = get_secret(data_dir or storage_dir.parent, "foundry_api_key", app_cfg.foundry_api_key_env)
            if not api_key or not app_cfg.foundry_endpoint:
                raise ProviderError("Foundry endpoint or API key is not configured.")
            else:
                debug_log = (data_dir or storage_dir.parent) / "ai_debug.log" if app_cfg.ai_debug_log else None
                provider = FoundryProvider(
                    endpoint=app_cfg.foundry_endpoint,
                    deployment=app_cfg.foundry_deployment,
                    api_key_env=app_cfg.foundry_api_key_env,
                    api_key=api_key,
                    ai_enabled_globally=True,
                    custom_instructions=app_cfg.foundry_custom_instructions,
                    debug_log_path=debug_log,
                )
                try:
                    ai_payload = provider.extract(
                        document_id=document_id,
                        pages=page_dicts,
                        prompt_version="extraction.v1",
                        ai_processing_allowed=True,
                    )
                    repair_page_numbers(ai_payload, page_dicts)
                    unverified = downgrade_unverified_quotes(ai_payload, page_dicts)
                    discarded_dates = discard_unsupported_dates(ai_payload, len(pages), page_dicts)
                    ai_dates_discarded = len(discarded_dates)
                    diagnostics: list[dict[str, Any]] = []
                    errors = validate_extraction_payload(
                        ai_payload, len(pages), page_dicts,
                        diagnostics=diagnostics if debug_log is not None else None,
                        unverified=unverified,
                    )
                    provider.log_validation_result(
                        document_id=document_id, errors=errors, diagnostics=diagnostics,
                        discarded_dates=discarded_dates, unverified_claims=unverified,
                    )
                    if errors:
                        raise ProviderError("Invalid AI extraction: " + "; ".join(errors))
                    for idx, ac in enumerate(ai_payload.get("claims", [])):
                        if is_covered_by_plan(ac, plan_claims):
                            continue
                        claims.append(
                            {
                                "claim_type": str(ac.get("claim_type", "fact")),
                                "origin_category": str(ac.get("origin_category", "ai_recommendation")),
                                "raw_text": str(ac.get("raw_text", "")),
                                "normalized_value": ac.get("normalized_value"),
                                "page_number": ac.get("page_number", 1),
                                "line_hint": "ai_unverified" if idx in unverified else "ai",
                                "confidence": ac.get("confidence", 0.6),
                                "source": "ai",
                            }
                        )
                        ai_claims_created += 1
                    ai_status = "used"
                except PolicyBlockedError:
                    raise
                except ProviderError as exc:
                    # Keep the rule-based claims; the failure is reported to the caller.
                    ai_status = "failed"
                    ai_error = str(exc)

    created_claims: list[dict[str, Any]] = []
    auto_tasks_created = 0
    for claim in claims:
        if doc["source_type"] == "paperless":
            claim["page_number"] = None
        existing = conn.execute(
            """SELECT id FROM document_claims
               WHERE document_id = ? AND claim_type = ? AND origin_category = ?
                 AND raw_text = ? AND normalized_value IS ? AND page_number IS ?
               LIMIT 1""",
            (
                document_id, claim["claim_type"], claim["origin_category"],
                claim["raw_text"], claim.get("normalized_value"), claim.get("page_number"),
            ),
        ).fetchone()
        if existing:
            continue
        cid = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO document_claims (
                id, case_id, document_id, claim_type, raw_text, normalized_value,
                page_number, line_hint, confidence, origin_category, review_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                cid,
                doc["case_id"],
                document_id,
                claim["claim_type"],
                claim["raw_text"],
                claim.get("normalized_value"),
                claim.get("page_number"),
                claim.get("line_hint"),
                claim.get("confidence"),
                claim["origin_category"],
            ),
        )
        created_claims.append({**claim, "id": cid, "review_status": "pending"})

        if (
            auto_create_tasks
            and claim["claim_type"] == "deadline"
            and claim["origin_category"] == "direct"
            and claim.get("normalized_value")
            and claim["source"] == "rules"
            and doc["source_type"] != "paperless"
            and not any_review
        ):
            create_task(
                conn,
                case_id=doc["case_id"],
                title=action_plan_title(claim["raw_text"]) or claim["raw_text"][:160],
                origin_category="direct",
                priority="high",
                due_date=claim["normalized_value"],
                source_claim_id=cid,
                rationale="Automatisch aus direkter Fristangabe erzeugt (Prüfung empfohlen).",
                confirmed_by_user=False,
                commit=False,
            )
            auto_tasks_created += 1

    contacts_created = save_new_contacts(
        conn, case_id=doc["case_id"], document_id=document_id, contacts=extract_contacts(page_dicts),
    )

    pending = conn.execute(
        "SELECT 1 FROM document_claims WHERE document_id = ? AND review_status = 'pending' LIMIT 1",
        (document_id,),
    ).fetchone()
    new_status = "needs_review" if (any_review or pending or ai_error) else "extracted"
    reported_page_count = 0 if doc["source_type"] == "paperless" else len(pages)
    conn.execute(
        "UPDATE documents SET page_count = ?, status = ? WHERE id = ?",
        (reported_page_count, new_status, document_id),
    )
    conn.commit()

    contradictions: list[dict[str, Any]] = []
    if doc["case_id"]:
        contradictions = detect_case_contradictions(conn, doc["case_id"])

    return {
        "document_id": document_id,
        "status": new_status,
        "page_count": reported_page_count,
        "claims_created": len(created_claims),
        "contacts_created": contacts_created,
        "ai_status": ai_status,
        "ai_error": ai_error,
        "ai_claims_created": ai_claims_created,
        "ai_dates_discarded": ai_dates_discarded,
        "auto_tasks_created": auto_tasks_created,
        "contradictions_created": len(contradictions),
    }


def bind_server_with_fallback(
    host: str,
    preferred_port: int,
    handler_cls: Any,
    max_attempts: int = 20,
) -> ThreadingHTTPServer:
    """Try preferred_port, then +1 up to max_attempts if the port is already in use."""
    last_error: OSError | None = None
    for offset in range(max_attempts):
        candidate = preferred_port + offset
        try:
            return ThreadingHTTPServer((host, candidate), handler_cls)
        except OSError as exc:
            last_error = exc
    raise last_error or OSError(f"No free port found starting at {preferred_port}.")


def build_handler(settings: Settings):
    cfg_file = _settings_path(settings)

    class RequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _db(self) -> sqlite3.Connection:
            conn = connect(settings.database_path)
            init_db(conn)
            return conn

        def _send_json(self, status: int, data: Any) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_error(self, status: int, code: str, message: str) -> None:
            body = _error_payload(code, message)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            if length > settings.max_upload_bytes:
                raise ValueError("Payload exceeds configured max_upload_bytes.")
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def _serve_static(self, rel_path: str) -> None:
            target = (FRONTEND_DIR / (rel_path.lstrip("/") or "index.html")).resolve()
            if FRONTEND_DIR.resolve() not in target.parents and target != FRONTEND_DIR.resolve():
                self._send_error(HTTPStatus.FORBIDDEN, "FORBIDDEN", "Invalid path.")
                return
            if not target.is_file():
                target = FRONTEND_DIR / "index.html"
            if not target.is_file():
                self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Frontend assets not found.")
                return
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            if not path.startswith("/api/v1"):
                self._serve_static(path)
                return

            conn = self._db()
            try:
                app_cfg = load_settings(cfg_file)
                if path == "/api/v1/health":
                    _, active_port = self.server.server_address
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "status": "ok",
                            "port": active_port,
                            "preferred_port": app_cfg.port,
                            "ai_provider": app_cfg.ai_provider,
                            "ai_enabled_globally": app_cfg.ai_enabled_globally,
                            "paperless_enabled": app_cfg.paperless_enabled,
                            "watch_dir": app_cfg.watch_dir,
                            "watch_interval_seconds": app_cfg.watch_interval_seconds,
                            "ocr": check_tesseract(app_cfg.tesseract_path),
                        },
                    )
                    return

                if path == "/api/v1/ai/debug-log":
                    log_path = settings.database_path.parent / "ai_debug.log"
                    if not log_path.is_file():
                        self._send_json(HTTPStatus.OK, {"lines": []})
                        return
                    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-100:]
                    self._send_json(HTTPStatus.OK, {"lines": lines})
                    return

                if path == "/api/v1/settings":
                    data_dir = settings.database_path.parent
                    self._send_json(HTTPStatus.OK, _public_settings(app_cfg, data_dir))
                    return

                if path == "/api/v1/imports/paperless/metadata":
                    data_dir = settings.database_path.parent
                    token = get_secret(data_dir, "paperless_token", app_cfg.paperless_token_env)
                    meta = fetch_paperless_metadata(base_url=app_cfg.paperless_url, token=token)
                    self._send_json(HTTPStatus.OK, meta)
                    return

                if path == "/api/v1/imports/paperless/preview":
                    data_dir = settings.database_path.parent
                    token = get_secret(data_dir, "paperless_token", app_cfg.paperless_token_env)
                    search_q = query.get("query", [""])[0]
                    tag_ids = query.get("tag_ids", [app_cfg.paperless_tag_ids])[0]
                    path_ids = query.get("storage_path_ids", [app_cfg.paperless_storage_path_ids])[0]
                    items = fetch_paperless_documents(
                        base_url=app_cfg.paperless_url,
                        token=token,
                        query=search_q,
                        tag_ids=tag_ids,
                        storage_path_ids=path_ids,
                        limit=50,
                    )
                    existing_ids = {
                        r["external_id"]
                        for r in conn.execute("SELECT external_id FROM documents WHERE source_type = 'paperless' AND external_id IS NOT NULL").fetchall()
                    }
                    preview = [
                        {
                            "external_id": it["external_id"],
                            "title": it["title"],
                            "filename": it["filename"],
                            "document_date": it["document_date"],
                            "already_imported": it["external_id"] in existing_ids,
                        }
                        for it in items
                    ]
                    self._send_json(HTTPStatus.OK, {"items": preview})
                    return

                if path == "/api/v1/cases":
                    rows = conn.execute("SELECT * FROM cases ORDER BY updated_at DESC").fetchall()
                    self._send_json(HTTPStatus.OK, {"items": [dict(r) for r in rows]})
                    return

                m = re.fullmatch(r"/api/v1/cases/([^/]+)", path)
                if m:
                    case_id = m.group(1)
                    row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
                    if row is None:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Case not found.")
                        return
                    counts = {
                        "documents": conn.execute("SELECT COUNT(*) FROM documents WHERE case_id = ?", (case_id,)).fetchone()[0],
                        "open_tasks": conn.execute("SELECT COUNT(*) FROM tasks WHERE case_id = ? AND status NOT IN ('done','cancelled')", (case_id,)).fetchone()[0],
                        "pending_claims": conn.execute("SELECT COUNT(*) FROM document_claims WHERE case_id = ? AND review_status = 'pending'", (case_id,)).fetchone()[0],
                        "open_contradictions": conn.execute("SELECT COUNT(*) FROM contradictions WHERE case_id = ? AND status = 'open'", (case_id,)).fetchone()[0],
                    }
                    self._send_json(HTTPStatus.OK, {**dict(row), "counts": counts})
                    return

                m = re.fullmatch(r"/api/v1/cases/([^/]+)/export\.ics", path)
                if m:
                    case_id = m.group(1)
                    ics = export_case_ics(conn, case_id).encode("utf-8")
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/calendar; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="case-{case_id}.ics"')
                    self.send_header("Content-Length", str(len(ics)))
                    self.end_headers()
                    self.wfile.write(ics)
                    return

                m = re.fullmatch(r"/api/v1/cases/([^/]+)/timeline", path)
                if m:
                    case_id = m.group(1)
                    docs = [dict(r) for r in conn.execute("SELECT id, filename, imported_at AS timestamp, status FROM documents WHERE case_id = ?", (case_id,)).fetchall()]
                    tasks = [dict(r) for r in conn.execute("SELECT id, title, due_date, updated_at AS timestamp, status, origin_category FROM tasks WHERE case_id = ?", (case_id,)).fetchall()]
                    items = [{"kind": "document", **d} for d in docs] + [{"kind": "task", **t} for t in tasks]
                    items.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
                    self._send_json(HTTPStatus.OK, {"items": items})
                    return

                if path == "/api/v1/documents":
                    case_id = query.get("case_id", [None])[0]
                    if case_id:
                        rows = conn.execute("SELECT * FROM documents WHERE case_id = ? ORDER BY imported_at DESC", (case_id,)).fetchall()
                    else:
                        rows = conn.execute("SELECT * FROM documents ORDER BY imported_at DESC").fetchall()
                    self._send_json(HTTPStatus.OK, {"items": [dict(r) for r in rows]})
                    return

                m = re.fullmatch(r"/api/v1/documents/([^/]+)/paperless-pdf", path)
                if m:
                    doc_id = m.group(1)
                    doc = conn.execute(
                        "SELECT external_id, source_type, filename FROM documents WHERE id = ?",
                        (doc_id,),
                    ).fetchone()
                    if doc is None or doc["source_type"] != "paperless" or not doc["external_id"]:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Kein verknüpftes Paperless-PDF vorhanden.")
                        return
                    token = get_secret(settings.database_path.parent, "paperless_token", app_cfg.paperless_token_env)
                    pdf_bytes = fetch_paperless_pdf_bytes(
                        base_url=app_cfg.paperless_url,
                        token=token,
                        external_id=str(doc["external_id"]),
                    )
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/pdf")
                    self.send_header("Content-Disposition", f'inline; filename="{Path(doc["filename"]).stem}.pdf"')
                    self.send_header("Content-Length", str(len(pdf_bytes)))
                    self.end_headers()
                    self.wfile.write(pdf_bytes)
                    return

                m = re.fullmatch(r"/api/v1/documents/([^/]+)/text", path)
                if m:
                    doc_id = m.group(1)
                    rows = conn.execute(
                        """
                        SELECT page_number, method, quality_score, needs_review, text_content
                        FROM document_texts
                        WHERE document_id = ? AND version = (
                            SELECT MAX(version) FROM document_texts WHERE document_id = ?
                        )
                        ORDER BY page_number ASC
                        """,
                        (doc_id, doc_id),
                    ).fetchall()
                    self._send_json(HTTPStatus.OK, {"document_id": doc_id, "pages": [dict(r) for r in rows]})
                    return

                if path == "/api/v1/review/queue":
                    rows = conn.execute(
                        """
                        SELECT c.*, d.filename, d.source_type
                        FROM document_claims c
                        JOIN documents d ON d.id = c.document_id
                        WHERE c.review_status = 'pending'
                        ORDER BY c.confidence ASC, c.page_number ASC
                        """
                    ).fetchall()
                    items = [dict(r) for r in rows]
                    for item in items:
                        item["suggested_title"] = action_plan_title(item["raw_text"])
                        item["is_form_hint"] = item["claim_type"] == "requirement" and is_form_hint(item["raw_text"])
                        item["suggested_date"] = (
                            suggest_due_date(item["raw_text"], date.today())
                            if item["claim_type"] in {"deadline", "appointment"} and not item["normalized_value"]
                            else None
                        )
                    self._send_json(HTTPStatus.OK, {"items": items})
                    return

                m = re.fullmatch(r"/api/v1/tasks/([^/]+)/attachments", path)
                if m:
                    task_id = m.group(1)
                    rows = conn.execute(
                        "SELECT id, task_id, filename, created_at FROM task_attachments WHERE task_id = ? ORDER BY created_at DESC",
                        (task_id,),
                    ).fetchall()
                    self._send_json(HTTPStatus.OK, {"items": [dict(r) for r in rows]})
                    return

                m = re.fullmatch(r"/api/v1/attachments/([^/]+)", path)
                if m:
                    att = conn.execute("SELECT filename, storage_path FROM task_attachments WHERE id = ?", (m.group(1),)).fetchone()
                    if att is None:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Attachment not found.")
                        return
                    att_path = settings.storage_dir / "attachments" / att["storage_path"]
                    if not att_path.is_file():
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Attachment file missing.")
                        return
                    data = att_path.read_bytes()
                    mime, _ = mimetypes.guess_type(att["filename"])
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", mime or "application/octet-stream")
                    self.send_header("Content-Disposition", f'inline; filename="{Path(att["filename"]).name}"')
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

                if path == "/api/v1/tasks":
                    case_id = query.get("case_id", [None])[0]
                    if case_id:
                        rows = conn.execute("SELECT * FROM tasks WHERE case_id = ? ORDER BY COALESCE(due_date, '9999-12-31') ASC", (case_id,)).fetchall()
                    else:
                        rows = conn.execute("SELECT * FROM tasks ORDER BY COALESCE(due_date, '9999-12-31') ASC").fetchall()
                    self._send_json(HTTPStatus.OK, {"items": [dict(r) for r in rows]})
                    return

                if path == "/api/v1/contacts":
                    rows = conn.execute(
                        "SELECT * FROM contacts ORDER BY lower(COALESCE(NULLIF(organization, ''), name))"
                    ).fetchall()
                    self._send_json(HTTPStatus.OK, {"items": [dict(r) for r in rows]})
                    return

                m = re.fullmatch(r"/api/v1/contacts/([^/]+)/export\.vcf", path)
                if m:
                    row = conn.execute("SELECT * FROM contacts WHERE id = ?", (m.group(1),)).fetchone()
                    if row is None:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Contact not found.")
                        return
                    data = build_vcard(dict(row)).encode("utf-8")
                    label = re.sub(r"[^A-Za-z0-9]+", "_", row["name"] or row["organization"] or "").strip("_")
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/vcard; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="{label or "kontakt"}.vcf"')
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

                if path == "/api/v1/contradictions":
                    rows = conn.execute("SELECT * FROM contradictions ORDER BY status ASC").fetchall()
                    self._send_json(HTTPStatus.OK, {"items": [dict(r) for r in rows]})
                    return

                self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Endpoint not found.")
            except PaperlessError as exc:
                self._send_error(HTTPStatus.BAD_GATEWAY, "PAPERLESS_ERROR", str(exc))
            except SecretStoreError as exc:
                self._send_error(HTTPStatus.SERVICE_UNAVAILABLE, "SECRET_STORE_ERROR", str(exc))
            except ValueError as exc:
                self._send_error(HTTPStatus.BAD_REQUEST, "BAD_REQUEST", str(exc))
            finally:
                conn.close()

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            conn = self._db()
            try:
                app_cfg = load_settings(cfg_file)
                body = self._read_json()

                if path == "/api/v1/cases":
                    title = str(body.get("title", "")).strip()
                    if not title:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "title is required.")
                        return
                    case = create_case(
                        conn,
                        title=title,
                        category=str(body.get("category", "other")),
                        ai_processing_allowed=_boolean_flag(body.get("ai_processing_allowed", False)),
                    )
                    self._send_json(HTTPStatus.CREATED, case)
                    return

                if path == "/api/v1/contacts":
                    contact_id = insert_contact(
                        conn, case_id=body.get("case_id") or None, document_id=None, values=body,
                    )
                    conn.commit()
                    self._send_json(HTTPStatus.CREATED, {"id": contact_id})
                    return

                if path == "/api/v1/imports/local":
                    filename = str(body.get("filename", "document.txt")).strip() or "document.txt"
                    case_id = body.get("case_id") or None
                    content_b64 = body.get("content_base64")
                    content_text = body.get("content")
                    if not content_b64 and not content_text:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "content or content_base64 is required.")
                        return
                    with tempfile.TemporaryDirectory() as tmp:
                        src = Path(tmp) / Path(filename).name
                        if content_b64:
                            src.write_bytes(base64.b64decode(content_b64))
                        else:
                            src.write_text(str(content_text), encoding="utf-8")
                        doc, created = import_local_document(
                            conn,
                            source_path=src,
                            storage_dir=settings.storage_dir,
                            case_id=case_id,
                            source_type="local_file",
                        )
                    extraction = None
                    if app_cfg.auto_extract and (created or doc["status"] == "failed"):
                        try:
                            extraction = _extract_and_persist(
                                conn, settings.storage_dir, doc["id"],
                                auto_create_tasks=app_cfg.auto_create_direct_deadline_tasks,
                                app_cfg=app_cfg,
                            )
                        except (RuntimeError, ValueError, OSError):
                            conn.rollback()
                            conn.execute("UPDATE documents SET status = 'failed' WHERE id = ?", (doc["id"],))
                            conn.commit()
                            raise
                    self._send_json(
                        HTTPStatus.CREATED if created else HTTPStatus.OK,
                        {"document": doc, "created": created, "extraction": extraction},
                    )
                    return

                if path == "/api/v1/imports/directory":
                    target_dir = str(body.get("directory") or app_cfg.watch_dir).strip()
                    if not target_dir:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "No watch directory configured.")
                        return
                    result = scan_watch_directory(
                        conn,
                        watch_dir=Path(target_dir),
                        storage_dir=settings.storage_dir,
                        extract_fn=lambda c, s, did: _extract_and_persist(
                            c, s, did, auto_create_tasks=app_cfg.auto_create_direct_deadline_tasks,
                            app_cfg=app_cfg,
                        ),
                        case_id=body.get("case_id") or None,
                    )
                    self._send_json(HTTPStatus.OK, result)
                    return

                if path == "/api/v1/shutdown":
                    import threading

                    self._send_json(HTTPStatus.OK, {"shutting_down": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return

                if path == "/api/v1/ai/test":
                    data_dir = settings.database_path.parent
                    if app_cfg.ai_provider == "none":
                        self._send_json(HTTPStatus.OK, {"ok": True, "provider": "none", "message": "Kein externer KI-Provider aktiv (deterministischer Modus)."})
                        return
                    if app_cfg.ai_provider == "local":
                        self._send_json(HTTPStatus.OK, {"ok": False, "provider": "local", "message": "Lokales Modell ist im MVP noch nicht angebunden."})
                        return
                    api_key = get_secret(data_dir, "foundry_api_key", app_cfg.foundry_api_key_env)
                    if not app_cfg.foundry_endpoint:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "Foundry Endpoint ist nicht eingetragen.")
                        return
                    if not api_key:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "Foundry API-Key ist nicht hinterlegt.")
                        return
                    import urllib.error
                    import urllib.request

                    endpoint = app_cfg.foundry_endpoint.rstrip("/")
                    url = f"{endpoint}/openai/deployments/{app_cfg.foundry_deployment}/chat/completions?api-version=2024-08-01-preview"
                    req = urllib.request.Request(
                        url,
                        data=json.dumps({"messages": [{"role": "user", "content": "ping"}], "max_tokens": 5}).encode("utf-8"),
                        method="POST",
                        headers={"Content-Type": "application/json", "api-key": api_key},
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=15) as resp:
                            self._send_json(HTTPStatus.OK, {"ok": True, "provider": "foundry", "status": resp.status, "message": "KI-API erreichbar und authentifiziert."})
                    except urllib.error.HTTPError as exc:
                        self._send_error(HTTPStatus.BAD_GATEWAY, "AI_ERROR", f"KI-API HTTP-Fehler {exc.code}.")
                    except urllib.error.URLError:
                        self._send_error(HTTPStatus.BAD_GATEWAY, "AI_ERROR", "Verbindung zur KI-API fehlgeschlagen.")
                    return

                if path == "/api/v1/imports/paperless":
                    if not app_cfg.paperless_url:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "Paperless-ngx URL ist nicht konfiguriert.")
                        return
                    data_dir = settings.database_path.parent
                    token = get_secret(data_dir, "paperless_token", app_cfg.paperless_token_env)
                    selected_ids = body.get("document_ids") or []
                    if selected_ids:
                        items = fetch_paperless_documents(
                            base_url=app_cfg.paperless_url,
                            token=token,
                            document_ids=[str(i) for i in selected_ids],
                        )
                    else:
                        items = fetch_paperless_documents(
                            base_url=app_cfg.paperless_url,
                            token=token,
                            tag_ids=app_cfg.paperless_tag_ids,
                            storage_path_ids=app_cfg.paperless_storage_path_ids,
                            limit=50,
                        )
                    imported = 0
                    duplicates = 0
                    for item in items:
                        existing = conn.execute(
                            "SELECT * FROM documents WHERE source_type = 'paperless' AND external_id = ?",
                            (item["external_id"],),
                        ).fetchone()
                        if existing:
                            if existing["status"] == "failed":
                                _extract_and_persist(
                                    conn, settings.storage_dir, existing["id"],
                                    auto_create_tasks=app_cfg.auto_create_direct_deadline_tasks,
                                    app_cfg=app_cfg,
                                )
                                imported += 1
                            else:
                                duplicates += 1
                            continue
                        if not item["content"].strip():
                            raise PaperlessError("Paperless-Dokument enthält keinen OCR-Text; Import abgebrochen.")
                        with tempfile.TemporaryDirectory() as tmp:
                            src = Path(tmp) / f"{Path(item['filename']).stem}.txt"
                            src.write_text(item["content"], encoding="utf-8")
                            doc, created = import_local_document(
                                conn,
                                source_path=src,
                                storage_dir=settings.storage_dir,
                                case_id=body.get("case_id") or None,
                                source_type="paperless",
                            )
                            if created:
                                imported += 1
                                conn.execute(
                                    "UPDATE documents SET external_id = ?, filename = ?, document_date = ? WHERE id = ?",
                                    (item["external_id"], item["filename"], item["document_date"], doc["id"]),
                                )
                                conn.commit()
                                try:
                                    _extract_and_persist(
                                        conn,
                                        settings.storage_dir,
                                        doc["id"],
                                        auto_create_tasks=app_cfg.auto_create_direct_deadline_tasks,
                                        app_cfg=app_cfg,
                                    )
                                except (RuntimeError, ValueError, OSError):
                                    conn.rollback()
                                    conn.execute("UPDATE documents SET status = 'failed' WHERE id = ?", (doc["id"],))
                                    conn.commit()
                                    raise
                            else:
                                raise PaperlessError(
                                    "Ein anderes Dokument besitzt denselben Text; automatische Zuordnung abgebrochen."
                                )
                    self._send_json(HTTPStatus.OK, {"fetched": len(items), "imported": imported, "duplicates": duplicates})
                    return

                m = re.fullmatch(r"/api/v1/cases/([^/]+)/index", path)
                if m:
                    case_id = m.group(1)
                    docs = conn.execute("SELECT id FROM documents WHERE case_id = ?", (case_id,)).fetchall()
                    totals = {
                        "case_id": case_id,
                        "documents_indexed": 0,
                        "claims_created": 0,
                        "ai_claims_created": 0,
                        "ai_dates_discarded": 0,
                        "auto_tasks_created": 0,
                        "contradictions_created": 0,
                        "ai_statuses": [],
                        "ai_errors": [],
                        "contacts_created": 0,
                    }
                    for d in docs:
                        res = _extract_and_persist(
                            conn,
                            settings.storage_dir,
                            d["id"],
                            auto_create_tasks=app_cfg.auto_create_direct_deadline_tasks,
                            app_cfg=app_cfg,
                            data_dir=settings.database_path.parent,
                            run_ai=True,
                        )
                        totals["documents_indexed"] += 1
                        totals["claims_created"] += res["claims_created"]
                        totals["ai_claims_created"] += res["ai_claims_created"]
                        totals["ai_dates_discarded"] += res["ai_dates_discarded"]
                        totals["auto_tasks_created"] += res["auto_tasks_created"]
                        totals["contradictions_created"] += res["contradictions_created"]
                        totals["contacts_created"] += res["contacts_created"]
                        totals["ai_statuses"].append(res["ai_status"])
                        if res["ai_error"]:
                            totals["ai_errors"].append(res["ai_error"])
                    self._send_json(HTTPStatus.OK, totals)
                    return

                m = re.fullmatch(r"/api/v1/documents/([^/]+)/assign", path)
                if m:
                    doc_id = m.group(1)
                    new_case_id = body.get("case_id") or None
                    conn.execute("UPDATE documents SET case_id = ? WHERE id = ?", (new_case_id, doc_id))
                    conn.execute("UPDATE document_claims SET case_id = ? WHERE document_id = ?", (new_case_id, doc_id))
                    conn.execute("UPDATE contacts SET case_id = ? WHERE document_id = ?", (new_case_id, doc_id))
                    conn.execute(
                        """
                        UPDATE tasks SET case_id = ?
                        WHERE source_claim_id IN (SELECT id FROM document_claims WHERE document_id = ?)
                        """,
                        (new_case_id, doc_id),
                    )
                    conn.commit()
                    self._send_json(HTTPStatus.OK, {"document_id": doc_id, "case_id": new_case_id})
                    return

                m = re.fullmatch(r"/api/v1/documents/([^/]+)/extract", path)
                if m:
                    result = _extract_and_persist(
                        conn,
                        settings.storage_dir,
                        m.group(1),
                        auto_create_tasks=app_cfg.auto_create_direct_deadline_tasks,
                        app_cfg=app_cfg,
                        data_dir=settings.database_path.parent,
                        run_ai=True,
                    )
                    self._send_json(HTTPStatus.OK, result)
                    return

                if path == "/api/v1/claims/bulk-delete":
                    claim_ids = [str(cid) for cid in (body.get("claim_ids") or []) if cid]
                    deleted = 0
                    for cid in claim_ids:
                        deleted += int(delete_claim(conn, claim_id=cid, storage_dir=settings.storage_dir, commit=False))
                    conn.commit()
                    self._send_json(HTTPStatus.OK, {"deleted": deleted})
                    return

                m = re.fullmatch(r"/api/v1/claims/([^/]+)/review", path)
                if m:
                    claim_id = m.group(1)
                    decision = str(body.get("decision", "")).strip()
                    if decision not in {"confirmed", "rejected"}:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "decision must be 'confirmed' or 'rejected'.")
                        return
                    row = conn.execute("SELECT * FROM document_claims WHERE id = ?", (claim_id,)).fetchone()
                    if row is None:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Claim not found.")
                        return
                    conn.execute("UPDATE document_claims SET review_status = ? WHERE id = ?", (decision, claim_id))
                    created_task = None
                    if decision == "rejected":
                        automatic_tasks = conn.execute(
                            """SELECT id FROM tasks WHERE source_claim_id = ?
                               AND confirmed_by_user = 0 AND status NOT IN ('done', 'cancelled')""",
                            (claim_id,),
                        ).fetchall()
                        for task in automatic_tasks:
                            delete_task(conn, task_id=task["id"], storage_dir=settings.storage_dir, commit=False)
                    if decision == "confirmed" and body.get("create_task"):
                        custom_due = body.get("due_date")
                        resolved_due = (
                            (str(custom_due).strip() or None) if custom_due is not None else None
                        ) if "due_date" in body else (
                            row["normalized_value"] if row["claim_type"] == "deadline" else None
                        )
                        existing_task = conn.execute(
                            "SELECT id FROM tasks WHERE source_claim_id = ? LIMIT 1", (claim_id,)
                        ).fetchone()
                        if existing_task:
                            created_task = update_task(
                                conn, task_id=existing_task["id"],
                                title=str(body.get("task_title") or row["raw_text"])[:160],
                                due_date=resolved_due, confirmed_by_user=True,
                                reason="Confirmed from review queue.",
                            )
                        else:
                            created_task = create_task(
                                conn,
                                case_id=row["case_id"],
                                title=str(body.get("task_title") or row["raw_text"])[:160],
                                origin_category=row["origin_category"],
                                due_date=resolved_due,
                                source_claim_id=claim_id,
                                rationale="Confirmed from review queue.",
                                confirmed_by_user=True,
                            )
                    conn.commit()
                    self._send_json(HTTPStatus.OK, {"claim_id": claim_id, "review_status": decision, "task": created_task})
                    return

                if path == "/api/v1/tasks":
                    title = str(body.get("title", "")).strip()
                    if not title:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "title is required.")
                        return
                    task = create_task(
                        conn,
                        case_id=body.get("case_id") or None,
                        title=title,
                        description=body.get("description"),
                        origin_category=str(body.get("origin_category", "direct")),
                        priority=str(body.get("priority", "medium")),
                        due_date=body.get("due_date") or None,
                        rationale=body.get("rationale"),
                    )
                    self._send_json(HTTPStatus.CREATED, task)
                    return

                m = re.fullmatch(r"/api/v1/tasks/([^/]+)/attachments", path)
                if m:
                    task_id = m.group(1)
                    if conn.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone() is None:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Task not found.")
                        return
                    filename = Path(str(body.get("filename", "attachment.bin"))).name
                    b64 = body.get("content_base64") or ""
                    if not b64:
                        self._send_error(HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", "content_base64 is required.")
                        return
                    att_id = str(uuid.uuid4())
                    att_dir = settings.storage_dir / "attachments"
                    att_dir.mkdir(parents=True, exist_ok=True)
                    stored_name = f"{att_id}_{filename}"
                    (att_dir / stored_name).write_bytes(base64.b64decode(b64))
                    conn.execute(
                        "INSERT INTO task_attachments (id, task_id, filename, storage_path, created_at) VALUES (?, ?, ?, ?, ?)",
                        (att_id, task_id, filename, stored_name, _utc_now()),
                    )
                    conn.commit()
                    self._send_json(HTTPStatus.CREATED, {"id": att_id, "task_id": task_id, "filename": filename})
                    return

                m = re.fullmatch(r"/api/v1/tasks/([^/]+)/dependencies", path)
                if m:
                    res = add_dependency(
                        conn,
                        predecessor_task_id=str(body["predecessor_task_id"]),
                        successor_task_id=m.group(1),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return

                self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Endpoint not found.")
            except PolicyBlockedError as exc:
                self._send_error(HTTPStatus.FORBIDDEN, "POLICY_BLOCKED", str(exc))
            except ProviderError as exc:
                self._send_error(HTTPStatus.BAD_GATEWAY, "AI_ERROR", str(exc))
            except PaperlessError as exc:
                self._send_error(HTTPStatus.BAD_GATEWAY, "PAPERLESS_ERROR", str(exc))
            except SecretStoreError as exc:
                self._send_error(HTTPStatus.SERVICE_UNAVAILABLE, "SECRET_STORE_ERROR", str(exc))
            except KeyError as exc:
                self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", str(exc))
            except OSError:
                conn.rollback()
                self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "STORAGE_ERROR", "Storage operation failed.")
            except (ValueError, json.JSONDecodeError, RuntimeError) as exc:
                self._send_error(HTTPStatus.BAD_REQUEST, "BAD_REQUEST", str(exc))
            finally:
                conn.close()

        def do_PATCH(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            conn = self._db()
            try:
                body = self._read_json()

                if path == "/api/v1/ai/debug-log":
                    log_path = settings.database_path.parent / "ai_debug.log"
                    if not log_path.is_file():
                        self._send_json(HTTPStatus.OK, {"lines": []})
                        return
                    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-100:]
                    self._send_json(HTTPStatus.OK, {"lines": lines})
                    return

                if path == "/api/v1/settings":
                    data_dir = settings.database_path.parent
                    if "paperless_token" in body and str(body["paperless_token"]).strip():
                        set_secret(data_dir, "paperless_token", str(body["paperless_token"]))
                    if "foundry_api_key" in body and str(body["foundry_api_key"]).strip():
                        set_secret(data_dir, "foundry_api_key", str(body["foundry_api_key"]))
                    updated_cfg = update_settings(cfg_file, body)
                    self._send_json(HTTPStatus.OK, _public_settings(updated_cfg, data_dir))
                    return

                m = re.fullmatch(r"/api/v1/contacts/([^/]+)", path)
                if m:
                    updates = {f: str(body[f] or "").strip() for f in CONTACT_FIELDS if f in body}
                    if updates:
                        cursor = conn.execute(
                            f"UPDATE contacts SET {', '.join(f'{f} = ?' for f in updates)} WHERE id = ?",
                            (*updates.values(), m.group(1)),
                        )
                        if not cursor.rowcount:
                            self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Contact not found.")
                            return
                        conn.commit()
                    self._send_json(HTTPStatus.OK, {"id": m.group(1)})
                    return

                m = re.fullmatch(r"/api/v1/cases/([^/]+)", path)
                if m:
                    case_id = m.group(1)
                    row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
                    if row is None:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Case not found.")
                        return
                    conn.execute(
                        """
                        UPDATE cases
                        SET title = ?, status = ?, ai_processing_allowed = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            str(body.get("title", row["title"])),
                            str(body.get("status", row["status"])),
                            int(_boolean_flag(body.get("ai_processing_allowed", row["ai_processing_allowed"]))),
                            _utc_now(),
                            case_id,
                        ),
                    )
                    conn.commit()
                    updated = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
                    self._send_json(HTTPStatus.OK, dict(updated))
                    return

                if path == "/api/v1/review/queue":
                    claims = conn.execute("SELECT id FROM document_claims WHERE review_status = 'pending'").fetchall()
                    for claim in claims:
                        delete_claim(conn, claim_id=claim["id"], storage_dir=settings.storage_dir, commit=False)
                    conn.commit()
                    self._send_json(HTTPStatus.OK, {"deleted": len(claims)})
                    return

                m = re.fullmatch(r"/api/v1/tasks/([^/]+)", path)
                if m:
                    updated = update_task(
                        conn,
                        task_id=m.group(1),
                        status=body.get("status"),
                        title=body.get("title"),
                        description=body.get("description"),
                        priority=body.get("priority"),
                        **({"due_date": body["due_date"]} if "due_date" in body else {}),
                        confirmed_by_user=body.get("confirmed_by_user"),
                        reason=body.get("reason"),
                    )
                    self._send_json(HTTPStatus.OK, updated)
                    return

                self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Endpoint not found.")
            except KeyError as exc:
                self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", str(exc))
            except SecretStoreError as exc:
                self._send_error(HTTPStatus.SERVICE_UNAVAILABLE, "SECRET_STORE_ERROR", str(exc))
            except OSError:
                conn.rollback()
                self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "STORAGE_ERROR", "Storage operation failed.")
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_error(HTTPStatus.BAD_REQUEST, "BAD_REQUEST", str(exc))
            finally:
                conn.close()

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            conn = self._db()
            try:
                if path == "/api/v1/review/queue":
                    claims = conn.execute("SELECT id FROM document_claims WHERE review_status = 'pending'").fetchall()
                    for claim in claims:
                        delete_claim(conn, claim_id=claim["id"], storage_dir=settings.storage_dir, commit=False)
                    conn.commit()
                    self._send_json(HTTPStatus.OK, {"deleted": len(claims)})
                    return

                m = re.fullmatch(r"/api/v1/tasks/([^/]+)", path)
                if m:
                    task_id = m.group(1)
                    if not delete_task(conn, task_id=task_id, storage_dir=settings.storage_dir):
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Task not found.")
                        return
                    self._send_json(HTTPStatus.OK, {"deleted": True, "task_id": task_id})
                    return

                m = re.fullmatch(r"/api/v1/contacts/([^/]+)", path)
                if m:
                    cursor = conn.execute("DELETE FROM contacts WHERE id = ?", (m.group(1),))
                    if not cursor.rowcount:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Contact not found.")
                        return
                    conn.commit()
                    self._send_json(HTTPStatus.OK, {"deleted": True, "contact_id": m.group(1)})
                    return

                m = re.fullmatch(r"/api/v1/claims/([^/]+)", path)
                if m:
                    claim_id = m.group(1)
                    if not delete_claim(conn, claim_id=claim_id, storage_dir=settings.storage_dir):
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Claim not found.")
                        return
                    self._send_json(HTTPStatus.OK, {"deleted": True, "claim_id": claim_id})
                    return

                m = re.fullmatch(r"/api/v1/documents/([^/]+)", path)
                if m:
                    deleted = delete_document(conn, document_id=m.group(1), storage_dir=settings.storage_dir)
                    if not deleted:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Document not found.")
                        return
                    self._send_json(HTTPStatus.OK, {"deleted": True, "document_id": m.group(1)})
                    return

                m = re.fullmatch(r"/api/v1/cases/([^/]+)", path)
                if m:
                    case_id = m.group(1)
                    docs = conn.execute("SELECT id FROM documents WHERE case_id = ?", (case_id,)).fetchall()
                    for doc in docs:
                        delete_document(conn, document_id=doc["id"], storage_dir=settings.storage_dir)
                    tasks = conn.execute("SELECT id FROM tasks WHERE case_id = ?", (case_id,)).fetchall()
                    for task in tasks:
                        delete_task(conn, task_id=task["id"], storage_dir=settings.storage_dir, commit=False)
                    cur = conn.execute("DELETE FROM cases WHERE id = ?", (case_id,))
                    conn.commit()
                    if cur.rowcount == 0:
                        self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Case not found.")
                        return
                    self._send_json(HTTPStatus.OK, {"deleted": True, "case_id": case_id})
                    return

                self._send_error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Endpoint not found.")
            except PaperlessError as exc:
                self._send_error(HTTPStatus.BAD_GATEWAY, "PAPERLESS_ERROR", str(exc))
            except OSError:
                conn.rollback()
                self._send_error(
                    HTTPStatus.INTERNAL_SERVER_ERROR, "STORAGE_ERROR",
                    "Storage operation failed; deletion may be incomplete.",
                )
            finally:
                conn.close()

    return RequestHandler


def create_server(
    host: str = "127.0.0.1",
    port: int | None = None,
    settings: Settings | None = None,
) -> ThreadingHTTPServer:
    resolved = settings or Settings.from_env()
    conn = connect(resolved.database_path)
    init_db(conn)
    conn.close()
    app_cfg = load_settings(_settings_path(resolved))
    handler_cls = build_handler(resolved)
    if port == 0:
        return ThreadingHTTPServer((host, 0), handler_cls)
    preferred = port if port is not None else (app_cfg.port or DEFAULT_PORT)
    return bind_server_with_fallback(host, preferred, handler_cls)


def main() -> None:
    resolved = Settings.from_env()
    server = create_server(settings=resolved)
    host, port = server.server_address
    url = f"http://{host}:{port}"
    print(f"ER Document Action Planner running at {url}")

    cfg_file = _settings_path(resolved)
    app_cfg = load_settings(cfg_file)
    watcher: DirectoryWatcherThread | None = None
    if app_cfg.watch_dir and app_cfg.watch_interval_seconds > 0:
        def _run_scan() -> None:
            current = load_settings(cfg_file)
            if not current.watch_dir:
                return
            conn = connect(resolved.database_path)
            init_db(conn)
            try:
                result = scan_watch_directory(
                    conn,
                    watch_dir=Path(current.watch_dir),
                    storage_dir=resolved.storage_dir,
                    extract_fn=lambda c, s, did: _extract_and_persist(
                        c, s, did, auto_create_tasks=current.auto_create_direct_deadline_tasks,
                        app_cfg=current,
                    ),
                )
                if result["errors"]:
                    logging.getLogger(__name__).error(
                        "Directory watcher failed to process %d file(s).", len(result["errors"])
                    )
            finally:
                conn.close()

        watcher = DirectoryWatcherThread(app_cfg.watch_interval_seconds, _run_scan)
        watcher.start()

    if getattr(sys, "frozen", False) or os.getenv("DAP_OPEN_BROWSER") == "1":
        import webbrowser

        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if watcher is not None:
            watcher.stop()
        server.server_close()


if __name__ == "__main__":
    main()
