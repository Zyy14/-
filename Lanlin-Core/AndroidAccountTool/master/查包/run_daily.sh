#!/bin/bash
# 定时任务入口：用 lark-cli 从飞书取已提审窗口，批量查包，结果卡片发到群里。
# 查询结果只写本地台帐和 output/，不回写飞书表。
set -u
cd "$(dirname "$0")" || exit 1
mkdir -p output
PY="../.venv/bin/python"
[ -x "$PY" ] || PY="python3"
echo "===== $(date '+%Y-%m-%d %H:%M:%S') 定时查包开始 =====" >> output/launchd.log
/usr/bin/caffeinate -i "$PY" batch_white_package.py --from-feishu --notify --trigger 定时 "$@" >> output/launchd.log 2>&1
code=$?
echo "===== $(date '+%Y-%m-%d %H:%M:%S') 结束，退出码 $code =====" >> output/launchd.log
exit $code
