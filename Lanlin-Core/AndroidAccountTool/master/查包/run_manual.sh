#!/bin/bash
# 手动查包入口：查 input/window_names.csv 里的窗口（不读飞书表），结果写本地台帐。
# 用法：bash run_manual.sh            查清单里今天还没查过的窗口
#       bash run_manual.sh --notify   查完把结果卡片发到群里
#       bash run_manual.sh --limit 1  只查第一个，测试用
set -u
cd "$(dirname "$0")" || exit 1
PY="../.venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "找不到项目环境 $PY，请先在仓库根目录建好 .venv" >&2
  exit 1
fi
exec /usr/bin/caffeinate -i "$PY" batch_white_package.py --trigger 手动 "$@"
