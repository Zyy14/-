#!/usr/bin/env bash
# 在独立 Terminal.app 会话中启动 batch-multi-version.sh。
# 勿用 Cursor/IDE Shell 的 `nohup … &`：会话结束会收割进程组，batch/run.py 死掉而 agent 变孤儿。
#
# 用法（环境变量与 batch-multi-version.sh 相同）:
#   GIT_ROOT=… BASE_BRANCH=… BRANCH_TEMPLATE='…/%s' \
#   START_N=1 COUNT=5 API_KEYS_FILE=… \
#   ./scripts/open-batch-in-terminal.sh
#
set -euo pipefail

TOOL_DIR=$(cd "$(dirname "$0")/.." && pwd)
: "${GIT_ROOT:?必须设置 GIT_ROOT}"
: "${BASE_BRANCH:?必须设置 BASE_BRANCH}"
: "${BRANCH_TEMPLATE:?必须设置 BRANCH_TEMPLATE}"

PEER_STATE_KEY="$(printf '%s' "$BRANCH_TEMPLATE" | sed 's/%s/{r}/g' | tr '/:% ' '____')"
STATE_DIR="${STATE_DIR:-$TOOL_DIR/logs/multi-version/${PEER_STATE_KEY}}"
mkdir -p "$STATE_DIR" "$STATE_DIR/run-logs"
LAUNCH="$STATE_DIR/launch_batch.command"
NOHUP_LOG="${NOHUP_LOG:-$STATE_DIR/nohup_batch.log}"

# 把当前相关环境写入 launch 脚本（避免依赖交互 shell）
{
  echo '#!/bin/bash'
  echo "cd $(printf '%q' "$TOOL_DIR") || exit 1"
  echo "export GIT_ROOT=$(printf '%q' "$GIT_ROOT")"
  echo "export BASE_BRANCH=$(printf '%q' "$BASE_BRANCH")"
  echo "export BRANCH_TEMPLATE=$(printf '%q' "$BRANCH_TEMPLATE")"
  [[ -n "${IOS_DIR:-}" ]] && echo "export IOS_DIR=$(printf '%q' "$IOS_DIR")"
  [[ -n "${START_N:-${START_R:-}}" ]] && echo "export START_N=$(printf '%q' "${START_N:-$START_R}")"
  [[ -n "${COUNT:-${VERSIONS:-}}" ]] && echo "export COUNT=$(printf '%q' "${COUNT:-$VERSIONS}")"
  [[ -n "${API_KEYS_FILE:-}" ]] && echo "export API_KEYS_FILE=$(printf '%q' "$API_KEYS_FILE")"
  [[ -n "${API_KEYS:-}" ]] && echo "export API_KEYS=$(printf '%q' "$API_KEYS")"
  [[ -n "${CURSOR_API_KEY:-}" ]] && echo "export CURSOR_API_KEY=$(printf '%q' "$CURSOR_API_KEY")"
  [[ -n "${CONTINUE_ON_FAIL:-}" ]] && echo "export CONTINUE_ON_FAIL=$(printf '%q' "$CONTINUE_ON_FAIL")"
  [[ -n "${AUTO_GATE_FIX:-}" ]] && echo "export AUTO_GATE_FIX=$(printf '%q' "$AUTO_GATE_FIX")"
  [[ -n "${IMMEDIATE_GATE_FIX:-}" ]] && echo "export IMMEDIATE_GATE_FIX=$(printf '%q' "$IMMEDIATE_GATE_FIX")"
  [[ -n "${FORCE:-}" ]] && echo "export FORCE=$(printf '%q' "$FORCE")"
  [[ -n "${SKIP_LOGIN:-}" ]] && echo "export SKIP_LOGIN=$(printf '%q' "$SKIP_LOGIN")"
  [[ -n "${PARALLEL:-}" ]] && echo "export PARALLEL=$(printf '%q' "$PARALLEL")"
  [[ -n "${PEER_MIN_R:-}" ]] && echo "export PEER_MIN_R=$(printf '%q' "$PEER_MIN_R")"
  [[ -n "${METHOD_BY_METHOD:-}" ]] && echo "export METHOD_BY_METHOD=$(printf '%q' "$METHOD_BY_METHOD")"
  [[ -n "${ONLY_FILE:-}" ]] && echo "export ONLY_FILE=$(printf '%q' "$ONLY_FILE")"
  [[ -n "${STATE_DIR:-}" ]] && echo "export STATE_DIR=$(printf '%q' "$STATE_DIR")"
  echo "echo \"[\$(date '+%F %T')] launch from Terminal pid=\$\$\" | tee -a $(printf '%q' "$NOHUP_LOG")"
  echo "exec ./batch-multi-version.sh >> $(printf '%q' "$NOHUP_LOG") 2>&1"
} >"$LAUNCH"
chmod +x "$LAUNCH"

echo "将在 Terminal.app 启动: $LAUNCH"
echo "日志: $NOHUP_LOG"
if [[ "$(uname -s)" == "Darwin" ]]; then
  open -a Terminal "$LAUNCH"
else
  echo "非 macOS：请手动在独立终端执行: $LAUNCH" >&2
  exit 1
fi
