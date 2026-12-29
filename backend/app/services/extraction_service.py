"""Deterministic German claim extraction and extraction.v1 validation."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.providers.base import SCHEMA_VERSION
from app.services.action_plan import extract_action_plan_claims, is_covered_by_plan

GERMAN_DATE_RE = re.compile(r"\b(\d{1,2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{4})\b")
ISO_DATE_RE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
GERMAN_SHORT_DATE_RE = re.compile(r"\b(\d{1,2})\s*\.\s*(\d{1,2})\s*\.\s*(?!\d)")
GERMAN_MONTHS = {
    "januar": 1, "februar": 2, "märz": 3, "maerz": 3, "april": 4,
    "mai": 5, "juni": 6, "juli": 7, "august": 8, "september": 9,
    "oktober": 10, "november": 11, "dezember": 12,
}
GERMAN_MONTH_DATE_RE = re.compile(
    r"\b(\d{1,2})\s*\.\s*(januar|februar|märz|maerz|april|mai|juni|juli|august|september|oktober|november|dezember)(?:\s+(\d{4}))?\b",
    re.IGNORECASE,
)
DEADLINE_HINT_RE = re.compile(
    r"\b(frist|stichtag|spätestens|bis zum|fällig am|einzureichen|einreichen)\b",
    re.IGNORECASE,
)
ACTION_HINT_RE = re.compile(
    r"\b(bitte|aufforder|erforderlich|notwendig|nachreichen|übermitteln|ausfüllen|unterschreiben|beantragen|zurücksenden|melden|kontaktieren)\b",
    re.IGNORECASE,
)
NOISE_LINE_RE = re.compile(
    r"(bei rückfragen|rückfragen geben sie|vielen dank|bitte benennen|entfällt\s*/\s*nicht erforderlich|nicht erforderlich|bei fragen wenden sie sich|haben sie fragen|ombudsperson|gesetzlichen aufbewahrungsfristen|spielen? keine rolle|spielt keine rolle|aok\s*-\s*80\d{3}|pflicht.*daten.*übermitteln|zurücksenden\)$)",
    re.IGNORECASE,
)
REFERENCE_RE = re.compile(
    r"\b(?:aktenzeichen|az\.?|referenz|vorgangsnummer|kundennummer)[:\s]+([A-Z0-9][A-Z0-9\-/]{3,})\b",
    re.IGNORECASE,
)

VALID_ORIGIN_CATEGORIES = {"direct", "derived", "ai_recommendation"}
VALID_CLAIM_TYPES = {
    "deadline",
    "appointment",
    "requirement",
    "contact",
    "reference",
    "fact",
    "status_update",
}


def normalize_german_date(day: str, month: str, year: str) -> str | None:
    """Convert DD.MM.YYYY to ISO YYYY-MM-DD, returning None if invalid."""
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def _extract_best_date(text: str) -> tuple[str | None, bool]:
    """Return a date only when one unambiguous date includes an explicit year."""
    dates = [
        normalize_german_date(*match.groups())
        for match in GERMAN_DATE_RE.finditer(text)
    ]
    for match in ISO_DATE_RE.finditer(text):
        year, month, day = match.groups()
        dates.append(normalize_german_date(day, month, year))
    for match in GERMAN_MONTH_DATE_RE.finditer(text):
        day_s, month_name, year_s = match.groups()
        if not year_s:
            return None, True
        dates.append(normalize_german_date(day_s, str(GERMAN_MONTHS[month_name.lower()]), year_s))
    if GERMAN_SHORT_DATE_RE.search(text):
        return None, True
    if len(dates) == 1 and dates[0]:
        return dates[0], False
    return None, False


def _extract_source_dates(text: str) -> list[str]:
    """Return all valid explicit-year dates literally present in the source text."""
    dates = [
        normalize_german_date(*match.groups())
        for match in GERMAN_DATE_RE.finditer(text)
    ]
    for match in ISO_DATE_RE.finditer(text):
        year, month, day = match.groups()
        dates.append(normalize_german_date(day, month, year))
    for match in GERMAN_MONTH_DATE_RE.finditer(text):
        day_s, month_name, year_s = match.groups()
        if year_s:
            dates.append(normalize_german_date(day_s, str(GERMAN_MONTHS[month_name.lower()]), year_s))
    return [value for value in dates if value is not None]


def _is_duplicate_text(candidate: str, existing_list: list[str]) -> bool:
    norm = re.sub(r"\s+", " ", candidate.lower()).strip()
    if len(norm) < 12:
        return False
    for prev in existing_list:
        if norm == prev or norm in prev or prev in norm:
            return True
    return False


def extract_deterministic_claims(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract verifiable references and deadline candidates directly from page text."""
    plan_claims = extract_action_plan_claims(pages)
    claims: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str | None]] = set()
    seen_texts: list[str] = []
    for page in pages:
        page_number = int(page["page_number"])
        text = str(page.get("text_content", ""))
        for line_idx, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue

            for ref_match in REFERENCE_RE.finditer(stripped):
                dedup_key = ("reference", ref_match.group(1), ref_match.group(1))
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                claims.append(
                    {
                        "claim_type": "reference",
                        "origin_category": "direct",
                        "raw_text": ref_match.group(0),
                        "normalized_value": ref_match.group(1),
                        "page_number": page_number,
                        "line_hint": f"line {line_idx}",
                        "confidence": 0.95,
                        "rationale": "Matched deterministic reference pattern.",
                    }
                )

            if DEADLINE_HINT_RE.search(stripped):
                normalized, inferred_year = _extract_best_date(stripped)
                rationale = (
                    "Date has no year; review required."
                    if inferred_year
                    else (
                        "Matched deadline keyword with verifiable date."
                        if normalized
                        else "Matched deadline keyword without verifiable date; review required."
                    )
                )
                norm_line = re.sub(r"\s+", " ", stripped.lower()).strip()
                if _is_duplicate_text(stripped, seen_texts):
                    continue
                seen_texts.append(norm_line)
                claims.append(
                    {
                        "claim_type": "deadline",
                        "origin_category": "direct",
                        "raw_text": stripped,
                        "normalized_value": normalized,
                        "page_number": page_number,
                        "line_hint": f"line {line_idx}",
                        "confidence": 0.85 if normalized else 0.4,
                        "rationale": rationale,
                    }
                )
            elif ACTION_HINT_RE.search(stripped):
                if len(stripped) < 22 or NOISE_LINE_RE.search(stripped):
                    continue
                norm_line = re.sub(r"\s+", " ", stripped.lower()).strip()
                if _is_duplicate_text(stripped, seen_texts):
                    continue
                seen_texts.append(norm_line)
                normalized, _ = _extract_best_date(stripped)
                claims.append(
                    {
                        "claim_type": "requirement",
                        "origin_category": "direct",
                        "raw_text": stripped,
                        "normalized_value": normalized,
                        "page_number": page_number,
                        "line_hint": f"line {line_idx}",
                        "confidence": 0.7 if normalized else 0.55,
                        "rationale": (
                            "Matched action keyword with an explicit date; review required."
                            if normalized
                            else "Matched action keyword without an unambiguous date; review required."
                        ),
                    }
                )
    return plan_claims + [claim for claim in claims if not is_covered_by_plan(claim, plan_claims)]


