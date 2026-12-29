"""Verify package contents without touching existing build artifacts."""

import importlib.util
import zipfile
from pathlib import Path

import pytest


def test_portable_package_contains_current_docs_and_preserves_existing_output(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("package_builder", root / "scripts/build_portable_package.py")
    assert spec and spec.loader
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    zip_path = tmp_path / "portable.zip"
    monkeypatch.setattr(builder, "DIST_DIR", tmp_path)
    monkeypatch.setattr(builder, "ZIP_PATH", zip_path)
    builder.build_package()
    with zipfile.ZipFile(zip_path) as package:
        prefix = "ER-Document-Action-Planner-portable/"
        assert package.read(prefix + "README.md") == (root / "README.md").read_bytes()
        assert package.read(prefix + "LICENSE") == (root / "LICENSE").read_bytes()
        assert package.read(prefix + "frontend/vendor/jsQR.LICENSE") == (
            root / "frontend/vendor/jsQR.LICENSE"
        ).read_bytes()
        assert prefix + "docs/DEVELOPMENT_PLAN.md" in package.namelist()
        assert prefix + "AGENTS.md" in package.namelist()
    with pytest.raises(FileExistsError):
        builder.build_package()
