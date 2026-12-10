#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# func-wrapper 多 seed：每个 seed 前必须 restore → regroup restructure → func-wrapper → 静态检查（可选 xcodebuild）
#
# 用法:
#   ./scripts/batch/func-wrapper-seeds.sh           # seed 1..20
#   ./scripts/batch/func-wrapper-seeds.sh 1 20
#   BUILD=1 ./scripts/batch/func-wrapper-seeds.sh 1 10

SEED_MIN="${1:-1}"
SEED_MAX="${2:-20}"
BUILD="${BUILD:-0}"

restore_runner() {
  micro_restore_runner
}

run_restructure() {
  local seed="$1"
  echo "=== regroup restructure seed=$seed ==="
  ko_ast_run "$KO_AST" transform regroup --phase restructure --seed "$seed"
}

run_func_wrapper() {
  local seed="$1"
  echo "=== func-wrapper seed=$seed ==="
  ko_ast_run "$KO_AST" transform func-wrapper --seed "$seed"
}

# instance 类误用 KoRXXX.ko_*New(；protocol holder 经 ko_ce6_7 调 *New
scan_func_wrapper_issues() {
  python3 - "$RUNNER_CORE" <<'PY'
import re, sys
from pathlib import Path

core = Path(sys.argv[1])
kernel_path = core / "KoKernel.swift"
if not kernel_path.is_file():
    print("missing KoKernel.swift")
    sys.exit(1)

kernel = kernel_path.read_text(encoding="utf-8")
inst = {m.group(2) for m in re.finditer(r"(ko_\w+) = (KoR\w+)\((\w+): self\)", kernel)}
proto = set()
for m in re.finditer(r"var (ko_\w+): (KoR\w+Protocol)\s*(?:!|\?|=)", kernel):
    concrete = m.group(2)[:-len("Protocol")]
    if concrete.startswith("KoR"):
        proto.add(concrete)

holder_to_concrete = {}
for m in re.finditer(r"var (ko_\w+): (KoR\w+)(?:Protocol)?\s*(?:!|\?|=)", kernel):
    t = m.group(2)
    holder_to_concrete[m.group(1)] = t[:-len("Protocol")] if t.endswith("Protocol") else t
for m in re.finditer(r"(ko_\w+) = (KoR\w+)\(", kernel):
    holder_to_concrete[m.group(1)] = m.group(2)

issues = []
type_new = re.compile(r"\b(KoR\w+)\.(ko_\w+New)\(")
proto_new = re.compile(r"KoKernel\.ko_shared\.(ko_\w+)\.(ko_\w+New)\(")
for f in core.glob("*.swift"):
    for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        m = type_new.search(line)
        if m and m.group(1) in inst:
            issues.append(f"{f.name}:{i}: type-call {m.group(0)}")
        m2 = proto_new.search(line)
        if m2 and holder_to_concrete.get(m2.group(1), "") in proto:
            issues.append(f"{f.name}:{i}: proto-new {m2.group(2)}")

if issues:
    for x in issues[:10]:
        print(x)
    print(f"... total {len(issues)} issue(s)")
    sys.exit(1)
PY
}

build_runner() {
  echo "=== xcodebuild Runner ==="
  micro_build_runner "" -destination 'platform=iOS Simulator,name=iPhone 16'
}

passed=()
failed=()

echo "=== func-wrapper batch seeds ${SEED_MIN}..${SEED_MAX} (BUILD=${BUILD}) ==="

for seed in $(seq "$SEED_MIN" "$SEED_MAX"); do
  echo ""
  echo "########## seed=$seed ##########"
  restore_runner
  echo "=== restore OK seed=$seed ==="

  if ! run_restructure "$seed"; then
    failed+=("$seed:restructure")
    echo "FAIL restructure seed=$seed"
    continue
  fi

  if ! run_func_wrapper "$seed"; then
    failed+=("$seed:func-wrapper")
    echo "FAIL func-wrapper seed=$seed"
    continue
  fi

  if ! scan_func_wrapper_issues; then
    failed+=("$seed:static-check")
    echo "FAIL static-check seed=$seed"
    continue
  fi

  if [[ "$BUILD" == "1" ]]; then
    if ! build_runner; then
      failed+=("$seed:build")
      echo "FAIL build seed=$seed"
      continue
    fi
  fi

  passed+=("$seed")
  echo "OK seed=$seed"
done

restore_runner

echo ""
echo "=== 汇总 seeds ${SEED_MIN}..${SEED_MAX} ==="
echo "成功: ${#passed[@]}  失败: ${#failed[@]}"
if ((${#passed[@]} > 0)); then
  echo "passed: ${passed[*]}"
fi
if ((${#failed[@]} > 0)); then
  echo "failed: ${failed[*]}"
  exit 1
fi
exit 0
