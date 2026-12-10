#!/usr/bin/env bash
# Shared Cursor Agent CLI helpers for script-micro-refactor.

agent_require() {
  command -v agent >/dev/null 2>&1 || {
    echo "error: 未找到 Cursor Agent CLI（agent），请安装并 agent login" >&2
    exit 127
  }
}

agent_ensure_logged_in() {
  agent_require
  if agent whoami >/dev/null 2>&1; then
    echo "Cursor Agent: $(agent whoami 2>/dev/null || echo logged-in)"
    return 0
  fi
  echo "error: 请先运行 agent login" >&2
  exit 1
}

agent_collect_errors() {
  local raw="${1:?}"
  {
    echo "=== compiler / pipeline errors (max 80, unique) ==="
    grep -E 'error:|fatal error:|ko-ast error:|FAIL pipeline|sync-calls:' "$raw" 2>/dev/null \
      | sort -u | head -80 || true
  }
}

agent_run() {
  local workspace="${1:?}"
  local prompt_file="${2:?}"
  local agent_log="${3:?}"
  local model="${4:-${KO_AST_CURSOR_MODEL:-auto}}"
  local prompt_text
  prompt_text="$(<"$prompt_file")"

  mkdir -p "$(dirname "$agent_log")"
  set +e
  if command -v stdbuf >/dev/null 2>&1; then
    stdbuf -oL -eL agent --print --trust --force \
      --workspace "$workspace" \
      --model "$model" \
      "$prompt_text" 2>&1 | tee "$agent_log"
  else
    agent --print --trust --force \
      --workspace "$workspace" \
      --model "$model" \
      "$prompt_text" 2>&1 | tee "$agent_log"
  fi
  local status=${PIPESTATUS[0]}
  set -e
  return "$status"
}

errors_only_in_kor() {
  local raw="$1"
  local err kor
  err="$(grep -E 'error:' "$raw" 2>/dev/null | grep -c 'Runner/src/Core/' || true)"
  kor="$(grep -E 'error:.*KoR|Runner/src/Core/KoR' "$raw" 2>/dev/null | wc -l | tr -d ' ')"
  [[ "$err" -gt 0 && "$kor" -ge "$(( err * 8 / 10 ))" ]]
}
