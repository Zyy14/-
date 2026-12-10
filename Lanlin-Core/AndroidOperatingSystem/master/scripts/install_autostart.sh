#!/usr/bin/env bash
# 安装并加载开机自启 / 崩溃重启（后端 8000 + 前端 5173）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AGENTS="$HOME/Library/LaunchAgents"
SUPPORT="$HOME/Library/Application Support/liaozichuli"
LOG_DIR="$HOME/Library/Logs/liaozichuli"
UID_NUM="$(id -u)"

mkdir -p "$AGENTS" "$SUPPORT" "$LOG_DIR"

# 包装脚本放 Library，避免 LaunchAgent 直接执行 Desktop 脚本被 TCC 拦截
cat > "$SUPPORT/serve_backend.sh" <<EOF
#!/bin/bash
set -euo pipefail
ROOT="$ROOT"
cd "\$ROOT"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
exec "\$ROOT/venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port 8000
EOF

cat > "$SUPPORT/serve_frontend.sh" <<EOF
#!/bin/bash
set -euo pipefail
ROOT="$ROOT"
cd "\$ROOT/web"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
exec /opt/homebrew/bin/npm run dev -- --host 0.0.0.0 --port 5173 --strictPort
EOF
chmod +x "$SUPPORT/serve_backend.sh" "$SUPPORT/serve_frontend.sh"

# 先停掉手工起的旧进程，避免端口冲突
for port in 8000 5173; do
  pids=$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
  if [ -n "${pids:-}" ]; then
    echo "释放端口 $port: $pids"
    # shellcheck disable=SC2086
    kill $pids 2>/dev/null || true
    sleep 1
    # shellcheck disable=SC2086
    kill -9 $pids 2>/dev/null || true
  fi
done

for label in com.yangyuxin.liaozichuli.backend com.yangyuxin.liaozichuli.frontend; do
  src="$ROOT/scripts/launchd/${label}.plist"
  dst="$AGENTS/${label}.plist"
  # plist 里路径已写死到 Application Support；保持与仓库模板一致
  cp "$src" "$dst"
  launchctl bootout "gui/${UID_NUM}/${label}" 2>/dev/null || true
  launchctl bootstrap "gui/${UID_NUM}" "$dst"
  launchctl enable "gui/${UID_NUM}/${label}" 2>/dev/null || true
  launchctl kickstart -k "gui/${UID_NUM}/${label}"
  echo "已加载 $label"
done

sleep 3
LAN_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)
echo "--- 探测 ---"
curl -sS -m 5 http://127.0.0.1:8000/api/health || echo "backend 尚在启动…"
echo
curl -sS -m 5 -o /dev/null -w "vite:%{http_code}\n" http://127.0.0.1:5173/ || echo "frontend 尚在启动…"
echo
echo "登录 mac 后会自动起；崩溃会自动重启。"
echo "本机打开: http://127.0.0.1:5173/"
if [ -n "${LAN_IP:-}" ]; then
  echo "局域网打开: http://${LAN_IP}:5173/"
fi
echo "日志: $LOG_DIR/"
echo "卸载: $ROOT/scripts/uninstall_autostart.sh"
