#!/usr/bin/env bash
# 并发 (JOBS>1): 先 restore 主工程 → 为每个 run 建独立 git worktree 副本 → 各副本内 restore+基线，run.py -p 指向副本，互不写同一文件。
# 串行 (JOBS=1): 每轮 restore 主工程 → 重构 → 产出拷到 diversity-runs/。
# 用法:
#   FILE=KoWebSetup.swift ./scripts/batch-diversity-test.sh
#   FILE=KoLoginSetup.swift RUNS=10 JOBS=3 ./scripts/batch-diversity-test.sh
#   START=7 RUNS=10 FILE=KoData.swift ./scripts/batch-diversity-test.sh
set -euo pipefail

FILE=${FILE:-KoData.swift}
STEM="${FILE%.swift}"
START=${START:-1}
RUNS=${RUNS:-10}
JOBS=${JOBS:-3}
CONTINUE_ON_FAIL=${CONTINUE_ON_FAIL:-1}
TOOL_DIR=$(cd "$(dirname "$0")/.." && pwd)
GIT_ROOT=${GIT_ROOT:-/Users/apple/Work/CodeBase-Web-Eva-Swift}
OUT_DIR=${OUT_DIR:-$TOOL_DIR/diversity-runs}
CORE_REL="ios/Runner/src/Core/$FILE"
TARGET="$GIT_ROOT/$CORE_REL"
ORIGINAL=${ORIGINAL:-$OUT_DIR/${STEM}_original.swift}
AGENT_MODEL=${AGENT_MODEL:-auto}
SUPERVISION_MAX_ROUNDS=${SUPERVISION_MAX_ROUNDS:-2}
# fast-diversity 默认 20 分钟总上限 + 5 分钟无输出判定卡住（run.py --fast-diversity 同默认值）
AGENT_TIMEOUT=${AGENT_TIMEOUT:-1200}
AGENT_IDLE_TIMEOUT=${AGENT_IDLE_TIMEOUT:-300}
BRANCH=$(git -C "$GIT_ROOT" rev-parse --abbrev-ref HEAD)
LOG_DIR="$OUT_DIR/logs/$STEM"

# restore_ios_git_clean: 还原到 git HEAD，主工程应保持此状态（并发时不写主仓库）。
# restore_ios_baseline:  在副本/worktree 上 restore 后再覆盖 diversity 基线文件。
restore_ios_git_clean() {
  local repo_root=$1
  echo "[$(date +%H:%M:%S)] restore iOS 工程（git HEAD）→ $repo_root"
  git -C "$repo_root" restore --source=HEAD --staged --worktree \
    ios/Runner/src ios/Runner/AppDelegate.swift ios/Runner.xcodeproj/project.pbxproj
  find "$repo_root/ios/Runner/src" -name 'KoR*.swift' -delete 2>/dev/null || true
  local dirty
  dirty=$(git -C "$repo_root" status --porcelain -- ios/Runner/src ios/Runner/AppDelegate.swift ios/Runner.xcodeproj/project.pbxproj || true)
  if [[ -n "$dirty" ]]; then
    echo "    ⚠ 仍有未提交改动:"
    echo "$dirty" | sed 's/^/      /'
  else
    echo "    ✓ Runner 与 git HEAD 一致（工作区干净）"
  fi
}

restore_ios_baseline() {
  local repo_root=$1
  local core_path="$repo_root/$CORE_REL"
  restore_ios_git_clean "$repo_root"
  cp "$ORIGINAL" "$core_path"
  echo "    ✓ 已覆盖 diversity 基线 → $core_path ($(wc -l <"$core_path") 行)"
}

mkdir -p "$OUT_DIR/worktrees/$STEM" "$LOG_DIR"

if [[ ! -f "$ORIGINAL" ]]; then
  if [[ ! -f "$TARGET" ]]; then
    echo "缺少目标文件: $TARGET"
    exit 1
  fi
  echo "保存基线 → $ORIGINAL"
  cp "$TARGET" "$ORIGINAL"
