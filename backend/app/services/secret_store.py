"""Store credentials in the operating system keyring or environment."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


class SecretStoreError(RuntimeError):
    """The configured secret store is unavailable or needs migration."""


def _keyring() -> tuple[Any, type[Exception]]:
    try:
        import keyring
        from keyring.errors import KeyringError
    except ImportError as exc:
        raise SecretStoreError(
            "Für gespeicherte Zugangsdaten sind das Paket keyring und ein System-Schlüsselbund erforderlich."
        ) from exc
    if os.name == "nt":
        try:
            from keyring.backends.Windows import WinVaultKeyring

            keyring.set_keyring(WinVaultKeyring())
        except Exception:
            pass
    return keyring, KeyringError


def _service(data_dir: Path) -> str:
    return f"ER-Document-Action-Planner:{data_dir.resolve()}"


def set_secret(data_dir: Path, name: str, value: str) -> None:
    cleaned = value.strip()
    if not cleaned:
        raise SecretStoreError("Ein leerer Zugangswert kann nicht gespeichert werden.")
    keyring, error_type = _keyring()
    try:
        keyring.set_password(_service(data_dir), name, cleaned)
    except (error_type, OSError) as exc:
        raise SecretStoreError(
            f"Der System-Schlüsselbund konnte den Zugangswert nicht speichern ({type(exc).__name__}: {exc})."
        ) from exc


def get_secret(data_dir: Path, name: str, env_var_name: str = "") -> str:
    if env_var_name:
        value = os.getenv(env_var_name, "").strip()
        if value:
            return value
    keyring, error_type = _keyring()
    try:
        value = keyring.get_password(_service(data_dir), name)
    except (error_type, OSError) as exc:
        raise SecretStoreError("Auf den System-Schlüsselbund konnte nicht zugegriffen werden.") from exc
    if value:
        return value
    if (data_dir / "secrets.enc").exists():
        raise SecretStoreError(
            "Alte Zugangsdaten-Datei gefunden. Zugangsdaten erneut eingeben oder Umgebungsvariablen nutzen; "
            "die alten Dateien wurden nicht verändert."
        )
    return ""


def has_secret(data_dir: Path, name: str, env_var_name: str = "") -> bool:
    return bool(get_secret(data_dir, name, env_var_name))
