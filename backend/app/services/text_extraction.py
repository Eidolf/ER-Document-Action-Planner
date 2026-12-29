"""Embedded text extraction and quality heuristics.

Prefers embedded PDF text via PyMuPDF when installed, never fakes OCR output.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.services.ocr_service import run_tesseract_on_image


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    method: str
    text_content: str
    quality_score: float
    needs_review: bool


def is_ocr_available() -> dict[str, bool]:
    """Check whether local OCR binaries are available on PATH."""
    return {
        "tesseract": shutil.which("tesseract") is not None,
        "ocrmypdf": shutil.which("ocrmypdf") is not None,
    }


def score_text_quality(text: str) -> float:
    """Simple heuristic between 0.0 and 1.0 based on readable character density."""
    stripped = text.strip()
    if not stripped:
        return 0.0
    printable = sum(1 for ch in stripped if ch.isalnum() or ch.isspace() or ch in ".,;:-/()")
    ratio = printable / len(stripped)
    length_factor = min(len(stripped) / 120.0, 1.0)
    return round(ratio * length_factor, 3)


def extract_pages_from_file(
    file_path: Path, quality_threshold: float = 0.45, *,
    ocr_enabled: bool = False, tesseract_path: str = "tesseract", ocr_language: str = "deu",
) -> list[ExtractedPage]:
    """Extract text pages from a plain-text file or a PDF (via PyMuPDF if available).

    Raises RuntimeError for PDF files if PyMuPDF is not installed instead of
    silently returning empty placeholder text.
    """
    suffix = file_path.suffix.lower()
    if suffix in {".txt", ".md"}:
        content = file_path.read_text(encoding="utf-8")
        score = score_text_quality(content)
        return [
            ExtractedPage(
                page_number=1,
                method="embedded",
                text_content=content,
                quality_score=score,
                needs_review=score < quality_threshold,
            )
        ]

    if suffix == ".pdf":
        try:
            import fitz  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "PyMuPDF (fitz) is required for PDF text extraction. Install backend[pdf]."
            ) from exc

        pages: list[ExtractedPage] = []
        with fitz.open(str(file_path)) as doc:
            for index, page in enumerate(doc, start=1):
                text = page.get_text("text") or ""
                score = score_text_quality(text)
                method = "embedded" if text.strip() else "needs_ocr"
                if score < quality_threshold and ocr_enabled:
                    with tempfile.TemporaryDirectory(prefix="dap-ocr-") as directory:
                        image = Path(directory) / "page.png"
                        page.get_pixmap(matrix=fitz.Matrix(2, 2)).save(str(image))
                        text = run_tesseract_on_image(
                            image, tesseract_path=tesseract_path, language=ocr_language
                        )
                    score = score_text_quality(text)
                    method = "tesseract_ocr"
                pages.append(
                    ExtractedPage(
                        page_number=index,
                        method=method,
                        text_content=text,
                        quality_score=score,
                        needs_review=(not text.strip()) or score < quality_threshold,
                    )
                )
        return pages

    raise ValueError(f"Unsupported file extension: {suffix}")
