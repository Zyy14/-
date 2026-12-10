#!/usr/bin/env bash
# 从 base + r2..r16 分支导出 Core 文件，生成同名方法横向对比（original / r2 / … / r16）。
#
# 用法:
#   ./scripts/batch-versions-diversity-compare.sh
#   OUT_DIR=/tmp/vd START_R=2 END_R=16 ./scripts/batch-versions-diversity-compare.sh
#   BRANCH_TEMPLATE='A_Stage/1.%s-ai' START_R=17 END_R=22 FILES=KoDelegateLogic.swift ./scripts/batch-versions-diversity-compare.sh
#   FILES=KoWebLogic.swift ./scripts/batch-versions-diversity-compare.sh
#   SKIP_RS=19 FILES=KoDelegateLogic.swift ./scripts/batch-versions-diversity-compare.sh
#
set -euo pipefail

TOOL_DIR=$(cd "$(dirname "$0")/.." && pwd)
GIT_ROOT=${GIT_ROOT:-/Users/apple/Work/CodeBase-Web-Eva-Swift}
BASE_BRANCH=${BASE_BRANCH:-A_Stage/1.0}
START_R=${START_R:-2}
END_R=${END_R:-16}
BRANCH_TEMPLATE=${BRANCH_TEMPLATE:-'A_Stage/1.%s_r%s'}
BRANCH_LEGACY_TEMPLATE=${BRANCH_LEGACY_TEMPLATE:-}
BRANCH_LEGACY_MAX_R=${BRANCH_LEGACY_MAX_R:-}
OUT_DIR=${OUT_DIR:-$TOOL_DIR/logs/version-diversity-r${START_R}-r${END_R}}
CORE_REL=ios/Runner/src/Core

branch_for_r() {
  local r=$1
  if [[ -n "$BRANCH_LEGACY_TEMPLATE" && -n "$BRANCH_LEGACY_MAX_R" && "$r" -le "$BRANCH_LEGACY_MAX_R" ]]; then
    if [[ "$BRANCH_LEGACY_TEMPLATE" == *'%s_r%s'* ]] || [[ "$BRANCH_LEGACY_TEMPLATE" == *'%s_r%'* ]]; then
      printf "$BRANCH_LEGACY_TEMPLATE" "$r" "$r"
    else
      printf "$BRANCH_LEGACY_TEMPLATE" "$r"
    fi
    return
  fi
  # 支持两种模板：含两个 %s（旧 r2_r2）或一个 %s（新 1.{n}-ai）
  if [[ "$BRANCH_TEMPLATE" == *'%s_r%s'* ]] || [[ "$BRANCH_TEMPLATE" == *'%s_r%'* ]]; then
    printf "$BRANCH_TEMPLATE" "$r" "$r"
  else
    printf "$BRANCH_TEMPLATE" "$r"
  fi
}

should_skip_r() {
  local r=$1
  local skip
  for skip in ${SKIP_RS:-}; do
    [[ "$r" == "$skip" ]] && return 0
  done
  return 1
}

# 默认：core_dir 下全部 *.swift（排除 skip_files）；可用 FILES= 覆盖
if [[ -n "${FILES:-}" ]]; then
  # shellcheck disable=SC2206
  FILE_LIST=($FILES)
else
  # shellcheck disable=SC2207
  FILE_LIST=($(python3 "$TOOL_DIR/scripts/list-refactor-files.py" --git-root "$GIT_ROOT"))
fi

log() { echo "[$(date '+%H:%M:%S')] $*"; }

export_file() {
  local ref=$1
  local rel=$2
  local dest=$3
  git -C "$GIT_ROOT" show "${ref}:${rel}" >"$dest" 2>/dev/null
}

mkdir -p "$OUT_DIR"

log "横向多样性对比 base=$BASE_BRANCH  r${START_R}..r${END_R}"
[[ -n "${BRANCH_LEGACY_TEMPLATE:-}" && -n "${BRANCH_LEGACY_MAX_R:-}" ]] \
  && log "分支: r≤${BRANCH_LEGACY_MAX_R} → ${BRANCH_LEGACY_TEMPLATE}；其余 → ${BRANCH_TEMPLATE}"
[[ -n "${SKIP_RS:-}" ]] && log "跳过 r: ${SKIP_RS}"
log "输出: $OUT_DIR"
log "文件: ${FILE_LIST[*]}"

SUMMARY="$OUT_DIR/SUMMARY.md"
{
  echo "# r${START_R}–r${END_R} 横向多样性对比"
  echo ""
  echo "- base: \`$BASE_BRANCH\`"
  if [[ -n "${BRANCH_LEGACY_TEMPLATE:-}" && -n "${BRANCH_LEGACY_MAX_R:-}" ]]; then
    echo "- 分支: r≤${BRANCH_LEGACY_MAX_R} → \`${BRANCH_LEGACY_TEMPLATE}\`；r>${BRANCH_LEGACY_MAX_R} → \`${BRANCH_TEMPLATE}\`"
  else
    echo "- 分支模板: \`${BRANCH_TEMPLATE}\`"
  fi
  echo "- 工程: \`$GIT_ROOT\`"
  echo "- 生成: $(date '+%Y-%m-%d %H:%M:%S')"
  echo ""
  echo "| 文件 | 方法数 | methods_compare | common_compare | 报告 | 含相似度 |"
  echo "|------|--------|-----------------|----------------|------|----------|"
} >"$SUMMARY"

