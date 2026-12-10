#!/bin/bash
# 安装或更新每天定时查包的 launchd 任务。默认每天 09:00。
#   bash install_schedule.sh          安装，09:00
#   bash install_schedule.sh 9 30     安装，09:30
#   bash install_schedule.sh remove   卸载
set -eu
LABEL="com.androidaccounttool.chabao.daily"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DIR="$(cd "$(dirname "$0")" && pwd)"
DOMAIN="gui/$(id -u)"

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
if [ "${1:-}" = "remove" ]; then
  rm -f "$PLIST"
  echo "已卸载 $LABEL"
  exit 0
fi

HOUR="${1:-9}"
MINUTE="${2:-0}"
LARK_CLI_PATH="$(command -v lark-cli || true)"
if [ -z "$LARK_CLI_PATH" ]; then
  echo "找不到 lark-cli，先在当前终端里装好并登录（lark-cli auth login）再安装定时" >&2
  exit 1
fi
NODE_DIR="$(dirname "$(command -v node)")"
JOB_PATH="$(dirname "$LARK_CLI_PATH"):$NODE_DIR:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
chmod +x "$DIR/run_daily.sh"
mkdir -p "$HOME/Library/LaunchAgents" "$DIR/output"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$DIR/run_daily.sh</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$JOB_PATH</string>
    <key>LARK_CLI</key><string>$LARK_CLI_PATH</string>
  </dict>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key><integer>$HOUR</integer>
    <key>Minute</key><integer>$MINUTE</integer>
  </dict>
  <key>StandardOutPath</key><string>$DIR/output/launchd.stdout.log</string>
  <key>StandardErrorPath</key><string>$DIR/output/launchd.stderr.log</string>
</dict>
</plist>
EOF
launchctl bootstrap "$DOMAIN" "$PLIST"
printf '已安装 %s，每天 %02d:%02d 运行\n' "$LABEL" "$HOUR" "$MINUTE"
echo "立即试跑一次：launchctl kickstart $DOMAIN/$LABEL"
