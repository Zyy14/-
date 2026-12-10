#!/usr/bin/env bash
# Swift 1.0 批量验证（6 worker，batch/project/swift10/）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# shellcheck source=../lib/seed-profiles.sh
source "$MICRO_ROOT/lib/seed-profiles.sh"

if ! seed_profile_workers_ready "$MICRO_ROOT" swift10; then
  seed_profile_workers_missing_message "$MICRO_ROOT" swift10 >&2
  exit 2
fi

exec bash "$SCRIPT_DIR/validate.sh" --profile swift10 "$@"
