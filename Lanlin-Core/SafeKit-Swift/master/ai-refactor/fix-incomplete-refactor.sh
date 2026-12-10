#!/usr/bin/env bash
# 补重构：提交① 中 agent 退出码 1 但仍标记完成的文件（未改方法占比 ≥ 阈值）。
# 只跑阶段 1 重构，跳过监督 / KoAst / xcodebuild。
#
# 用法:
#   ./fix-incomplete-refactor.sh scan              # 扫描 r2..r16
#   ./fix-incomplete-refactor.sh fix 15            # 修复 r15 上严重未完成文件
#   ./fix-incomplete-refactor.sh fix 15 16         # 修复 r15 r16
#   THRESHOLD=0.95 ./fix-incomplete-refactor.sh scan
#
set -uo pipefail

TOOL_DIR=$(cd "$(dirname "$0")" && pwd)
GIT_ROOT=${GIT_ROOT:-/Users/apple/Work/CodeBase-Web-Eva-Swift}
IOS_DIR=${IOS_DIR:-$GIT_ROOT/ios}
BASE_BRANCH=${BASE_BRANCH:-A_Stage/1.0}
THRESHOLD=${THRESHOLD:-0.95}
SKIP_LOGIN=${SKIP_LOGIN:-1}
AGENT_MODEL=${AGENT_MODEL:-auto}
LOG_DIR="$TOOL_DIR/logs/incomplete-refactor"
COMMIT_MSG='fix(ios): ai-refactor complete partial ko_ rewrite'

mkdir -p "$LOG_DIR"

branch_for_r() { printf 'A_Stage/1.%s_r%s' "$1" "$1"; }

