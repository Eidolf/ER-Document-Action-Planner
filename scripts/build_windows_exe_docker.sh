#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

echo "Building Windows EXE via Docker + Wine (cdrx/pyinstaller-windows:python3)..."
docker run --rm \
  -v "$ROOT_DIR:/src" \
  cdrx/pyinstaller-windows:python3 \
  "pip install --quiet keyring pywin32-ctypes && pyinstaller --noconfirm --clean --onefile --name ER-Document-Action-Planner \
    --add-data 'frontend;frontend' \
    --hidden-import keyring.backends.Windows \
    --hidden-import win32ctypes \
    --hidden-import win32ctypes.core \
    --hidden-import win32ctypes.core._winerrors \
    --hidden-import win32ctypes.core.compat \
    --hidden-import win32ctypes.core.ctypes \
    --hidden-import win32ctypes.core.ctypes._authentication \
    --hidden-import win32ctypes.core.ctypes._common \
    --hidden-import win32ctypes.core.ctypes._dll \
    --hidden-import win32ctypes.core.ctypes._nl_support \
    --hidden-import win32ctypes.core.ctypes._resource \
    --hidden-import win32ctypes.core.ctypes._system_information \
    --hidden-import win32ctypes.core.ctypes._time \
    --hidden-import win32ctypes.core.ctypes._util \
    --hidden-import win32ctypes.pywin32 \
    --hidden-import win32ctypes.pywin32.pywintypes \
    --hidden-import win32ctypes.pywin32.win32api \
    --hidden-import win32ctypes.pywin32.win32cred \
    --paths backend \
    backend/app/server.py"

if [ -f "$ROOT_DIR/dist/ER-Document-Action-Planner.exe" ]; then
  echo "Packing Windows EXE into dist/ER-Document-Action-Planner-windows-exe.zip..."
  python3 -c "
import zipfile
from pathlib import Path
root = Path('$ROOT_DIR')
exe = root / 'dist' / 'ER-Document-Action-Planner.exe'
out = root / 'dist' / 'ER-Document-Action-Planner-windows-exe.zip'
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
    zf.write(exe, exe.name)
print('Built:', out)
"
fi
