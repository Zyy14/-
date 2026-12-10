#!/bin/zsh

set -eu

PROJECT_ROOT="${0:A:h}"
PYTHON_BIN="${DASHBOARD_PYTHON:-${PROJECT_ROOT}/.venv/bin/python}"
DATABASE_PATH="${DASHBOARD_DB:-${PROJECT_ROOT}/local_data/dashboard.sqlite3}"
HOST="${DASHBOARD_HOST:-127.0.0.1}"
PORT="${DASHBOARD_PORT:-8765}"
OPEN_BROWSER="${DASHBOARD_OPEN_BROWSER:-1}"
URL="http://${HOST}:${PORT}/"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  print -u2 "未找到项目 Python 环境：${PYTHON_BIN}"
  print -u2 "请先在项目目录执行：python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'"
  exit 1
fi

cd "${PROJECT_ROOT}"

if [[ "${OPEN_BROWSER}" != "0" ]] && /usr/bin/curl -fsS "${URL}" >/dev/null 2>&1; then
  print "看板已经运行，正在打开 ${URL}"
  /usr/bin/open "${URL}"
  exit 0
fi

if [[ "${OPEN_BROWSER}" != "0" ]]; then
  (
    for _ in {1..80}; do
      if /usr/bin/curl -fsS "${URL}" >/dev/null 2>&1; then
        /usr/bin/open "${URL}"
        exit 0
      fi
      /bin/sleep 0.25
    done
    print -u2 "看板未能在 20 秒内启动，请查看当前终端中的错误。"
  ) &
fi

print "正在启动 Android 账号看板：${URL}"
print "数据库：${DATABASE_PATH}"
print "按 Ctrl+C 停止服务。"

exec "${PYTHON_BIN}" -m android_dashboard serve \
  --db "${DATABASE_PATH}" \
  --host "${HOST}" \
  --port "${PORT}"
