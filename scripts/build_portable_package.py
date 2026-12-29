"""Build a portable software package with launchers and documentation.

Includes backend, frontend, one-click Windows/Linux launchers, and a short
German test guide. Optional integrations require additional dependencies.
"""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT / "dist"
PACKAGE_NAME = "ER-Document-Action-Planner-portable"
ZIP_PATH = DIST_DIR / f"{PACKAGE_NAME}.zip"

START_BAT = r"""@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (
  echo Python 3 wurde nicht gefunden. Bitte Python 3.11+ installieren und "Add Python to PATH" aktivieren.
  pause
  exit /b 1
)
set DAP_OPEN_BROWSER=1
cd backend
python -m app.server
pause
"""

START_PS1 = r"""$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  Write-Host "Python 3 wurde nicht gefunden. Bitte Python 3.11+ installieren." -ForegroundColor Red
  Read-Host "Enter zum Beenden"
  exit 1
}
$env:DAP_OPEN_BROWSER = "1"
Set-Location (Join-Path $PSScriptRoot "backend")
python -m app.server
"""

START_SH = """#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export DAP_OPEN_BROWSER=1
cd backend
exec python3 -m app.server
"""

TEST_GUIDE = """ER Document Action Planner - Portables Testpaket
=================================================

Start unter Windows:
1. Dieses ZIP-Archiv komplett entpacken.
2. Doppelklick auf "Start-ER-Document-Action-Planner.bat"
   (oder Start-ER-Document-Action-Planner.ps1 in PowerShell).
3. Der Browser oeffnet sich mit dem tatsaechlich verwendeten lokalen Port.

Voraussetzungen fuer dieses portable Testpaket:
- Python 3.11+. Fuer PDF: pip install pymupdf.
- Fuer die sichere Speicherung von Zugangsdaten: pip install keyring und
  einen funktionierenden System-Schluesselbund bereitstellen.
- Ein Windows-Build ist ueber den manuell ausloesbaren Projektworkflow vorgesehen,
  aber nicht als abgenommen nachgewiesen.

Optionale spaetere Erweiterungen (erfordern externe Software/Konfiguration):
- Lokale Scan-OCR: Tesseract und das deutsche Sprachpaket installieren
- Paperless-ngx / Microsoft Foundry: URL bzw. API-Key per Umgebungsvariable setzen
"""


def _ignore_junk(_dir: str, names: list[str]) -> set[str]:
    return {n for n in names if n in {"__pycache__", ".pytest_cache", "data"} or n.endswith(".pyc")}


def build_package() -> Path:
    if ZIP_PATH.exists():
        raise FileExistsError(f"Package already exists; choose an empty output location: {ZIP_PATH}")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dap-package-") as directory:
        package_dir = Path(directory) / PACKAGE_NAME
        package_dir.mkdir()
        shutil.copytree(ROOT / "backend", package_dir / "backend", ignore=_ignore_junk)
        shutil.copytree(ROOT / "frontend", package_dir / "frontend", ignore=_ignore_junk)
        shutil.copytree(ROOT / "docs", package_dir / "docs")
        for name in ("README.md", "CHANGELOG.md", "AGENTS.md", "LICENSE"):
            shutil.copy2(ROOT / name, package_dir / name)
        (package_dir / "Start-ER-Document-Action-Planner.bat").write_text(START_BAT, encoding="utf-8")
        (package_dir / "Start-ER-Document-Action-Planner.ps1").write_text(START_PS1, encoding="utf-8")
        start_sh = package_dir / "start.sh"
        start_sh.write_text(START_SH, encoding="utf-8")
        start_sh.chmod(0o755)
        (package_dir / "ANLEITUNG_TEST.txt").write_text(TEST_GUIDE, encoding="utf-8")
        with zipfile.ZipFile(ZIP_PATH, "x", compression=zipfile.ZIP_DEFLATED) as zf:
            for file_path in sorted(package_dir.rglob("*")):
                if file_path.is_file():
                    arcname = Path(PACKAGE_NAME) / file_path.relative_to(package_dir)
                    zf.write(file_path, arcname)

    return ZIP_PATH


if __name__ == "__main__":
    zip_file = build_package()
    print(f"Built portable package: {zip_file}")
