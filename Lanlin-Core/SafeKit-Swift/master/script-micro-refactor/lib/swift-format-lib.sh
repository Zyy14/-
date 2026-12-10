#!/usr/bin/env bash
# Format Swift sources with Xcode's swift-format (xcrun).

ko_swift_format_config() {
  printf '%s\n' "${MICRO_REFACTOR_ROOT}/config/swift-format.json"
}

ko_swift_format_bin() {
  xcrun --find swift-format 2>/dev/null
}

ko_swift_format_require() {
  local bin
  bin="$(ko_swift_format_bin)" || {
    echo "swift-format not found (install Xcode and run: xcode-select -s /Applications/Xcode.app)" >&2
    return 1
  }
  local config
  config="$(ko_swift_format_config)"
  [[ -f "$config" ]] || {
    echo "missing swift-format config: $config" >&2
    return 1
  }
  return 0
}

# Format paths (files or directories). Extra args forwarded to swift-format.
ko_swift_format_paths() {
  ko_swift_format_require || return 1
  local config
  config="$(ko_swift_format_config)"
  xcrun swift-format format \
    --in-place \
    --recursive \
    --parallel \
    --ignore-unparsable-files \
    --configuration "$config" \
    "$@"
}

# 流水线最后一步 format：以 -p（PROJECT_ROOT）为基准，不要求存在 Runner/。
ko_swift_format_runner() {
  if [[ ! -d "${PROJECT_ROOT:-}" ]]; then
    echo "ko_swift_format_runner: missing PROJECT_ROOT (-p)" >&2
    return 1
  fi

  local -a targets=()
  local i n e

  # 优先 format 已发现的业务源码树（Core 上级）；否则直接 format -p 根目录
  if [[ -n "${RUNNER_SRC:-}" && -d "$RUNNER_SRC" ]]; then
    targets+=("$RUNNER_SRC")
  else
    targets+=("$PROJECT_ROOT")
  fi

  # 壳入口可能在源码树外（例如 Flutter：Runner/AppDelegate.swift 不在 Runner/src 下）
  n=${#APP_ENTRY_FILES[@]}
  if ((n > 0)); then
    for ((i = 0; i < n; i++)); do
      e="${APP_ENTRY_FILES[i]}"
      [[ -f "$e" ]] || continue
      # 已在 targets 目录内则不必重复传文件
      case "$e" in
        "${targets[0]}"|"${targets[0]}"/*) continue ;;
      esac
      targets+=("$e")
    done
  fi

  echo "swift-format: $(ko_swift_format_bin)"
  echo "  config: $(ko_swift_format_config)"
  echo "  project (-p): $PROJECT_ROOT"
  echo "  paths: ${targets[*]}"
  ko_swift_format_paths "${targets[@]}"
}
