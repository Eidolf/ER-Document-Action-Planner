"""Environment-driven application configuration.

No secrets, document contents, or personal data may be hardcoded here.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def _default_data_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"
    return Path("data")


@dataclass(frozen=True)
class Settings:
    database_path: Path
    storage_dir: Path
    ai_provider: str
    ai_enabled_globally: bool
    max_upload_bytes: int
    ocr_language: str

    @classmethod
    def from_env(cls) -> "Settings":
        base_dir = Path(os.getenv("DAP_DATA_DIR", str(_default_data_dir())))
        return cls(
            database_path=Path(os.getenv("DAP_DB_PATH", str(base_dir / "planner.db"))),
            storage_dir=Path(os.getenv("DAP_STORAGE_DIR", str(base_dir / "documents"))),
            ai_provider=os.getenv("DAP_AI_PROVIDER", "none").strip().lower(),
            ai_enabled_globally=os.getenv("DAP_AI_ENABLED", "false").strip().lower() == "true",
            max_upload_bytes=int(os.getenv("DAP_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024))),
            ocr_language=os.getenv("DAP_OCR_LANG", "deu"),
        )