scan_branch() {
  python3 - "$1" "$THRESHOLD" "$GIT_ROOT" "$BASE_BRANCH" "$TOOL_DIR" <<'PY'
import re, subprocess, sys
from pathlib import Path
tool_dir = Path(sys.argv[5])
sys.path.insert(0, str(tool_dir))
from skill_validate import scan_baseline_method_diversity

r, thresh, git_root, base, _tool = sys.argv[1:6]
git = Path(git_root)
branch = f"A_Stage/1.{r}_r{r}"
core = "ios/Runner/src/Core"

def show(ref, rel):
    p = subprocess.run(["git", "-C", str(git), "show", f"{ref}:{rel}"], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else None

def list_files():
    out = subprocess.run(["git","-C",str(git),"ls-tree","-r","--name-only",branch,core], capture_output=True, text=True, check=True)
    return [Path(p).name for p in out.stdout.splitlines() if p.endswith(".swift") and "KoR" not in p]

base_sha = subprocess.run(["git","-C",str(git),"rev-parse",base], capture_output=True, text=True, check=True).stdout.strip()
bad = []
for fn in sorted(list_files()):
    rel = f"{core}/{fn}"
    cur, bl = show(branch, rel), show(base_sha, rel)
    if not cur or not bl:
        continue
    for v in scan_baseline_method_diversity(cur, bl, fn, max_unchanged_ratio=0.0):
        if v.rule != "unchanged_method_ratio":
            continue
        m = re.search(r"(\d+)%", v.message)
        if m and int(m.group(1)) / 100 >= float(thresh):
            bad.append(fn)
            print(f"  {fn}: {v.message.split('，')[0]}")
            break
if bad:
    print("FILES:" + ",".join(bad))
PY
}

scan_all() {
  echo "扫描 HEAD vs $BASE_BRANCH，未改方法占比 ≥ ${THRESHOLD} …"
  local any=0
  for r in $(seq 2 16); do
    local branch
    branch=$(branch_for_r "$r")
    git -C "$GIT_ROOT" rev-parse --verify "$branch" >/dev/null 2>&1 || continue
    local out files
    out=$(scan_branch "$r" || true)
    files=$(echo "$out" | grep '^FILES:' | sed 's/^FILES://')
    [[ -z "$files" ]] && continue
    any=1
    echo ""
    echo "r$r ($branch): $files"
    echo "$out" | grep -v '^FILES:'
  done
  [[ "$any" == "0" ]] && echo "（无严重未完成文件）"
}

fix_one_file() {
  local r=$1 file=$2 seed=$3
  local log="$LOG_DIR/r${r}_${file%.swift}.log"
  echo "  → refactor $file (seed=$seed) log=$log"
  local -a args=(
    python3 "$TOOL_DIR/run.py"
    -p "$IOS_DIR"
    --only-file "$file"
    --variation-seed "$seed"
    --agent-model "$AGENT_MODEL"
    --refactor-only
    --no-commit
    --skip-supervision-gate
    --skip-refactor-check-gate
    --skip-skill-gate
    --skip-koast-gate
    --skip-build
    --skip-final-review
  )
  [[ "$SKIP_LOGIN" == "1" ]] && args+=(--skip-login)
  set +e
  "${args[@]}" >"$log" 2>&1
  local rc=$?
  set -e
  if [[ "$rc" -ne 0 ]]; then
    echo "    ✗ $file exit=$rc（见 $log）"
    return "$rc"
  fi
  echo "    ✓ $file"
  return 0
}

fix_branch() {
  local r=$1
  local branch files out failed=0
  branch=$(branch_for_r "$r")
  git -C "$GIT_ROOT" rev-parse --verify "$branch" >/dev/null 2>&1 \
    || { echo "skip r$r: 分支不存在"; return 0; }

  out=$(scan_branch "$r")
  files=$(echo "$out" | grep '^FILES:' | sed 's/^FILES://')
  if [[ -z "$files" ]]; then
    echo "skip r$r: 无 ≥${THRESHOLD} 未完成文件"
    return 0
  fi

  echo ""
  echo "========== fix r=$r $branch files=$files =========="
  git -C "$GIT_ROOT" checkout "$branch" \
    || { echo "ERROR: checkout $branch 失败"; return 1; }

  local dirty
  dirty=$(git -C "$GIT_ROOT" status --porcelain -- ios/ 2>/dev/null || true)
  if [[ -n "$dirty" ]]; then
    echo "  提交/清理工作区…"
    git -C "$GIT_ROOT" add ios/Runner/src ios/Runner.xcodeproj/project.pbxproj 2>/dev/null || true
    git -C "$GIT_ROOT" diff --cached --quiet || \
      git -C "$GIT_ROOT" commit -m "chore(ios): wip before incomplete refactor fix"
  fi

  IFS=',' read -r -a file_arr <<<"$files"
  # batch 2 由小到大，大文件放最后
  local -a order=(KoSimpleWebSetup.swift KoLoginSetup.swift KoKernel.swift KoWebLogic.swift KoWebSetup.swift)
  local -a sorted=()
  local f o
  for o in "${order[@]}"; do
    for f in "${file_arr[@]}"; do
      [[ "$f" == "$o" ]] && sorted+=("$f")
    done
  done
  for f in "${file_arr[@]}"; do
    local seen=0
    for o in "${sorted[@]}"; do [[ "$o" == "$f" ]] && seen=1; done
    [[ "$seen" == "0" ]] && sorted+=("$f")
  done
  local seed=$((r * 10007 + RANDOM))
  for f in "${sorted[@]}"; do
    fix_one_file "$r" "$f" "$seed" || failed=$((failed + 1))
    seed=$((seed + 997))
  done

  if [[ "$failed" -gt 0 ]]; then
    echo "  ⚠ r=$r 有 $failed 个文件 refactor 失败，不 commit"
    return 1
  fi

  git -C "$GIT_ROOT" add ios/Runner/src ios/Runner.xcodeproj/project.pbxproj
  if git -C "$GIT_ROOT" diff --cached --quiet; then
    echo "  ⚠ r=$r 无改动，跳过 commit"
    return 0
  fi
  git -C "$GIT_ROOT" commit -m "$COMMIT_MSG"
  echo "  ✓ r=$r commit: $(git -C "$GIT_ROOT" log -1 --oneline)"
  return 0
}

cmd=${1:-scan}
shift || true

case "$cmd" in
  scan)
    scan_all
    ;;
  fix)
    [[ $# -ge 1 ]] || { echo "用法: $0 fix R [R...]"; exit 1; }
    fail=0
    for r in "$@"; do
      fix_branch "$r" || fail=$((fail + 1))
    done
    exit "$fail"
    ;;
  *)
    echo "用法: $0 scan | fix R [R...]"
    exit 1
    ;;
esac