fi

setup_worktree() {
  local idx=$1
  local wt="$OUT_DIR/worktrees/$STEM/run-$idx"
  if [[ ! -d "$wt" ]]; then
    echo "[$(date +%H:%M:%S)] 创建 worktree 副本 run-$idx @ $BRANCH"
    git -C "$GIT_ROOT" worktree add -f "$wt" "$BRANCH" >/dev/null
  fi
}

restore_worktree() {
  local idx=$1
  local wt="$OUT_DIR/worktrees/$STEM/run-$idx"
  setup_worktree "$idx"
  restore_ios_baseline "$wt"
}

prepare_parallel_worktrees() {
  echo "[$(date +%H:%M:%S)] 并发模式: restore 主工程到 git HEAD（并发 run 只写 worktree 副本）"
  restore_ios_git_clean "$GIT_ROOT"
  echo "[$(date +%H:%M:%S)] 为 run $START..$RUNS 准备独立 worktree 副本（各副本 restore + 覆盖 ${STEM}_original.swift）"
  for i in $(seq "$START" "$RUNS"); do
    restore_worktree "$i"
    echo "[$(date +%H:%M:%S)]   副本就绪 run-$i → $OUT_DIR/worktrees/$STEM/run-$i"
  done
}

run_one_main() {
  local idx=$1
  local out="$OUT_DIR/${STEM}_run$(printf '%02d' "$idx").swift"
  local log="$LOG_DIR/run_$(printf '%02d' "$idx").log"
  local seed=$(( idx * 10007 + RANDOM ))

  if [[ -f "$out" ]] && [[ "${FORCE:-0}" != "1" ]]; then
    echo "[$(date +%H:%M:%S)] skip $STEM run $idx（已有 $out）"
    return 0
  fi

  restore_ios_baseline "$GIT_ROOT"
  echo "[$(date +%H:%M:%S)] $STEM run $idx/$RUNS seed=$seed → $out"
  if python3 "$TOOL_DIR/run.py" \
    -p "$GIT_ROOT/ios" \
    --only-file "$FILE" \
    --fast-diversity \
    --supervision-max-rounds "$SUPERVISION_MAX_ROUNDS" \
    --skip-login \
    --agent-model "$AGENT_MODEL" \
    --agent-timeout "$AGENT_TIMEOUT" \
    --agent-idle-timeout "$AGENT_IDLE_TIMEOUT" \
    --variation-seed "$seed" \
    2>&1 | tee "$log"; then
    cp "$TARGET" "$out"
    echo "[$(date +%H:%M:%S)] ✓ $STEM run $idx 完成 ($(wc -l <"$out") 行)"
  else
    echo "[$(date +%H:%M:%S)] ✗ $STEM run $idx 失败，见 $log"
    if [[ "$CONTINUE_ON_FAIL" == "1" ]]; then
      return 0
    fi
    return 1
  fi
}

run_one_worktree() {
  local idx=$1
  local wt="$OUT_DIR/worktrees/$STEM/run-$idx"
  local out="$OUT_DIR/${STEM}_run$(printf '%02d' "$idx").swift"
  local log="$LOG_DIR/run_$(printf '%02d' "$idx").log"
  local seed=$(( idx * 10007 + RANDOM ))

  if [[ -f "$out" ]] && [[ "${FORCE:-0}" != "1" ]]; then
    echo "[$(date +%H:%M:%S)] skip $STEM run $idx（已有 $out）"
    return 0
  fi

  restore_worktree "$idx"
  echo "[$(date +%H:%M:%S)] $STEM run $idx/$RUNS seed=$seed (worktree) → $out"
  if python3 "$TOOL_DIR/run.py" \
    -p "$wt/ios" \
    --only-file "$FILE" \
    --fast-diversity \
    --supervision-max-rounds "$SUPERVISION_MAX_ROUNDS" \
    --skip-login \
    --agent-model "$AGENT_MODEL" \
    --agent-timeout "$AGENT_TIMEOUT" \
    --agent-idle-timeout "$AGENT_IDLE_TIMEOUT" \
    --variation-seed "$seed" \
    2>&1 | tee "$log"; then
    cp "$wt/$CORE_REL" "$out"
    echo "[$(date +%H:%M:%S)] ✓ $STEM run $idx 完成 ($(wc -l <"$out") 行)"
  else
    echo "[$(date +%H:%M:%S)] ✗ $STEM run $idx 失败，见 $log"
    if [[ "$CONTINUE_ON_FAIL" == "1" ]]; then
      return 0
    fi
    return 1
  fi
}

