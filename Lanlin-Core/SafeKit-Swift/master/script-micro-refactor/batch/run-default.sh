#!/usr/bin/env bash
# 默认分阶段批量验证（6 worker，batch/project/default/）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# shellcheck source=../lib/seed-profiles.sh
source "$MICRO_ROOT/lib/seed-profiles.sh"

if ! seed_profile_workers_ready "$MICRO_ROOT" default; then
  seed_profile_workers_missing_message "$MICRO_ROOT" default >&2
  exit 2
fi

exec bash "$SCRIPT_DIR/validate.sh" --profile default "$@"
