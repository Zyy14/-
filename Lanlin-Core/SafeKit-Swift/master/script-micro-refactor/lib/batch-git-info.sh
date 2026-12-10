#!/usr/bin/env bash
# Batch 验证启动时打印本批实际使用的 iOS 工程分支与提交。

batch_print_git_context() {
  local micro_root="$1"
  local batch_dir="$2"
  local worker_repo="$batch_dir/worker-0"
  local branch hash

  if ! git -C "$worker_repo" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    printf '  ios: (not in git) %s\n' "$worker_repo"
    return 0
  fi
  branch="$(git -C "$worker_repo" rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')"
  hash="$(git -C "$worker_repo" rev-parse --short HEAD 2>/dev/null || echo '?')"
  printf '  ios: %s @ %s\n' "$branch" "$hash"
}
