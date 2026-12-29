"""Provider protocol and typed errors for document extraction."""

from __future__ import annotations

from typing import Any

try:
    from typing import Protocol
except ImportError:  # Python 3.7 compatibility for Wine/PyInstaller builds
    class Protocol:  # type: ignore[no-redef]
        pass


SCHEMA_VERSION = "extraction.v1"


class ProviderError(RuntimeError):
    """Base error for extraction provider failures."""


class PolicyBlockedError(ProviderError):
    """Raised when AI processing is blocked by case or global privacy policy."""


class ExtractionProvider(Protocol):
    provider_name: str
    model_name: str

    def extract(
        self,
        *,
        document_id: str,
        pages: list[dict[str, Any]],
        prompt_version: str,
        ai_processing_allowed: bool,
    ) -> dict[str, Any]:
        """Return a validated extraction.v1 payload or raise a typed ProviderError."""