HALF_YEAR_RE = re.compile(
    r"\b(erste|zweite)[nmrs]?\s+(?:kalender)?halbjahr(?:es)?\s+(\d{4})\b", re.IGNORECASE
)
FORM_HINT_RE = re.compile(
    r"\b(gut lesbar|leserlich|druckbuchstaben|blockschrift)\b"
    r"|^(?:hinweise?:\s*)?bitte tragen sie\b.*\bein[.!]?$"
    r"|^\d+[).]\s*ausfüllen\b.*:$",
    re.IGNORECASE,
)
# A line that also asks to hand something in or sign is never treated as a mere hint.
SUBMISSION_RE = re.compile(
    r"\b(send|zurücksend|einreich|reichen|nachreich|unterschr|übermitt|beifüg|beilegen|vorlegen)",
    re.IGNORECASE,
)


def is_form_hint(text: str) -> bool:
    """Recognize general form-filling advice that needs no task of its own."""
    line = text.strip()
    return bool(
        FORM_HINT_RE.search(line)
        and not SUBMISSION_RE.search(line)
        and not DEADLINE_HINT_RE.search(line)
        and not _extract_source_dates(line)
    )


def suggest_due_date(text: str, today: date) -> str | None:
    """Propose a due date the text only implies; callers must require user confirmation."""
    if _extract_source_dates(text):
        return None
    half_years = HALF_YEAR_RE.findall(text)
    day_months = {
        (int(day), int(month)) for day, month in GERMAN_SHORT_DATE_RE.findall(text)
    } | {
        (int(match.group(1)), GERMAN_MONTHS[match.group(2).lower()])
        for match in GERMAN_MONTH_DATE_RE.finditer(text)
    }
    if len(half_years) + len(day_months) != 1:
        return None
    if half_years:
        half, year = half_years[0]
        end = "06-30" if half.lower() == "erste" else "12-31"
        return f"{year}-{end}"
    day, month = day_months.pop()
    # Several years ahead so that 29 February finds its next leap year.
    for year in range(today.year, today.year + 9):
        value = normalize_german_date(str(day), str(month), str(year))
        if value and value >= today.isoformat():
            return value
    return None


