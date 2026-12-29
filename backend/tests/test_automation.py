"""Tests for settings persistence, port +1 fallback, and automated directory import."""

from __future__ import annotations

from pathlib import Path

from app.db.database import connect, init_db
from app.server import _extract_and_persist, bind_server_with_fallback, build_handler
from app.config import Settings
from app.services.directory_watcher import scan_watch_directory
from app.services.settings_service import load_settings, update_settings


def test_settings_persistence_and_validation(tmp_path: Path) -> None:
    cfg_path = tmp_path / "settings.json"
    defaults = load_settings(cfg_path)
    assert defaults.port == 18420
    assert defaults.ai_provider == "none"

    updated = update_settings(
        cfg_path,
        {
            "port": 19100,
            "watch_dir": str(tmp_path / "inbox"),
            "watch_interval_seconds": 15,
            "ai_provider": "foundry",
            "foundry_deployment": "gpt-4o-mini",
        },
    )
    assert updated.port == 19100
    assert load_settings(cfg_path).foundry_deployment == "gpt-4o-mini"


def test_port_fallback_plus_one(tmp_path: Path) -> None:
    settings = Settings(tmp_path / "p.db", tmp_path / "d", "none", False, 1024 * 1024, "deu")
    handler = build_handler(settings)
    s1 = bind_server_with_fallback("127.0.0.1", 18490, handler)
    try:
        s2 = bind_server_with_fallback("127.0.0.1", s1.server_address[1], handler)
        try:
            assert s2.server_address[1] == s1.server_address[1] + 1
        finally:
            s2.server_close()
    finally:
        s1.server_close()


def test_directory_scan_imports_extracts_and_deduplicates(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "notice_1.txt").write_text(
        "Aktenzeichen: AUTO-01\nFrist: bitte bis zum 10.03.2027 antworten.\n",
        encoding="utf-8",
    )

    conn = connect(tmp_path / "planner.db")
    init_db(conn)
    storage_dir = tmp_path / "docs"

    res1 = scan_watch_directory(
        conn,
        watch_dir=inbox,
        storage_dir=storage_dir,
        extract_fn=lambda c, s, did: _extract_and_persist(c, s, did, auto_create_tasks=True),
    )
    assert res1["imported"] == 1
    assert res1["duplicates"] == 0
    assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 1

    res2 = scan_watch_directory(
        conn,
        watch_dir=inbox,
        storage_dir=storage_dir,
        extract_fn=lambda c, s, did: _extract_and_persist(c, s, did, auto_create_tasks=True),
    )
    assert res2["imported"] == 0
    assert res2["duplicates"] == 1
    assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 1


def test_secret_store_uses_keyring_and_reports_legacy_files(tmp_path: Path, monkeypatch) -> None:
    import pytest
    from app.services import secret_store

    class FakeKeyring:
        values = {}

        def set_password(self, service, name, value):
            self.values[(service, name)] = value

        def get_password(self, service, name):
            return self.values.get((service, name))

    fake = FakeKeyring()
    monkeypatch.setattr(secret_store, "_keyring", lambda: (fake, RuntimeError))
    assert not secret_store.has_secret(tmp_path, "paperless_token")
    (tmp_path / "secrets.enc").write_text("legacy", encoding="utf-8")
    with pytest.raises(secret_store.SecretStoreError, match="Alte Zugangsdaten"):
        secret_store.get_secret(tmp_path, "paperless_token")
    secret_store.set_secret(tmp_path, "paperless_token", "synthetic-token")
    assert secret_store.get_secret(tmp_path, "paperless_token") == "synthetic-token"
    assert (tmp_path / "secrets.enc").read_text(encoding="utf-8") == "legacy"


def test_invalid_settings_are_not_silently_reset(tmp_path: Path) -> None:
    import pytest

    path = tmp_path / "settings.json"
    path.write_text("{invalid", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid JSON"):
        load_settings(path)
    path.write_text('{"ai_enabled_globally": "false"}', encoding="utf-8")
    with pytest.raises(ValueError, match="boolean"):
        load_settings(path)
