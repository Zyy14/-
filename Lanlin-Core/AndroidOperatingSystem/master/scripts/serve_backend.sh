#!/usr/bin/env bash
# 常驻后端（无 --reload，适合 LaunchAgent / 长 OCR）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
exec "$ROOT/venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port 8000
