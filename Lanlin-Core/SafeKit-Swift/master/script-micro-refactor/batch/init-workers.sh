#!/usr/bin/env bash
# 从指定源工程拷贝并发 worker 到 batch/project/swift10 | swift11 | default。
#
# 用法:
#   bash batch/init-workers.sh swift10 --repo /path/to/CodeBase-Web-Eva-Swift-4
#   SEED_PROFILE_SWIFT10_REPO=/path/to/project bash batch/init-workers.sh swift10
#   bash batch/init-workers.sh swift10 --force   # 已存在也重新拷贝
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# shellcheck source=../lib/seed-profiles.sh
source "$MICRO_ROOT/lib/seed-profiles.sh"

FORCE=0
REPO_OVERRIDE=""
PROFILES=()

usage() {
  cat <<'EOF'
usage: init-workers.sh [swift10|swift11|default] [options]

options:
  --repo PATH    源工程 git 根目录（也可用 SEED_PROFILE_*_REPO / SEED_PROFILE_DEFAULT_REPO）
  --force        已存在的 worker 也重新拷贝
  -h, --help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h | --help)
      usage
      exit 0
      ;;
    --force)
      FORCE=1
      shift
      ;;
    --repo)
      REPO_OVERRIDE="${2:?}"
      shift 2
      ;;
    swift10 | 1.0 | swift11 | 1.1 | default | swift13 | 1.3)
      PROFILES+=("$(seed_profile_normalize "$1")")
      shift
      ;;
    *)
      echo "unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ((${#PROFILES[@]} == 0)); then
  PROFILES=(swift10 swift11)
fi

resolve_src_repo() {
  local profile="$1"
  local src=""
  if [[ -n "$REPO_OVERRIDE" ]]; then
    src="$REPO_OVERRIDE"
  else
    src="$(seed_profile_src_repo "$profile")"
  fi
  if [[ -z "$src" ]]; then
    seed_profile_workers_missing_message "$MICRO_ROOT" "$profile" >&2
    exit 2
  fi
  if [[ ! -d "$src/.git" ]]; then
    echo "missing source repo: $src" >&2
    exit 2
  fi
  printf '%s\n' "$src"
}

init_profile() {
  local profile="$1"
  local src workers batch_dir w dest

  src="$(resolve_src_repo "$profile")"
  workers="$(seed_profile_default_workers "$profile")"
  batch_dir="$(seed_profile_ensure_batch_dir "$MICRO_ROOT" "$profile")"

  echo "=== init $profile: $workers workers → $batch_dir ==="
  echo "  src: $src"

  for w in $(seq 0 $((workers - 1))); do
    dest="$batch_dir/worker-$w"
    if [[ -d "$dest/.git" && "$FORCE" -eq 0 ]]; then
      echo "  skip worker-$w (exists)"
      continue
    fi
    if [[ -d "$dest" ]]; then
      echo "  remove worker-$w"
      rm -rf "$dest"
    fi
    echo "  copy worker-$w ..."
    cp -a "$src" "$dest"
    echo "  done worker-$w"
  done
}

for profile in "${PROFILES[@]}"; do
  init_profile "$profile"
done

echo "=== worker init complete ==="