generate_reports() {
  local compare_dir="$OUT_DIR/compare-by-method-$STEM"
  local combined="$OUT_DIR/${STEM}_methods_compare.swift"
  local common_combined="$OUT_DIR/${STEM}_common_compare.swift"
  local diversity="$OUT_DIR/diversity-report-$STEM.txt"
  local method_div="$OUT_DIR/METHOD_DIVERSITY-$STEM.md"

  echo ""
  echo "==> $STEM 相似度汇总（已有 ${STEM}_run*.swift）"
  local existing=( "$OUT_DIR"/${STEM}_run*.swift )
  if [[ ! -e "${existing[0]}" ]]; then
    echo "    无成功产出，跳过报告"
    return 0
  fi
  python3 "$TOOL_DIR/scripts/compare-refactor-diversity.py" \
    "${existing[@]}" \
    --baseline "$ORIGINAL" \
    --out "$diversity"
  cat "$diversity"

  python3 "$TOOL_DIR/scripts/method-cross-run-report.py" \
    "${existing[@]}" \
    --baseline "$ORIGINAL" \
    --stem "$STEM" \
    --out "$method_div"
  cat "$method_div"

  echo ""
  echo "==> $STEM 同名方法对比文件"
  python3 "$TOOL_DIR/scripts/group-methods-compare.py" \
    "${existing[@]}" \
    --baseline "$ORIGINAL" \
    --combined "$combined" \
    --out-dir "$compare_dir"

  python3 "$TOOL_DIR/scripts/group-methods-compare.py" \
    "${existing[@]}" \
    --baseline "$ORIGINAL" \
    --only-common \
    --combined "$common_combined" \
    --out-dir "$OUT_DIR/compare-common-$STEM"
}

echo "批量多样性测试: FILE=$FILE START=$START RUNS=$RUNS JOBS=$JOBS model=$AGENT_MODEL supervision=$SUPERVISION_MAX_ROUNDS timeout=${AGENT_TIMEOUT}s idle=${AGENT_IDLE_TIMEOUT}s"
echo "输出目录: $OUT_DIR  基线: $ORIGINAL"

if ! agent status --format json 2>/dev/null | grep -q '"isAuthenticated": true'; then
  echo "请先 agent login"
  exit 1
fi

if [[ "$JOBS" -gt 1 ]]; then
  prepare_parallel_worktrees
  export -f run_one_worktree setup_worktree restore_ios_git_clean restore_ios_baseline restore_worktree prepare_parallel_worktrees
  export RUNS START JOBS TOOL_DIR GIT_ROOT OUT_DIR ORIGINAL CORE_REL FILE STEM AGENT_MODEL BRANCH FORCE LOG_DIR TARGET
  export SUPERVISION_MAX_ROUNDS AGENT_TIMEOUT AGENT_IDLE_TIMEOUT CONTINUE_ON_FAIL
  seq "$START" "$RUNS" | xargs -P "$JOBS" -I {} bash -c 'run_one_worktree "$@"' _ {}
else
  for idx in $(seq "$START" "$RUNS"); do
    run_one_main "$idx"
  done
fi

generate_reports

echo ""
echo "[$(date +%H:%M:%S)] 收尾 restore 主 iOS 工程（git HEAD）"
restore_ios_git_clean "$GIT_ROOT"