def repair_page_numbers(payload: dict[str, Any], pages: list[dict[str, Any]]) -> None:
    """Replace a nonexistent page number when the quote occurs on exactly one page."""
    claims = payload.get("claims")
    if not isinstance(claims, list):
        return
    known = {page["page_number"] for page in pages}
    for claim in claims:
        if not isinstance(claim, dict) or claim.get("page_number") in list(known):
            continue
        quote = claim.get("raw_text")
        if not isinstance(quote, str) or not quote.strip():
            continue
        matches = [
            page["page_number"] for page in pages
            if _normalize_quote(quote) in _normalize_quote(str(page.get("text_content", "")))
        ]
        if len(matches) == 1:
            claim["page_number"] = matches[0]


def _normalize_quote(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def downgrade_unverified_quotes(payload: dict[str, Any], pages: list[dict[str, Any]]) -> list[int]:
    """Demote claims whose quote is not on the stated page; return their indices."""
    claims = payload.get("claims")
    if not isinstance(claims, list):
        return []
    texts = {
        page["page_number"]: _normalize_quote(str(page.get("text_content", ""))) for page in pages
    }
    unverified: list[int] = []
    for idx, claim in enumerate(claims):
        if not isinstance(claim, dict):
            continue
        quote = claim.get("raw_text")
        if not isinstance(quote, str) or not quote.strip():
            continue
        page_number = claim.get("page_number")
        known_page = isinstance(page_number, int) and page_number in texts
        if known_page and _normalize_quote(quote) in texts[page_number]:
            continue
        confidence = claim.get("confidence")
        claim["origin_category"] = "ai_recommendation"
        claim["normalized_value"] = None
        claim["confidence"] = min(confidence, 0.3) if isinstance(confidence, (int, float)) else 0.3
        if not known_page:
            claim["page_number"] = None
        unverified.append(idx)
    return unverified


def discard_unsupported_dates(
    payload: dict[str, Any], page_count: int, pages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Null direct claim dates the quote does not support, returning their diagnostics."""
    diagnostics: list[dict[str, Any]] = []
    validate_extraction_payload(payload, page_count, pages, diagnostics=diagnostics)
    discarded = [item for item in diagnostics if "reason" in item]
    for item in discarded:
        payload["claims"][item["claim_index"]]["normalized_value"] = None
    return discarded


def validate_extraction_payload(
    payload: dict[str, Any], page_count: int, pages: list[dict[str, Any]] | None = None,
    *, diagnostics: list[dict[str, Any]] | None = None,
    unverified: list[int] | None = None,
) -> list[str]:
    """Validate an extraction.v1 payload and return a list of validation errors."""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["Payload must be an object."]
    if payload.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"Expected schema_version={SCHEMA_VERSION!r}.")
    summary = payload.get("document_summary")
    if not isinstance(summary, dict):
        errors.append("Field 'document_summary' must be an object.")
    else:
        document_type = summary.get("document_type")
        if not isinstance(document_type, str) or document_type not in {"letter", "invoice", "notice", "medical_report", "form", "other"}:
            errors.append("document_summary.document_type is invalid.")
        for field in ("document_date", "sender", "recipient"):
            if field not in summary or (summary[field] is not None and not isinstance(summary[field], str)):
                errors.append(f"document_summary.{field} must be a string or null.")
        references = summary.get("reference_numbers")
        if not isinstance(references, list) or not all(isinstance(item, str) for item in references):
            errors.append("document_summary.reference_numbers must be a list of strings.")
    warnings = payload.get("warnings")
    if not isinstance(warnings, list) or not all(isinstance(item, str) for item in warnings):
        errors.append("Field 'warnings' must be a list of strings.")
    claims = payload.get("claims")
    if not isinstance(claims, list):
        errors.append("Field 'claims' must be a list.")
        return errors

    for idx, claim in enumerate(claims):
        error_start = len(errors)
        date_diagnostics: dict[str, Any] = {}
        if not isinstance(claim, dict):
            errors.append(f"claims[{idx}] must be an object.")
            if diagnostics is not None:
                diagnostics.append({"claim_index": idx, "errors": errors[error_start:]})
            continue
        for field in ("normalized_value", "confidence", "rationale"):
            if field not in claim:
                errors.append(f"claims[{idx}].{field} is required.")
        claim_type = claim.get("claim_type")
        origin_category = claim.get("origin_category")
        if not isinstance(claim_type, str) or claim_type not in VALID_CLAIM_TYPES:
            errors.append(f"claims[{idx}].claim_type is invalid.")
        if not isinstance(origin_category, str) or origin_category not in VALID_ORIGIN_CATEGORIES:
            errors.append(f"claims[{idx}].origin_category is invalid.")
        page_num = claim.get("page_number")
        quote_demoted = unverified is not None and idx in unverified
        if not (quote_demoted and page_num is None) and (
            not isinstance(page_num, int) or isinstance(page_num, bool) or not (1 <= page_num <= page_count)
        ):
            errors.append(f"claims[{idx}].page_number out of range.")
        raw_text = claim.get("raw_text")
        if not isinstance(raw_text, str) or not raw_text.strip():
            errors.append(f"claims[{idx}].raw_text must not be empty.")
        elif not quote_demoted and pages is not None and isinstance(page_num, int):
            page = next((p for p in pages if p.get("page_number") == page_num), None)
            if not page or _normalize_quote(raw_text) not in _normalize_quote(str(page.get("text_content", ""))):
                errors.append(f"claims[{idx}].raw_text is not supported by the specified page.")
        value = claim.get("normalized_value")
        if value is not None and not isinstance(value, str):
            errors.append(f"claims[{idx}].normalized_value must be a string or null.")
        if isinstance(claim_type, str) and claim_type in {"deadline", "appointment"} and value:
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError("Non-canonical ISO date.")
            except (TypeError, ValueError):
                errors.append(f"claims[{idx}].normalized_value must be an ISO date.")
            if origin_category == "direct" and isinstance(raw_text, str):
                if value not in _extract_source_dates(raw_text):
                    errors.append(f"claims[{idx}].normalized_value is not supported by the source.")
                    if diagnostics is not None:
                        source_dates = _extract_source_dates(raw_text)
                        page = next(
                            (p for p in (pages or []) if p.get("page_number") == page_num),
                            None,
                        )
                        page_dates = _extract_source_dates(str(page.get("text_content", ""))) if page else []
                        numeric_dates = re.findall(
                            r"(?<!\d)\d{1,4}(?:\s*[./-]\s*\d{1,4}){2}(?!\d)", raw_text
                        )
                        date_diagnostics = {
                            "reason": "date_mismatch" if source_dates else "no_recognized_source_date",
                            "source_date_count": len(source_dates),
                            "source_has_yearless_date": bool(
                                GERMAN_SHORT_DATE_RE.search(GERMAN_DATE_RE.sub("", raw_text))
                                or any(
                                    not match.group(3)
                                    for match in GERMAN_MONTH_DATE_RE.finditer(raw_text)
                                )
                            ),
                            "normalized_date_in_page": value in page_dates,
                            "source_numeric_date_shapes": sorted({
                                re.sub(r"\s+", "", re.sub(r"\d", "d", candidate))
                                for candidate in numeric_dates
                            })[:10],
                        }
        confidence = claim.get("confidence")
        if confidence is not None and (
            isinstance(confidence, bool) or not isinstance(confidence, (int, float))
            or not 0 <= confidence <= 1
        ):
            errors.append(f"claims[{idx}].confidence must be between 0 and 1 or null.")
        if claim.get("rationale") is not None and not isinstance(claim["rationale"], str):
            errors.append(f"claims[{idx}].rationale must be a string or null.")
        if diagnostics is not None and len(errors) > error_start:
            diagnostics.append({
                "claim_index": idx,
                "errors": errors[error_start:],
                **date_diagnostics,
            })
    return errors
