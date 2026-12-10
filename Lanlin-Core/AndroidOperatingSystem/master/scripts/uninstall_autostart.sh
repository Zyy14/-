#!/usr/bin/env bash
# 卸载开机自启
set -euo pipefail
AGENTS="$HOME/Library/LaunchAgents"
UID_NUM="$(id -u)"

for label in com.yangyuxin.liaozichuli.backend com.yangyuxin.liaozichuli.frontend; do
  launchctl bootout "gui/${UID_NUM}/${label}" 2>/dev/null || true
  rm -f "$AGENTS/${label}.plist"
  echo "已卸载 $label"
done

echo "已移除开机自启。"
echo "包装脚本仍在: $HOME/Library/Application Support/liaozichuli/ （可手动删）"
echo "若端口仍被占用: lsof -iTCP:8000 -sTCP:LISTEN"
