#!/usr/bin/env bash
# 重构后行为回归测试 — 独立步骤（不修改 run.py / batch-multi-version.sh）
#
# 在 run.py 流水线（重构 → 审查 → KoAst → xcodebuild）完成后执行。
# 根据重构结果修正 RunnerTests → 跑 xcodebuild test → 失败则 AI 修复（30min）→ 写工程注释。
#
# 用法:
#   ./post-refactor-tests.sh -p /path/to/ios
#   ./post-refactor-tests.sh -p /path/to/ios --baseline-branch A_Stage/1.0
#   ./post-refactor-tests.sh -p /path/to/ios --base-branch A_Stage/1.0
#   ./post-refactor-tests.sh -p /path/to/ios --only-file KoData.swift --phase plan
#   ./post-refactor-tests.sh -p /path/to/ios --phase run --skip-agent
#   ./post-refactor-tests.sh -p /path/to/ios --skip-fix
#   ./post-refactor-tests.sh -p /path/to/ios --dry-run
#
# 环境变量（与 batch / run.py 一致，均可选）:
#   CURSOR_API_KEY    单把 API key
#   API_KEYS          多把 key，逗号分隔（鉴权失败时自动切下一把）
#   API_KEYS_FILE     每行一把（# 起为注释）
#   AGENT_MODEL       默认 auto
#   均未设置时沿用 agent login 登录态
#   IOS_DIR           未传 -p 时作为工程路径
#
set -euo pipefail

TOOL_DIR=$(cd "$(dirname "$0")" && pwd)
IOS_DIR=${IOS_DIR:-}

usage() {
  sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'
  echo ""
  echo "options 透传给 post_refactor_tests.py（-p/--project-root 必填，除非设置 IOS_DIR）"
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

extra=()
has_p=0
for a in "$@"; do
  [[ "$a" == "-p" || "$a" == --project-root* ]] && has_p=1
done
if [[ "$has_p" -eq 0 && -n "$IOS_DIR" ]]; then
  extra=(-p "$IOS_DIR")
fi

exec python3 "$TOOL_DIR/post_refactor_tests.py" "${extra[@]}" "$@"
