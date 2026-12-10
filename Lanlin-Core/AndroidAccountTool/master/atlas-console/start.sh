#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [ ! -x .venv/bin/uvicorn ]; then
  echo "缺少后端环境，请先运行 ./setup.sh" >&2
  exit 1
fi

if [ ! -f frontend/dist/index.html ]; then
  echo "→ 未找到前端构建产物，正在构建"
  (
    cd frontend
    pnpm install --frozen-lockfile
    pnpm build
  )
fi

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

echo "Atlas 正在启动：http://${HOST}:${PORT}"
exec .venv/bin/uvicorn app.main:app \
  --app-dir backend \
  --host "$HOST" \
  --port "$PORT"
