"""Optional local OCR wrapper around Tesseract CLI."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def check_tesseract(tesseract_path: str = "tesseract") -> dict[str, object]:
    resolved = shutil.which(tesseract_path) or (tesseract_path if Path(tesseract_path).is_file() else None)
    return {
        "available": resolved is not None,
        "path": resolved or tesseract_path,
    }


def run_tesseract_on_image(
    image_path: Path,
    *,
    tesseract_path: str = "tesseract",
    language: str = "deu",
) -> str:
    """Run local Tesseract OCR on an image file and return extracted UTF-8 text."""
    status = check_tesseract(tesseract_path)
    if not status["available"]:
        raise RuntimeError(f"Tesseract executable not found: {tesseract_path}")
    result = subprocess.run(
        [str(status["path"]), str(image_path), "stdout", "-l", language],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError("Tesseract OCR failed.")
    return result.stdout.decode("utf-8", errors="replace")
