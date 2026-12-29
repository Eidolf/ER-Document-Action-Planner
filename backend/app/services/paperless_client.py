"""Read-only Paperless-ngx API adapter (stdlib urllib) with selective import."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, List, Optional


class PaperlessError(RuntimeError):
    """Raised when Paperless-ngx API communication fails."""


def _paperless_get(url: str, token: str) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Token {token}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise PaperlessError(f"Paperless-ngx HTTP-Fehler {exc.code}.") from exc
    except (urllib.error.URLError, ValueError) as exc:
        raise PaperlessError("Verbindung zu Paperless-ngx fehlgeschlagen.") from exc


def fetch_paperless_pdf_bytes(*, base_url: str, token: str, external_id: str) -> bytes:
    """Fetch the original PDF bytes directly from Paperless-ngx without storing them."""
    cleaned = base_url.rstrip("/")
    if not cleaned:
        raise PaperlessError("Paperless-ngx URL ist nicht konfiguriert.")
    if not token:
        raise PaperlessError("Paperless-ngx API-Token ist nicht hinterlegt.")
    url = f"{cleaned}/api/documents/{external_id}/preview/"
    req = urllib.request.Request(url, headers={"Authorization": f"Token {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise PaperlessError(f"Paperless-ngx PDF HTTP-Fehler {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise PaperlessError("Paperless-ngx PDF konnte nicht geladen werden.") from exc


def fetch_paperless_metadata(*, base_url: str, token: str) -> dict[str, list[dict[str, str]]]:
    """Fetch available tags and storage paths from Paperless-ngx."""
    cleaned = base_url.rstrip("/")
    if not cleaned:
        raise PaperlessError("Paperless-ngx URL ist nicht konfiguriert.")
    if not token:
        raise PaperlessError("Paperless-ngx API-Token ist nicht hinterlegt.")
    tags_raw = _paperless_get(f"{cleaned}/api/tags/?page_size=200", token).get("results", [])
    paths_raw = _paperless_get(f"{cleaned}/api/storage_paths/?page_size=200", token).get("results", [])
    return {
        "tags": [{"id": str(t.get("id", "")), "name": str(t.get("name", ""))} for t in tags_raw],
        "storage_paths": [{"id": str(p.get("id", "")), "name": str(p.get("name", ""))} for p in paths_raw],
    }


def _resolve_filter_ids(
    raw_value: str,
    *,
    base_url: str,
    token: str,
    kind: str,
) -> str:
    """Accept either numeric Paperless IDs ('1,4') or names ('Project,Invoice')."""
    tokens = [t.strip() for t in raw_value.split(",") if t.strip()]
    if not tokens:
        return ""
    if all(t.isdigit() for t in tokens):
        return ",".join(tokens)

    meta = fetch_paperless_metadata(base_url=base_url, token=token)
    lookup = {item["name"].lower(): item["id"] for item in meta.get(kind, [])}
    resolved: list[str] = []
    for t in tokens:
        if t.isdigit():
            resolved.append(t)
        elif t.lower() in lookup:
            resolved.append(lookup[t.lower()])
        else:
            raise PaperlessError(f"Unbekannter Paperless-Filter: {t}")
    return ",".join(resolved)


def fetch_paperless_documents(
    *,
    base_url: str,
    token: str,
    query: str = "",
    tag_ids: str = "",
    storage_path_ids: str = "",
    limit: int = 50,
    document_ids: Optional[List[str]] = None,
) -> list[dict[str, Any]]:
    """Fetch document metadata and existing OCR content from Paperless-ngx.

    If document_ids is provided, only those specific documents are fetched.
    """
    cleaned = base_url.rstrip("/")
    if not cleaned:
        raise PaperlessError("Paperless-ngx URL ist nicht konfiguriert.")
    if not token:
        raise PaperlessError("Paperless-ngx API-Token ist nicht hinterlegt.")

    if document_ids:
        items: list[dict[str, Any]] = []
        for doc_id in document_ids:
            doc = _paperless_get(f"{cleaned}/api/documents/{doc_id}/", token)
            items.append(
                {
                    "external_id": str(doc.get("id", doc_id)),
                    "title": str(doc.get("title") or f"Dokument {doc_id}"),
                    "filename": str(doc.get("original_file_name") or doc.get("title") or f"paperless_{doc_id}.txt"),
                    "content": str(doc.get("content") or ""),
                    "document_date": doc.get("created_date") or doc.get("created"),
                }
            )
        return items

    params = {"page_size": str(int(limit))}
    if query.strip():
        params["query"] = query.strip()
    resolved_tags = _resolve_filter_ids(tag_ids, base_url=cleaned, token=token, kind="tags")
    if resolved_tags:
        params["tags__id__in"] = resolved_tags
    resolved_paths = _resolve_filter_ids(storage_path_ids, base_url=cleaned, token=token, kind="storage_paths")
    if resolved_paths:
        params["storage_path__id__in"] = resolved_paths
    url = f"{cleaned}/api/documents/?{urllib.parse.urlencode(params)}"
    payload = _paperless_get(url, token)

    results = payload.get("results", [])
    items = []
    for doc in results:
        items.append(
            {
                "external_id": str(doc.get("id", "")),
                "title": str(doc.get("title") or doc.get("original_file_name") or f"Dokument {doc.get('id')}"),
                "filename": str(doc.get("original_file_name") or doc.get("title") or f"paperless_{doc.get('id')}.txt"),
                "content": str(doc.get("content") or ""),
                "document_date": doc.get("created_date") or doc.get("created"),
            }
        )
    return items
