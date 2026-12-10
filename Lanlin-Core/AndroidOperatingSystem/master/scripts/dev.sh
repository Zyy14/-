#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

port_in_use() {
  lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
}

PIDS=()
LAN_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)

if port_in_use 8000; then
  echo "后端已在 :8000 运行，跳过启动。"
else
  ./venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
  PIDS+=($!)
fi

if port_in_use 5173; then
  echo "前端已在 :5173 运行，跳过启动。"
else
  (cd web && npm run dev -- --host 0.0.0.0 --port 5173 --strictPort) &
  PIDS+=($!)
fi

echo "本机打开: http://127.0.0.1:5173/"
if [ -n "${LAN_IP:-}" ]; then
  echo "局域网打开: http://${LAN_IP}:5173/"
fi

if [ ${#PIDS[@]} -eq 0 ]; then
  exit 0
fi

trap 'kill "${PIDS[@]}" 2>/dev/null' EXIT
wait
