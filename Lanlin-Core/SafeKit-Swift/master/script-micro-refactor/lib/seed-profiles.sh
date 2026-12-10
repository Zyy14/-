#!/usr/bin/env bash
# 批量验证 profile：swift10 / swift11 / default（分阶段 100 seed 主路径）。

seed_profile_normalize() {
  case "$1" in
    swift10 | 1.0 | 10 | v10) printf '%s\n' swift10 ;;
    swift11 | 1.1 | 11 | v11) printf '%s\n' swift11 ;;
    default | swift13 | 1.3 | 13 | v13) printf '%s\n' default ;;
    *) return 1 ;;
  esac
}

seed_profile_src_repo() {
  local profile
  profile="$(seed_profile_normalize "$1")" || return 1
  case "$profile" in
    swift10) printf '%s\n' "${SEED_PROFILE_SWIFT10_REPO:-/Users/apple/Work/CodeBase-Web-Pro-Swift}" ;;
    swift11) printf '%s\n' "${SEED_PROFILE_SWIFT11_REPO:-/Users/apple/Work/CodeBase-Web-Pro-Swift-2}" ;;
    default) printf '%s\n' "${SEED_PROFILE_DEFAULT_REPO:-${SEED_PROFILE_SWIFT13_REPO:-/Users/apple/Work/CodeBase-Web-Pro-Swift-3}}" ;;
  esac
}

seed_profile_label() {
  local profile
  profile="$(seed_profile_normalize "$1")" || return 1
  case "$profile" in
    swift10) printf '%s\n' "Swift 1.0" ;;
    swift11) printf '%s\n' "Swift 1.1" ;;
    default) printf '%s\n' "Default batch" ;;
  esac
}

seed_profile_list() {
  printf '%s\n' swift10 swift11 default
}

# worker 工程与运行数据：batch/project/<profile>（git 忽略）
seed_profile_batch_dir_name() {
  seed_profile_normalize "$1"
}

seed_profile_batch_dir() {
  local micro_root="$1" profile="$2" name
  name="$(seed_profile_batch_dir_name "$profile")" || return 1
  printf '%s\n' "$micro_root/batch/project/$name"
}

seed_profile_default_workers() {
  local profile
  profile="$(seed_profile_normalize "$1")" || return 1
  case "$profile" in
    swift10) printf '%s\n' "${SEED_PROFILE_SWIFT10_WORKERS:-6}" ;;
    swift11) printf '%s\n' "${SEED_PROFILE_SWIFT11_WORKERS:-4}" ;;
    default) printf '%s\n' "${SEED_PROFILE_DEFAULT_WORKERS:-${SEED_PROFILE_SWIFT13_WORKERS:-8}}" ;;
  esac
}

seed_profile_ensure_batch_dir() {
  local micro_root="$1" profile="$2"
  local dir
  dir="$(seed_profile_batch_dir "$micro_root" "$profile")" || return 1
  mkdir -p "$dir/issues"
  printf '%s\n' "$dir"
}

seed_profile_external_seed_file() {
  local micro_root="$1" profile="$2" name
  profile="$(seed_profile_normalize "$profile")" || return 1
  printf '%s\n' "$micro_root/batch/batch_seed_${profile}.txt"
}

seed_profile_default_seed_file() {
  local micro_root="$1" profile="$2"
  seed_profile_external_seed_file "$micro_root" "$profile"
}

seed_profile_workers_ready() {
  local micro_root="$1" profile="$2"
  local batch_dir workers w ready=0
  batch_dir="$(seed_profile_batch_dir "$micro_root" "$profile")" || return 1
  workers="$(seed_profile_default_workers "$profile")"
  for w in $(seq 0 $((workers - 1))); do
    if [[ -d "$batch_dir/worker-$w/.git" ]]; then
      ready=$((ready + 1))
    fi
  done
  [[ "$ready" -eq "$workers" ]]
}

seed_profile_workers_missing_message() {
  local micro_root="$1" profile="$2"
  local label batch_dir workers env_name
  label="$(seed_profile_label "$profile")"
  batch_dir="$(seed_profile_batch_dir "$micro_root" "$profile")"
  workers="$(seed_profile_default_workers "$profile")"
  case "$profile" in
    swift10) env_name=SEED_PROFILE_SWIFT10_REPO ;;
    swift11) env_name=SEED_PROFILE_SWIFT11_REPO ;;
    default) env_name=SEED_PROFILE_DEFAULT_REPO ;;
  esac
  cat <<EOF
错误: $batch_dir 尚无 worker 工程（需要 $workers 个 worker-0 … worker-$((workers - 1))）。

请先指定 $label 源工程路径，由 AI 执行拷贝，例如：

  $env_name=/path/to/your-swift-project bash batch/init-workers.sh $profile

或：

  bash batch/init-workers.sh $profile --repo /path/to/your-swift-project

拷贝完成后再运行 batch/run-swift10.sh、batch/run-swift11.sh、batch/run-default.sh 或 batch/batch_validate.py。
EOF
}