for FILE in "${FILE_LIST[@]}"; do
  STEM="${FILE%.swift}"
  rel="$CORE_REL/$FILE"
  snap_dir="$OUT_DIR/snapshots/$STEM"
  mkdir -p "$snap_dir"

  log "==> $STEM"

  if ! export_file "$BASE_BRANCH" "$rel" "$snap_dir/original.swift"; then
    log "  ✗ base 无 $FILE，跳过"
    continue
  fi

  local_runs=()
  missing=()
  for r in $(seq "$START_R" "$END_R"); do
    if should_skip_r "$r"; then
      log "  skip r$r (SKIP_RS)"
      continue
    fi
    branch="$(branch_for_r "$r")"
    dest="$snap_dir/r${r}.swift"
    if export_file "$branch" "$rel" "$dest"; then
      local_runs+=("$dest")
    else
      missing+=("r$r")
      rm -f "$dest"
    fi
  done

  # 按 r2, r3, … r16 数字序（避免 r10 排在 r2 前）
  version_runs=()
  for r in $(seq "$START_R" "$END_R"); do
    should_skip_r "$r" && continue
    f="$snap_dir/r${r}.swift"
    [[ -f "$f" ]] && version_runs+=("$f")
  done
  local_runs=("${version_runs[@]}")

  if [[ ${#local_runs[@]} -eq 0 ]]; then
    log "  ✗ 无版本分支文件，跳过"
    continue
  fi
  if [[ ${#missing[@]} -gt 0 ]]; then
    log "  ⚠ 缺失: ${missing[*]}"
  fi

  methods_compare="$OUT_DIR/${STEM}_methods_compare.swift"
  common_compare="$OUT_DIR/${STEM}_common_compare.swift"
  compare_dir="$OUT_DIR/${STEM}/compare-by-method"
  common_dir="$OUT_DIR/${STEM}/compare-common"
  diversity="$OUT_DIR/${STEM}/diversity-report.txt"
  method_div="$OUT_DIR/${STEM}/METHOD_DIVERSITY.md"

  mkdir -p "$OUT_DIR/$STEM"

  python3 "$TOOL_DIR/scripts/compare-refactor-diversity.py" \
    "${local_runs[@]}" \
    --baseline "$snap_dir/original.swift" \
    --out "$diversity" >/dev/null

  python3 "$TOOL_DIR/scripts/method-cross-run-report.py" \
    "${local_runs[@]}" \
    --baseline "$snap_dir/original.swift" \
    --stem "$STEM" \
    --out "$method_div" >/dev/null

  python3 "$TOOL_DIR/scripts/group-methods-compare.py" \
    "${local_runs[@]}" \
    --baseline "$snap_dir/original.swift" \
    --combined "$methods_compare" \
    --out-dir "$compare_dir"

  python3 "$TOOL_DIR/scripts/group-methods-compare.py" \
    "${local_runs[@]}" \
    --baseline "$snap_dir/original.swift" \
    --only-common \
    --combined "$common_compare" \
    --out-dir "$common_dir" >/dev/null

  sim_compare="$OUT_DIR/${STEM}_methods_compare_with_sim.swift"
  sim_dir="$OUT_DIR/${STEM}/compare-with-sim"
  python3 "$TOOL_DIR/scripts/method-compare-with-similarity.py" \
    "${local_runs[@]}" \
    --baseline "$snap_dir/original.swift" \
    --stem "$STEM" \
    --out-dir "$sim_dir" \
    --combined "$sim_compare" >/dev/null

  method_count=$(rg -c "^// ko_" "$methods_compare" 2>/dev/null || echo "?")
  # count method section headers
  method_count=$(grep -c "^// ======" "$methods_compare" 2>/dev/null || echo "?")

  {
    echo "| \`$STEM\` | $method_count | [${STEM}_methods_compare.swift](${STEM}_methods_compare.swift) | [${STEM}_common_compare.swift](${STEM}_common_compare.swift) | [报告](${STEM}/METHOD_DIVERSITY.md) | [含相似度](${STEM}_methods_compare_with_sim.swift) |"
  } >>"$SUMMARY"

  log "  ✓ ${STEM}_methods_compare.swift (${#local_runs[@]} versions)"
done

{
  echo ""
  echo "## 目录结构"
  echo ""
  echo "\`\`\`"
  echo "${OUT_DIR}/"
  echo "  SUMMARY.md"
  echo "  KoXxx_methods_compare.swift    # 全部同名方法：original → r2 → … → r16"
  echo "  KoXxx_common_compare.swift     # 仅各版本都有的方法"
  echo "  KoXxx/compare-by-method/       # 每个方法单独 .swift"
  echo "  KoXxx/METHOD_DIVERSITY.md      # 骨架相似度分级"
  echo "  snapshots/KoXxx/original.swift r2.swift …"
  echo "\`\`\`"
} >>"$SUMMARY"

log "完成 → $OUT_DIR"
log "汇总: $SUMMARY"
