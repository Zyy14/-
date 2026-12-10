#!/usr/bin/env bash
# Build and run KoAst release binary.
# Rebuild when binary/stamp missing, KO_AST_FORCE_BUILD=1, or KoAst git fingerprint changed.

ko_ast_build_stamp_path() {
  printf '%s/.build/release/ko-ast.build-id\n' "$1"
}

# HEAD + KoAst 目录相对 HEAD 的 diff + 未跟踪文件内容摘要。
ko_ast_build_fingerprint() {
  local ko_ast_dir="$1"
  local head diff untracked="" file hash
  head=$(git -C "$ko_ast_dir" rev-parse HEAD 2>/dev/null) || return 1
  diff=$(git -C "$ko_ast_dir" diff HEAD -- . 2>/dev/null) || diff=""
  while IFS= read -r file; do
    [[ -z "$file" ]] && continue
    if [[ -f "$ko_ast_dir/$file" ]]; then
      if command -v shasum >/dev/null 2>&1; then
        hash=$(shasum -a 256 "$ko_ast_dir/$file" | awk '{print $1}')
      else
        hash=$(sha256sum "$ko_ast_dir/$file" | awk '{print $1}')
      fi
      untracked+="${file}:${hash};"
    fi
  done < <(git -C "$ko_ast_dir" ls-files -o --exclude-standard -- . 2>/dev/null | LC_ALL=C sort)
  if command -v shasum >/dev/null 2>&1; then
    dirty=$(printf '%s%s' "$diff" "$untracked" | shasum -a 256 | awk '{print $1}' | cut -c1-16)
  else
    dirty=$(printf '%s%s' "$diff" "$untracked" | sha256sum | awk '{print $1}' | cut -c1-16)
  fi
  printf '%s:%s' "$head" "$dirty"
}

ko_ast_write_build_stamp() {
  local ko_ast_dir="$1"
  local fp stamp
  fp=$(ko_ast_build_fingerprint "$ko_ast_dir") || return 0
  stamp=$(ko_ast_build_stamp_path "$ko_ast_dir")
  mkdir -p "$(dirname "$stamp")"
  printf '%s\n' "$fp" >"$stamp"
}

# 非 git 仓库时的回退：比较 Package.swift / Sources 与 binary 的 mtime。
ko_ast_sources_newer_than_binary() {
  local ko_ast_dir="$1"
  local bin="$2"
  if [[ ! -f "$bin" ]]; then
    return 0
  fi
  if [[ "$ko_ast_dir/Package.swift" -nt "$bin" ]]; then
    return 0
  fi
  if [[ -f "$ko_ast_dir/Package.resolved" && "$ko_ast_dir/Package.resolved" -nt "$bin" ]]; then
    return 0
  fi
  if find "$ko_ast_dir/Sources" -type f -newer "$bin" -print -quit 2>/dev/null | grep -q .; then
    return 0
  fi
  return 1
}

ko_ast_fingerprint_rebuild_reason() {
  local ko_ast_dir="$1"
  local current="$2"
  local stamp recorded
  stamp=$(ko_ast_build_stamp_path "$ko_ast_dir")
  recorded=$(cat "$stamp" 2>/dev/null) || {
    printf 'build stamp missing (current fingerprint %s)\n' "$current"
    return 0
  }
  if [[ "$current" != "$recorded" ]]; then
    printf 'git fingerprint changed\nwas: %s\nnow: %s\n' "$recorded" "$current"
    return 0
  fi
  return 1
}

ko_ast_release_build_reason() {
  local ko_ast_dir="$1"
  local bin="$2"
  local current
  if [[ "${KO_AST_FORCE_BUILD:-}" == "1" ]]; then
    printf '%s\n' "KO_AST_FORCE_BUILD=1"
    return 0
  fi
  if [[ ! -x "$bin" ]]; then
    printf '%s\n' "binary missing"
    return 0
  fi
  if current=$(ko_ast_build_fingerprint "$ko_ast_dir"); then
    ko_ast_fingerprint_rebuild_reason "$ko_ast_dir" "$current"
    return $?
  fi
  if ko_ast_sources_newer_than_binary "$ko_ast_dir" "$bin"; then
    printf '%s\n' "sources changed (non-git fallback)"
    return 0
  fi
  return 1
}

ko_ast_needs_release_rebuild() {
  local ko_ast_dir="$1"
  local bin="$2"
  ko_ast_release_build_reason "$ko_ast_dir" "$bin" >/dev/null
}

# Rebuild when binary/stamp missing, KO_AST_FORCE_BUILD=1, or KoAst git fingerprint changed.
# KO_AST_SKIP_RELEASE_BUILD=1: batch worker 模式，只用已 build 好的 binary，禁止并发 rebuild。

ko_ast_ensure_release() {
  local ko_ast_dir="$1"
  local bin="$ko_ast_dir/.build/release/ko-ast"
  if [[ "${KO_AST_FORCE_BUILD:-}" != "1" && "${KO_AST_SKIP_RELEASE_BUILD:-}" == "1" ]]; then
    if [[ ! -x "$bin" ]]; then
      echo "▶ ko-ast release: binary missing (batch worker mode, build once at batch start)" >&2
      return 1
    fi
    echo "▶ ko-ast release: skip rebuild (batch worker mode)" >&2
    echo "  binary: $bin" >&2
    return 0
  fi
  local reason fp
  if ! reason=$(ko_ast_release_build_reason "$ko_ast_dir" "$bin"); then
    fp=$(ko_ast_build_fingerprint "$ko_ast_dir" 2>/dev/null) || fp="mtime-stable"
    echo "▶ ko-ast release: up to date, skip rebuild" >&2
    echo "  binary: $bin" >&2
    echo "  fingerprint: $fp" >&2
    return 0
  fi
  echo "▶ ko-ast release: rebuild required" >&2
  echo "$reason" | sed 's/^/  /' >&2
  echo "  binary: $bin" >&2
  if (cd "$ko_ast_dir" && swift build -c release -q >/dev/null); then
    ko_ast_write_build_stamp "$ko_ast_dir"
    fp=$(ko_ast_build_fingerprint "$ko_ast_dir" 2>/dev/null || true)
    echo "▶ ko-ast release: build ok" >&2
    [[ -n "$fp" ]] && echo "  fingerprint: $fp" >&2
    return 0
  fi
  echo "▶ ko-ast release: build failed" >&2
  return 1
}

ko_ast_bin() {
  local ko_ast_dir="$1"
  ko_ast_ensure_release "$ko_ast_dir"
  printf '%s\n' "$ko_ast_dir/.build/release/ko-ast"
}

ko_ast_run() {
  local ko_ast_dir="$1"
  shift
  local bin
  bin="$(ko_ast_bin "$ko_ast_dir")"
  "$bin" "$@"
}
