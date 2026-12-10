#!/usr/bin/env bash
# Resolve micro-refactor install root and target iOS project root (-p / KO_AST_PROJECT_ROOT).
#
# PROJECT_ROOT = -p 指定的工程根（Flutter 常为 …/ios，原生可为 …/Keeper 工程根）。
# 不写死 Runner/：Core、壳入口、pbxproj、workspace 均在 PROJECT_ROOT 下发现。
#
# Priority:
#   1. KO_AST_PROJECT_ROOT environment variable
#   2. micro_paths_init "$1" explicit argument (-p)
#   3. parent of MICRO_REFACTOR_ROOT (when embedded as ios/script-micro-refactor)

micro_paths_init() {
  local lib_dir
  lib_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  MICRO_REFACTOR_ROOT="$(cd "$lib_dir/.." && pwd)"

  local explicit="${1:-}"
  if [[ -n "$explicit" ]]; then
    PROJECT_ROOT="$(cd "$explicit" && pwd)"
  elif [[ -n "${KO_AST_PROJECT_ROOT:-}" ]]; then
    PROJECT_ROOT="$(cd "$KO_AST_PROJECT_ROOT" && pwd)"
  else
    PROJECT_ROOT="$(cd "$MICRO_REFACTOR_ROOT/.." && pwd)"
  fi

  REPO_ROOT="$(cd "$PROJECT_ROOT/.." && pwd)"
  KO_AST="${MICRO_REFACTOR_ROOT}/packages/KoAst"

  RUNNER_CORE="$(micro_discover_runner_core)"
  if [[ -n "$RUNNER_CORE" && -d "$RUNNER_CORE" ]]; then
    RUNNER_SRC="$(dirname "$RUNNER_CORE")"
  else
    RUNNER_CORE=""
    # 无 Core 时直接以 -p 路径作为源码根
    RUNNER_SRC="$PROJECT_ROOT"
  fi

  # Core 外含 ko_loginRootViewController( 的壳文件（不写死 AppDelegate.swift）
  APP_ENTRY_FILES=()
  while IFS= read -r _entry; do
    [[ -n "$_entry" ]] && APP_ENTRY_FILES+=("$_entry")
  done < <(micro_discover_login_root_callers)
  if ((${#APP_ENTRY_FILES[@]} > 0)); then
    APP_DELEGATE="${APP_ENTRY_FILES[0]}"
  else
    APP_DELEGATE=""
  fi

  PBXPROJ="$(micro_discover_pbxproj)"
  RUNNER_WORKSPACE="$(micro_discover_workspace)"
  VAR_DIR="${MICRO_REFACTOR_ROOT}/var"
  export KO_AST_PROJECT_ROOT="$PROJECT_ROOT"
}

# 在 -p 根下找含 Ko*.swift 最多的 **/Core；不限 Runner/。
micro_discover_runner_core() {
  local best="" best_count=0 core count
  while IFS= read -r core; do
    [[ -d "$core" ]] || continue
    case "$core" in
      */Pods/*|*/DerivedData/*|*/.build/*|*/Carthage/*|*/Flutter/*) continue ;;
      */ref_*/*) continue ;;
    esac
    count="$(find "$core" -maxdepth 1 -type f -name 'Ko*.swift' 2>/dev/null | wc -l | tr -d ' ')"
    if [[ "$count" -gt 0 && "$count" -gt "$best_count" ]]; then
      best="$core"
      best_count="$count"
    fi
  done < <(find "$PROJECT_ROOT" -type d -name Core 2>/dev/null)

  if [[ -n "$best" ]]; then
    printf '%s\n' "$best"
    return 0
  fi
  # 兼容旧 Flutter 布局回退（仅当目录存在）
  if [[ -d "$PROJECT_ROOT/Runner/src/Core" ]]; then
    printf '%s\n' "$PROJECT_ROOT/Runner/src/Core"
    return 0
  fi
  if [[ -d "$PROJECT_ROOT/src/Core" ]]; then
    printf '%s\n' "$PROJECT_ROOT/src/Core"
    return 0
  fi
  printf '%s\n' ""
}

micro_discover_pbxproj() {
  local p
  while IFS= read -r p; do
    [[ -f "$p" ]] || continue
    case "$p" in
      */Pods/*) continue ;;
    esac
    printf '%s\n' "$p"
    return 0
  done < <(find "$PROJECT_ROOT" -maxdepth 3 -type f -path '*.xcodeproj/project.pbxproj' 2>/dev/null | sort)
  # 常见名兜底（可能尚不存在）
  for p in \
    "$PROJECT_ROOT/Runner.xcodeproj/project.pbxproj" \
    "$PROJECT_ROOT/App.xcodeproj/project.pbxproj"
  do
    [[ -f "$p" ]] && { printf '%s\n' "$p"; return 0; }
  done
  printf '%s\n' ""
}

micro_discover_workspace() {
  local ws
  for ws in "$PROJECT_ROOT"/*.xcworkspace; do
    [[ -d "$ws" ]] || continue
    case "$ws" in
      *.xcodeproj/project.xcworkspace) continue ;;
    esac
    printf '%s\n' "$ws"
    return 0
  done
  printf '%s\n' ""
}

# Core 外调用 ko_loginRootViewController( 的 Swift（壳入口，不限 AppDelegate）
# bash 3.2 + set -u：用下标遍历，避免空数组 unbound
micro_discover_login_root_callers() {
  local -a found=()
  local f core="${RUNNER_CORE:-}"
  while IFS= read -r f; do
    [[ -z "$f" || ! -f "$f" ]] && continue
    if [[ -n "$core" ]]; then
      case "$f" in
        "$core"|"$core"/*) continue ;;
      esac
    fi
    case "$f" in
      */Pods/*|*/DerivedData/*|*/.build/*|*/Flutter/*|*/ref_*/*) continue ;;
    esac
    if grep -qF 'ko_loginRootViewController(' "$f" 2>/dev/null \
      && ! grep -qF 'func ko_loginRootViewController' "$f" 2>/dev/null
    then
      found+=("$f")
    fi
  done < <(find "$PROJECT_ROOT" -type f -name '*.swift' 2>/dev/null)

  local -a unique=()
  local i j n m c seen
  n=${#found[@]}
  for ((i = 0; i < n; i++)); do
    c="${found[i]}"
    seen=0
    m=${#unique[@]}
    for ((j = 0; j < m; j++)); do
      if [[ "${unique[j]}" == "$c" ]]; then
        seen=1
        break
      fi
    done
    if [[ $seen -eq 0 ]]; then
      unique+=("$c")
    fi
  done
  m=${#unique[@]}
  for ((i = 0; i < m; i++)); do
    printf '%s\n' "${unique[i]}"
  done
}

micro_restore_runner() {
  local -a restore_paths=()
  [[ -n "${RUNNER_SRC:-}" && -e "$RUNNER_SRC" ]] && restore_paths+=("$RUNNER_SRC")
  [[ -n "${PBXPROJ:-}" && -e "$PBXPROJ" ]] && restore_paths+=("$PBXPROJ")
  local i n e
  n=${#APP_ENTRY_FILES[@]}
  if ((n > 0)); then
    for ((i = 0; i < n; i++)); do
      e="${APP_ENTRY_FILES[i]}"
      [[ -n "$e" && -e "$e" ]] && restore_paths+=("$e")
    done
  elif [[ -n "${APP_DELEGATE:-}" && -e "$APP_DELEGATE" ]]; then
    restore_paths+=("$APP_DELEGATE")
  fi
  if ((${#restore_paths[@]} > 0)); then
    git -C "$REPO_ROOT" restore --source=HEAD --staged --worktree \
      "${restore_paths[@]}" 2>/dev/null || true
  fi
  if [[ -n "${RUNNER_CORE:-}" && -d "$RUNNER_CORE" ]]; then
    find "$RUNNER_CORE" -name 'KoR*.swift' -delete 2>/dev/null || true
  fi
}

micro_restore_core_only() {
  local -a restore_paths=()
  [[ -n "${RUNNER_CORE:-}" && -e "$RUNNER_CORE" ]] && restore_paths+=("$RUNNER_CORE")
  local i n e
  n=${#APP_ENTRY_FILES[@]}
  if ((n > 0)); then
    for ((i = 0; i < n; i++)); do
      e="${APP_ENTRY_FILES[i]}"
      [[ -n "$e" && -e "$e" ]] && restore_paths+=("$e")
    done
  elif [[ -n "${APP_DELEGATE:-}" && -e "$APP_DELEGATE" ]]; then
    restore_paths+=("$APP_DELEGATE")
  fi
  if ((${#restore_paths[@]} > 0)); then
    git -C "$REPO_ROOT" restore --source=HEAD --worktree \
      "${restore_paths[@]}" 2>/dev/null || true
  fi
}

micro_build_runner() {
  local log="${1:-}"
  local extra_dest=("${@:2}")
  local dest=( -destination 'platform=iOS Simulator,name=iPhone 16' )
  if ((${#extra_dest[@]} > 0)); then
    dest=( "${extra_dest[@]}" )
  fi
  local workspace="${RUNNER_WORKSPACE:-}"
  local scheme="Runner"
  # 无 Runner workspace 时用发现到的 workspace；scheme 取同名或首个
  if [[ -z "$workspace" || ! -d "$workspace" ]]; then
    echo "micro_build_runner: no xcworkspace under PROJECT_ROOT=$PROJECT_ROOT" >&2
    return 1
  fi
  local base
  base="$(basename "$workspace" .xcworkspace)"
  [[ -n "$base" ]] && scheme="$base"
  if [[ -n "$log" ]]; then
    xcodebuild \
      -workspace "$workspace" \
      -scheme "$scheme" \
      "${dest[@]}" \
      CODE_SIGNING_ALLOWED=NO \
      build >"$log" 2>&1
  else
    xcodebuild \
      -workspace "$workspace" \
      -scheme "$scheme" \
      "${dest[@]}" \
      CODE_SIGNING_ALLOWED=NO \
      build
  fi
}
