"""Disabled-AI provider returning an empty, valid extraction.v1 payload."""

from __future__ import annotations

from typing import Any

from app.providers.base import SCHEMA_VERSION


class NoneProvider:
    """Default provider when external/local AI is disabled."""

    provider_name = "none"
    model_name = "deterministic-only"

    def extract(
        self,
        *,
        document_id: str,
        pages: list[dict[str, Any]],
        prompt_version: str,
        ai_processing_allowed: bool,
    ) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "document_summary": {
                "document_type": "other",
                "document_date": None,
                "sender": None,
                "recipient": None,
                "reference_numbers": [],
            },
            "claims": [],
            "warnings": ["AI provider disabled (mode: none); deterministic rules only."],
        }
