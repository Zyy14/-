#!/usr/bin/env bash
# 重跑历史上「闭包 arity / wrap 缺参」类失败的 seed，对比修复后是否仍出现同类错误。
set +euo pipefail

PROJECT_ROOT="${1:-/Users/apple/Work/CodeBase-Web-Eva-Swift-3/ios}"
MICRO_ROOT="${2:-/Users/apple/Work/SafeKit-Swift/script-micro-refactor}"
OUT_DIR="${3:-/Users/apple/Work/SafeKit-Swift/ai-refactor/logs/gate-verify-same-type-1.0}"

# 1.0 gate-100seed 中首条 error 为 closure type 的 seed（36）
CLOSURE_SEEDS=(1 8 9 11 13 14 15 19 24 26 31 33 35 36 37 39 40 43 51 57 59 62 65 67 68 78 80 83 85 87 92 93 94 95 96 98)
# wrap 缺参类（历史仅 seed 5 在完整 log 中出现）
WRAP_SEEDS=(5)

REPO="$(cd "$PROJECT_ROOT/.." && pwd)"
KO_AST="$MICRO_ROOT/packages/KoAst"
TRANSFORM="$MICRO_ROOT/scripts/transform-all.py"

mkdir -p "$OUT_DIR"
TSV="$OUT_DIR/results.tsv"
printf 'seed\texit\tstatus\tclosure_err\twrap_missing_err\tother_err\thint\n' >"$TSV"

export KO_AST_PROJECT_ROOT="$PROJECT_ROOT"
export KO_AST_FORCE_BUILD=1

(cd "$KO_AST" && swift build -c release -q) || exit 1

pass=0
fail=0
closure_still=0
wrap_still=0

all_seeds=("${CLOSURE_SEEDS[@]}" "${WRAP_SEEDS[@]}")
seen=""
for s in "${all_seeds[@]}"; do
  [[ " $seen " == *" $s "* ]] && continue
  seen="$seen $s"

  echo "===== seed $s $(date +%H:%M:%S) =====" | tee -a "$OUT_DIR/sweep.log"
  git -C "$REPO" restore --source=HEAD --worktree \
    "$PROJECT_ROOT/Runner/src" \
    "$PROJECT_ROOT/Runner/AppDelegate.swift" \
    "$PROJECT_ROOT/Runner.xcodeproj/project.pbxproj" 2>/dev/null
  find "$PROJECT_ROOT/Runner/src/Core" -name 'KoR*.swift' -delete 2>/dev/null

  BUILD_LOG="$OUT_DIR/seed-${s}-build.log"
  PIPE_LOG="$OUT_DIR/seed-${s}-pipe.log"

  python3 "$TRANSFORM" --project-root "$PROJECT_ROOT" --seed "$s" >"$PIPE_LOG" 2>&1
  pipe_rc=$?
  if [[ $pipe_rc -ne 0 ]]; then
    printf '%s\t%d\tPIPE_FAIL\t0\t0\t0\ttransform exit %d\n' "$s" "$pipe_rc" "$pipe_rc" >>"$TSV"
    fail=$((fail + 1))
    continue
  fi

  (cd "$PROJECT_ROOT" && xcodebuild -workspace Runner.xcworkspace -scheme Runner \
    -destination 'platform=iOS Simulator,name=iPhone 16' CODE_SIGNING_ALLOWED=NO build \
    >"$BUILD_LOG" 2>&1)
  build_rc=$?

  if [[ $build_rc -eq 0 ]]; then
    printf '%s\t0\tPASS\t0\t0\t0\t\n' "$s" >>"$TSV"
    pass=$((pass + 1))
    continue
  fi

  c_err=$(rg -c "closure type.*expects" "$BUILD_LOG" 2>/dev/null || echo 0)
  w_err=$(rg -c "missing arguments for parameters|missing argument for parameter" "$BUILD_LOG" 2>/dev/null || echo 0)
  o_err=$(rg -c "error:" "$BUILD_LOG" 2>/dev/null || echo 0)
  o_err=$((o_err - c_err - w_err))
  [[ $o_err -lt 0 ]] && o_err=0

  hint=$(rg "error:" "$BUILD_LOG" | head -1 | tr '\t' ' ' | cut -c1-200)
  printf '%s\t%d\tBUILD_FAIL\t%s\t%s\t%s\t%s\n' "$s" "$build_rc" "$c_err" "$w_err" "$o_err" "$hint" >>"$TSV"
  fail=$((fail + 1))
  [[ $c_err -gt 0 ]] && closure_still=$((closure_still + 1))
  [[ $w_err -gt 0 ]] && wrap_still=$((wrap_still + 1))
done

{
  echo "gate-verify-same-type 1.0"
  echo "  seeds: ${#all_seeds[@]} unique ($((${#CLOSURE_SEEDS[@]})) closure-historical + $((${#WRAP_SEEDS[@]})) wrap-historical)"
  echo "  pass: $pass"
  echo "  fail: $fail"
  echo "  still_closure_type: $closure_still"
  echo "  still_wrap_missing: $wrap_still"
  echo "  finished: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} | tee "$OUT_DIR/summary.txt"
