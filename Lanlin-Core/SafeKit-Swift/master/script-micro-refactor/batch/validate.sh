#!/usr/bin/env bash
# Swift 1.0 / 1.1 并发 seed 批量验证。
#
# worker 工程在 batch/project/swift10 | swift11 | default，需先 init-workers。
#
# 用法:
#   bash batch/run-swift10.sh
#   bash batch/run-swift11.sh
#   bash batch/validate.sh --profile swift10
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# shellcheck source=../lib/seed-profiles.sh
source "$MICRO_ROOT/lib/seed-profiles.sh"
# shellcheck source=../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
# shellcheck source=../lib/batch-git-info.sh
source "$MICRO_ROOT/lib/batch-git-info.sh"

PROFILE=""
SEED_FILE=""
WORKERS=""
SKIP_BUILD=0

usage() {
  cat <<'EOF'
usage: validate.sh --profile swift10|swift11|default [options]

options:
  --seed-file FILE    seed 列表；默认 batch/batch_seed_<profile>.txt
  --workers N         并发 worker 数；默认 swift10=6 / swift11=4 / default=8
  --skip-build        只跑流水线，不 xcodebuild
  -h, --help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h | --help)
      usage
      exit 0
      ;;
    --profile)
      PROFILE="${2:?}"
      shift 2
      ;;
    --seed-file)
      SEED_FILE="${2:?}"
      shift 2
      ;;
    --workers)
      WORKERS="${2:?}"
      shift 2
      ;;
    --skip-build)
      SKIP_BUILD=1
      shift
      ;;
    *)
      echo "unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

[[ -n "$PROFILE" ]] || { usage >&2; exit 2; }

PROFILE="$(seed_profile_normalize "$PROFILE")" || {
  echo "invalid --profile: $PROFILE" >&2
  exit 2
}

if ! seed_profile_workers_ready "$MICRO_ROOT" "$PROFILE"; then
  seed_profile_workers_missing_message "$MICRO_ROOT" "$PROFILE" >&2
  exit 2
fi

BATCH_DIR="$(seed_profile_ensure_batch_dir "$MICRO_ROOT" "$PROFILE")"
WORKERS="${WORKERS:-$(seed_profile_default_workers "$PROFILE")}"
SEED_FILE="${SEED_FILE:-$(seed_profile_default_seed_file "$MICRO_ROOT" "$PROFILE")}"
[[ -f "$SEED_FILE" ]] || { echo "missing seed file: $SEED_FILE" >&2; exit 2; }

LOG="$BATCH_DIR/batch.log"
FAIL="$BATCH_DIR/failures.txt"
ISSUES="$BATCH_DIR/issues"

