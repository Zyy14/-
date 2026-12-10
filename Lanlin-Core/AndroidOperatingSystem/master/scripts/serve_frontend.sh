#!/usr/bin/env bash
# 常驻前端 Vite（供控制台打开 http://127.0.0.1:5173/）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/web"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
exec /opt/homebrew/bin/npm run dev -- --host 0.0.0.0 --port 5173 --strictPort
