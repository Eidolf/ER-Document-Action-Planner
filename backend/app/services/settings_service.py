"""Persistent runtime settings store (non-secret configuration)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


DEFAULT_PORT = 18420


@dataclass
class AppSettings:
    port: int = DEFAULT_PORT
    watch_dir: str = ""
    watch_interval_seconds: int = 30
    auto_extract: bool = True
    auto_create_direct_deadline_tasks: bool = False
    ocr_enabled: bool = True
    ocr_language: str = "deu"
    tesseract_path: str = "tesseract"
    ai_provider: str = "none"  # none | foundry | local
    ai_enabled_globally: bool = False
    foundry_endpoint: str = ""
    foundry_deployment: str = "gpt-4o-mini"
    foundry_api_key_env: str = "AZURE_OPENAI_API_KEY"
    foundry_custom_instructions: str = ""
    ai_debug_log: bool = False
    paperless_enabled: bool = False
    paperless_url: str = ""
    paperless_token_env: str = "PAPERLESS_API_TOKEN"
    paperless_tag_ids: str = ""
    paperless_storage_path_ids: str = ""


def load_settings(path: Path) -> AppSettings:
    if not path.is_file():
        return AppSettings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise ValueError("Settings file cannot be read or contains invalid JSON.") from exc
    if not isinstance(raw, dict):
        raise ValueError("Settings file must contain a JSON object.")
    defaults = asdict(AppSettings())
    filtered: dict[str, Any] = {}
    for key, default_val in defaults.items():
        if key not in raw:
            continue
        val = raw[key]
        if isinstance(default_val, bool):
            if not isinstance(val, bool):
                raise ValueError(f"Setting '{key}' must be a boolean.")
            filtered[key] = val
        elif isinstance(default_val, int):
            try:
                filtered[key] = int(val)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Setting '{key}' must be an integer.") from exc
        else:
            filtered[key] = str(val) if val is not None else ""
    return AppSettings(**filtered)


def save_settings(path: Path, settings: AppSettings) -> AppSettings:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    return settings


def update_settings(path: Path, updates: dict[str, Any]) -> AppSettings:
    current = asdict(load_settings(path))
    for key, val in updates.items():
        if key not in current:
            continue
        default_val = current[key]
        if isinstance(default_val, bool):
            if not isinstance(val, bool):
                raise ValueError(f"Setting '{key}' must be a boolean.")
            current[key] = val
        elif isinstance(default_val, int):
            current[key] = int(val)
        else:
            current[key] = str(val) if val is not None else ""
    if current["ai_provider"] not in {"none", "foundry", "local"}:
        raise ValueError("ai_provider must be 'none', 'foundry', or 'local'.")
    if current["port"] < 1024 or current["port"] > 65500:
        raise ValueError("port must be between 1024 and 65500.")
    if current["watch_interval_seconds"] < 0:
        raise ValueError("watch_interval_seconds must be >= 0.")
    return save_settings(path, AppSettings(**current))
