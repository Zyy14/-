#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# shellcheck source=../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
# shellcheck source=../lib/swift-format-lib.sh
source "$MICRO_ROOT/lib/swift-format-lib.sh"
micro_paths_init "$@"

echo "=== ko-ast fix-string-quotes (split embedded \\\" literals) ==="
ko_ast_run "$KO_AST" transform fix-string-quotes

echo ""
echo "=== ko-ast fix-spacing (optional ?[ / else 修补) ==="
ko_ast_run "$KO_AST" transform fix-spacing

echo ""
echo "=== swift-format (Xcode) ==="
ko_swift_format_runner