mkdir -p "$BATCH_DIR" "$ISSUES"
: >"$FAIL"
: >"$LOG"
rm -f "$ISSUES"/*.txt 2>/dev/null || true

STOP_FILE="$BATCH_DIR/.stop"
WORKER_PIDS=()
rm -f "$STOP_FILE"

kill_worker_tree() {
  local pid="$1"
  local sig="${2:-TERM}"
  local child
  [[ -n "$pid" ]] || return 0
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    kill_worker_tree "$child" "$sig"
  done
  kill -"$sig" "$pid" 2>/dev/null || true
}

stop_all_workers() {
  local pid sig="${1:-TERM}"
  [[ ${#WORKER_PIDS[@]} -gt 0 ]] || return 0
  echo "" | tee -a "$LOG"
  echo ">>> stopping ${#WORKER_PIDS[@]} worker(s)..." | tee -a "$LOG"
  for pid in "${WORKER_PIDS[@]}"; do
    kill -"$sig" -"$pid" 2>/dev/null || kill_worker_tree "$pid" "$sig"
  done
  if [[ "$sig" == "TERM" ]]; then
    sleep 2
    for pid in "${WORKER_PIDS[@]}"; do
      if kill -0 "$pid" 2>/dev/null; then
        kill -KILL -"$pid" 2>/dev/null || kill_worker_tree "$pid" KILL
      fi
    done
  fi
}

on_batch_interrupt() {
  : >"$STOP_FILE"
  stop_all_workers TERM
  exit 130
}

trap on_batch_interrupt INT TERM

SEEDS=()
while IFS= read -r line || [[ -n "$line" ]]; do
  line="${line%%#*}"
  line="${line#"${line%%[![:space:]]*}"}"
  line="${line%"${line##*[![:space:]]}"}"
  [[ -z "$line" ]] && continue
  SEEDS+=("$line")
done <"$SEED_FILE"

if ((${#SEEDS[@]} == 0)); then
  echo "no seeds in $SEED_FILE" >&2
  exit 2
fi

LABEL="$(seed_profile_label "$PROFILE")"
echo "=== build KoAst release ===" | tee -a "$LOG"
export KO_AST_FORCE_BUILD=1
ko_ast_ensure_release "$MICRO_ROOT/packages/KoAst"
export KO_AST_FORCE_BUILD=0
export KO_AST_SKIP_RELEASE_BUILD=1
echo "  ko-ast: $MICRO_ROOT/packages/KoAst/.build/release/ko-ast" | tee -a "$LOG"
echo "  policy:   worker run.py --skip-ko-ast-rebuild（批首已 build）" | tee -a "$LOG"
echo "" | tee -a "$LOG"

echo "=== $LABEL batch validate $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$LOG"
echo "  profile:  $PROFILE" | tee -a "$LOG"
echo "  project:  $BATCH_DIR" | tee -a "$LOG"
echo "  workers:  $WORKERS" | tee -a "$LOG"
echo "  seeds:    ${#SEEDS[@]} ($SEED_FILE)" | tee -a "$LOG"
echo "  first:    ${SEEDS[0]}" | tee -a "$LOG"
echo "  last:     ${SEEDS[$((${#SEEDS[@]} - 1))]}" | tee -a "$LOG"
echo "  policy:   单 seed 失败不中断，本批全部跑完后汇总" | tee -a "$LOG"
batch_print_git_context "$MICRO_ROOT" "$BATCH_DIR" "$PROFILE" | tee -a "$LOG"
echo "" | tee -a "$LOG"

restore_worker_repo() {
  local repo="$1"
  local ios="$repo/ios"
  [[ -d "$repo/.git" ]] || return 1
  git -C "$repo" reset --hard HEAD >/dev/null 2>&1
  git -C "$repo" clean -fd ios/ >/dev/null 2>&1
  if [[ -d "$ios/Runner" ]]; then
    find "$ios/Runner" -name 'KoR*.swift' -delete 2>/dev/null || true
  fi
}

prepare_workers() {
  local w
  echo "=== prepare $WORKERS workers ===" | tee -a "$LOG"
  for w in $(seq 0 $((WORKERS - 1))); do
    local dest="$BATCH_DIR/worker-$w"
    if [[ ! -d "$dest/.git" ]]; then
      echo "missing worker-$w in $BATCH_DIR" >&2
      seed_profile_workers_missing_message "$MICRO_ROOT" "$PROFILE" >&2
      exit 2
    fi
    echo "  reset worker-$w" | tee -a "$LOG"
    restore_worker_repo "$dest" || true
    : >"$BATCH_DIR/worker-$w.log"
  done
}

record_failure() {
  local seed="$1" worker_id="$2" code="$3" wlog="$4" repo="$5"
  local issue="$ISSUES/${seed}.txt"
  {
    echo "profile=$PROFILE"
    echo "seed=$seed"
    echo "worker=$worker_id"
    echo "exit_code=$code"
    echo "time_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "repo=$repo"
    echo "worker_log=$wlog"
    echo ""
    if [[ "$code" -eq 2 ]]; then
      echo "phase=pipeline"
    elif [[ "$code" -eq 3 ]]; then
      echo "phase=build"
    else
      echo "phase=unknown"
    fi
    echo ""
    echo "=== error lines ==="
    grep -E ': error:|\\*\\* BUILD FAILED \\*\\*|FAIL pipeline|FAIL build|✗ 失败|ko-ast error:' "$wlog" 2>/dev/null \
      | tail -80 || true
    echo ""
    echo "=== seed log section ==="
    awk -v s="$seed" '
      BEGIN { keep=0; block="" }
      /^########/ {
        if (keep) { exit }
        if ($0 ~ "seed=" s) { keep=1 }
        next
      }
      keep { block = block $0 "\n" }
      END { print block }
    ' "$wlog" | tail -120
  } >"$issue"
}

run_seed() {
  local worker_id="$1" seed="$2"
  if [[ -f "$STOP_FILE" ]]; then
    return 130
  fi
  local repo="$BATCH_DIR/worker-$worker_id"
  local ios="$repo/ios"
  local wlog="$BATCH_DIR/worker-$worker_id.log"
  local derived="$BATCH_DIR/DerivedData-worker-$worker_id"
  local t0 dt code pipeline_code build_code

  t0=$(date +%s)
  pipeline_code=0
  build_code=0

  {
    echo ""
    echo "######## worker-$worker_id seed=$seed ########"
    echo "=== restore ==="
    restore_worker_repo "$repo"
    local kor_count
    kor_count="$(find "$ios/Runner" -name "KoR*.swift" 2>/dev/null | wc -l | awk "{print \$1}")"
    echo "restore ok: KoR*.swift=$kor_count"
    echo "=== run.py pipeline ==="
  } >>"$wlog" 2>&1

  set +e
  KO_AST_PROJECT_ROOT="$ios" python3 "$MICRO_ROOT/run.py" -p "$ios" --seed "$seed" --skip-ko-ast-rebuild >>"$wlog" 2>&1
  pipeline_code=$?
  set -e

  if [[ "$pipeline_code" -ne 0 ]]; then
    echo "FAIL pipeline seed=$seed exit=$pipeline_code" >>"$wlog" 2>&1
    code=2
  elif [[ "$SKIP_BUILD" == "1" ]]; then
    code=0
  else
    echo "=== xcodebuild ===" >>"$wlog" 2>&1
    mkdir -p "$derived"
    set +e
    KO_AST_PROJECT_ROOT="$ios" bash -c "
      set -euo pipefail
      source \"$MICRO_ROOT/lib/paths.sh\"
      micro_paths_init \"\$KO_AST_PROJECT_ROOT\"
      xcodebuild \\
        -workspace \"\$RUNNER_WORKSPACE\" \\
        -scheme Runner \\
        -destination 'generic/platform=iOS Simulator' \\
        -quiet \\
        CODE_SIGNING_ALLOWED=NO \\
        COMPILER_INDEX_STORE_ENABLE=NO \\
        SWIFT_EMIT_LOC_STRINGS=NO \\
        -derivedDataPath \"$derived\" \\
        ARCHS=arm64 ONLY_ACTIVE_ARCH=YES \\
        build
    " >>"$wlog" 2>&1
    build_code=$?
    set -e
    if [[ "$build_code" -ne 0 ]]; then
      echo "FAIL build seed=$seed exit=$build_code" >>"$wlog" 2>&1
      code=3
    else
      code=0
    fi
  fi

  dt=$(( $(date +%s) - t0 ))
  if [[ "$code" -eq 0 ]]; then
    echo ">>> OK worker-$worker_id seed=$seed (${dt}s)" | tee -a "$LOG"
    return 0
  fi

  echo "$seed:worker-$worker_id:$code" >>"$FAIL"
  record_failure "$seed" "$worker_id" "$code" "$wlog" "$repo"
  echo ">>> FAIL worker-$worker_id seed=$seed exit=$code (${dt}s) issue=$ISSUES/${seed}.txt" | tee -a "$LOG"
  return "$code"
}

worker_main() {
  local worker_id="$1"
  shift
  local seed
  for seed in "$@"; do
    if [[ -f "$STOP_FILE" ]]; then
      echo ">>> worker-$worker_id stopped (interrupt)" >>"$BATCH_DIR/worker-$worker_id.log"
      break
    fi
    run_seed "$worker_id" "$seed" || true
  done
}

prepare_workers

declare -a buckets
for w in $(seq 0 $((WORKERS - 1))); do
  buckets[$w]=""
done
i=0
for seed in "${SEEDS[@]}"; do
  w=$(( i % WORKERS ))
  buckets[$w]+=" $seed"
  i=$((i + 1))
done

set -m
WORKER_PIDS=()
for w in $(seq 0 $((WORKERS - 1))); do
  # shellcheck disable=SC2206
  seeds_for_w=(${buckets[$w]})
  if ((${#seeds_for_w[@]} == 0)); then
    continue
  fi
  worker_main "$w" "${seeds_for_w[@]}" &
  WORKER_PIDS+=($!)
done

for pid in "${WORKER_PIDS[@]}"; do
  wait "$pid" 2>/dev/null || true
done
trap - INT TERM

echo "" | tee -a "$LOG"
echo "=== 汇总 $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$LOG"
ok=$(grep -c ">>> OK" "$LOG" || true)
fails=$(grep -c ">>> FAIL" "$LOG" || true)
issue_count=0
if [[ -d "$ISSUES" ]]; then
  issue_count=$(find "$ISSUES" -maxdepth 1 -name "*.txt" 2>/dev/null | wc -l | awk "{print \$1}")
fi
echo "  总数: ${#SEEDS[@]}  成功: $ok  失败: $fails  问题文件: $issue_count" | tee -a "$LOG"
echo "  日志: $LOG" | tee -a "$LOG"
if [[ -s "$FAIL" ]]; then
  echo "  失败列表: $FAIL" | tee -a "$LOG"
  cat "$FAIL" | tee -a "$LOG"
  echo "  详细问题: $ISSUES/" | tee -a "$LOG"
  echo "  >>> 本批 ${#SEEDS[@]} 个 seed 已全部跑完，请统一修复后重跑同一批" | tee -a "$LOG"
  exit 1
fi
exit 0
