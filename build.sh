#!/usr/bin/env bash
# Build a Linux/macOS binary with PyInstaller (dev validation; Windows uses build.bat or CI).
set -euo pipefail
cd "$(dirname "$0")"

python3 -m venv .venv-build || true
.venv-build/bin/pip install --upgrade pip -q
.venv-build/bin/pip install -r requirements-dev.txt -q
.venv-build/bin/pyinstaller --noconfirm whisperfree.spec
echo "Built: dist/whisperfree"
