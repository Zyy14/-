#!/usr/bin/env python3
"""
KoKernel ko_ 批量重构 — Cursor Agent CLI + ko-method-refactor skill（模式 B）。

自包含目录：ai-refactor/，配置见 config.json；skill 始终在本目录，无需复制到目标工程。

用法:
  python3 ai-refactor/run.py -p /path/to/ios/
  python3 ai-refactor/run.py -p /path/to/ios/ -m /path/to/script-micro-refactor
  python3 ai-refactor/run.py -p ./ --dry-run
  python3 ai-refactor/run.py -p /path/to/ios/ --only-file KoData.swift
  python3 ai-refactor/run.py -p /path/to/ios/ --skip-regroup-gate
  python3 ai-refactor/run.py -p /path/to/ios/ --regroup-gate-only
  python3 ai-refactor/run.py -p /path/to/ios/ --regroup-gate-only -s 5
  python3 ai-refactor/run.py -p /path/to/ios/ --gate-start-from 2026-06-23-09-15

注意：在当前分支上直接重构，不自动创建分支。

全流程（默认）: 重构 → 每文件统一 scan（skill+KoAst+combo）→ 脚本报错才 1 轮审查 agent → xcodebuild → 编译后终检。
seed 验证（已移出默认流水线）: python3 ai-refactor/run.py -p … -m … --regroup-gate-only
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import textwrap
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import nullcontext
from dataclasses import dataclass, replace as dataclass_replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from compliance_autofix import apply_autofix_file, apply_autofix_files
from koast_validate import KoAstViolation, format_report, scan_file
from skill_validate import (
    SkillViolation,
    _extract_ko_method_bodies,
    _local_binding_names,
    build_refactor_script_contract,
    format_report as format_skill_report,
    git_baseline_source,
    parse_forbidden_families,
    read_core_forbidden_families,
    scan_file as skill_scan_file,
)
from horizontal_diversity import (
    CORE_PEER_TEMP_DIR_RE,
    HorizontalDiversityConfig,
    branch_for_r,
    build_method_horizontal_avoid_hint,
    build_refactor_briefing,
    core_peer_temp_dir_name,
    infer_peer_r_from_branch,
    load_peers_from_batch_r,
    load_peers_from_branches,
    load_peers_from_core_temp_dirs,
    effective_peer_start_r,
    load_peers_from_snapshot_dir,
)
from method_refactor import (
    AGENT_NO_REPORT_RULE,
    METHOD_PEER_REF_DIR_NAME,
    baseline_method_order,
    build_combo_select_prompt,
    build_file_structure_refactor_prompt,
    build_single_method_fix_prompt,
    build_single_method_refactor_prompt,
    scan_single_method,
)
from strategy_combo import (
    COMBO_SELECT_MAX_DISTANCE_RETRIES,
    COMBO_SELECT_MAX_ROUNDS,
    ComboSelectGateState,
    build_intra_batch_combo_briefing,
    build_intra_file_combo_avoidance,
    build_method_combo_avoidance_block,
    build_peer_combo_briefing,
    collect_combos_from_files,
    collect_combos_from_source,
    collect_peer_combos,
    load_combo_locked_registry,
    peer_combo_entries_for_method,
    record_combo_locked,
    resolve_combo_select_from_draft,
)

TOOL_DIR = Path(__file__).resolve().parent
AGENT_BIN = "agent"
DEFAULT_CONFIG = TOOL_DIR / "config.json"
AGENT_TIMEOUT_SECS = 30 * 60       # 单次 agent 总时长上限（秒）
AGENT_IDLE_TIMEOUT_SECS = 6 * 60   # 日志无增长 → 判定卡住（stream-json 下为真停滞）
AGENT_IDLE_AFTER_RECONNECT_SECS = 3 * 60  # Connection lost 后更短空闲上限
AGENT_REVIEW_IDLE_TIMEOUT_SECS = 3 * 60   # 审查/fix agent idle
AGENT_TIMEOUT_RETRIES = 3          # 卡住后额外重试（共 4 次；stream-json 下通常不需 8 次）
AGENT_RETRY_BACKOFF_SECS = 15      # 卡住后重试前等待（秒），减轻 API 连发
AGENT_AUTH_RETRY_BACKOFF_SECS = 2  # 鉴权失败重试间隔（并行 spawn 争用 keychain）
AGENT_PARALLEL_STAGGER_SECS = 1.0  # 整文件并行时错开 agent 启动（秒）
AGENT_POLL_INTERVAL_SECS = 5         # 监控 agent 日志的轮询间隔
AGENT_HEARTBEAT_INTERVAL_SECS = 60   # 运行中定期打印心跳，便于确认未卡死
AGENT_STATUS_TIMEOUT_SECS = 30         # agent status / login 检查超时
# agent --print 默认 text 会缓冲到结束 → 日志长期 0KiB 误杀；须 stream-json
AGENT_OUTPUT_FORMAT = "stream-json"  # text | json | stream-json
AGENT_STREAM_PARTIAL = True
SUBPROCESS_CMD_TIMEOUT_SECS = 30 * 60  # xcodebuild / transform-all 等命令总超时
GATE_KOAST_FIX_TIMEOUT_SECS = 45 * 60  # gate-koast-fix.sh 总超时

_AGENT_RECONNECT_MARKERS = (
    "Connection lost",
    "reconnecting to",
    "Retry attempt",
)
_AGENT_FATAL_MARKERS = (
    "usage limit",
    "You've hit your usage limit",
    "ActionRequiredError",
)
_AGENT_AUTH_MARKERS = (
    "Authentication required",
    "Please run 'agent login' first",
    "Run 'agent login'",
    "invalid api key",
    "CURSOR_API_KEY",
    "Password not found for account",
    "cursor-access-token",
)
_AGENT_RETRIABLE_MARKERS = (
    "Connection lost",
    "reconnecting to",
    "ECONNRESET",
    "socket hang up",
    "network error",
    "temporarily unavailable",
    "503",
    "502",
    "504",
)

_ACTIVE_PROCESSES: list[subprocess.Popen[Any]] = []
_AGENT_SPAWN_LOCK = threading.Lock()
_CACHED_CURSOR_API_KEY: str = ""
_API_KEY_POOL: list[str] = []
_API_KEY_POOL_INDEX: int = 0


def _collect_api_keys(keys_file: Path | None = None) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()

    def add(raw: str) -> None:
        k = raw.strip()
        if k and k not in seen:
            seen.add(k)
            keys.append(k)

    if keys_file and keys_file.is_file():
        for line in keys_file.read_text(encoding="utf-8").splitlines():
            add(line.split("#", 1)[0])
    env_file = os.environ.get("API_KEYS_FILE", "").strip()
    if env_file and keys_file is None:
        p = Path(env_file)
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                add(line.split("#", 1)[0])
    env_keys = os.environ.get("API_KEYS", "").strip()
    if env_keys:
        for part in re.split(r"[,;\s]+", env_keys):
            add(part)
    add(os.environ.get("CURSOR_API_KEY", ""))
    return keys


def init_api_key_pool(
    *, keys_file: Path | None = None, start_index: int = 0
) -> int:
    """加载多把 API key；从 start_index 起探测可用 key；返回池大小。"""
    global _API_KEY_POOL, _API_KEY_POOL_INDEX
    _API_KEY_POOL = _collect_api_keys(keys_file)
    if not _API_KEY_POOL:
        _API_KEY_POOL_INDEX = 0
        return 0
    start_index = max(0, min(start_index, len(_API_KEY_POOL) - 1))
    for i in range(start_index, len(_API_KEY_POOL)):
        key = _API_KEY_POOL[i]
        set_cursor_api_key(key)
        if agent_api_ready(probe=True):
            _API_KEY_POOL_INDEX = i
            return len(_API_KEY_POOL)
    _API_KEY_POOL_INDEX = start_index
    return len(_API_KEY_POOL)


def _rotate_cursor_api_key() -> bool:
    """额度用尽时切下一把 key。成功返回 True。"""
    global _API_KEY_POOL_INDEX
    if len(_API_KEY_POOL) <= 1:
        return False
    for i in range(_API_KEY_POOL_INDEX + 1, len(_API_KEY_POOL)):
        key = _API_KEY_POOL[i]
        set_cursor_api_key(key)
        if agent_api_ready(probe=True):
            _API_KEY_POOL_INDEX = i
            print(
                f"    ↻ 切换 API key #{i + 1}/{len(_API_KEY_POOL)}"
                f"（尾号 …{key[-4:]}）",
                flush=True,
            )
            return True
    print(f"    ✗ 全部 {len(_API_KEY_POOL)} 把 API key 均已用尽/失效", flush=True)
    return False


def _log_shows_key_exhausted(tail: str) -> bool:
    if _log_shows_fatal_agent_error(tail):
        return True
    markers = (
        "rate limit",
        "Rate limit",
        "429",
        "402",
        "out of credits",
        "insufficient_quota",
        "too many requests",
        "payment required",
    )
    return any(m in tail for m in markers)


def _register_process(proc: subprocess.Popen[Any]) -> None:
    _ACTIVE_PROCESSES.append(proc)


def _unregister_process(proc: subprocess.Popen[Any]) -> None:
    try:
        _ACTIVE_PROCESSES.remove(proc)
    except ValueError:
        pass


def _terminate_process_tree(proc: subprocess.Popen[Any], *, grace_secs: float = 5) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (ProcessLookupError, OSError):
        proc.terminate()
    try:
        proc.wait(timeout=grace_secs)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, OSError):
            proc.kill()
        proc.wait(timeout=5)


def _cleanup_active_processes() -> None:
    for proc in list(_ACTIVE_PROCESSES):
        _terminate_process_tree(proc)
    _ACTIVE_PROCESSES.clear()


def _signal_cleanup(signum: int, frame: object) -> None:  # noqa: ARG001
    print(f"\n==> 收到信号 {signum}，清理子进程…", flush=True)
    _cleanup_active_processes()
    raise SystemExit(128 + signum)


def _install_process_handlers() -> None:
    atexit.register(_cleanup_active_processes)
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _signal_cleanup)
        except (ValueError, OSError):
            pass


_install_process_handlers()

# -p 工程分段 commit（有变更才提交；均须无 KoR*）
COMMIT_MSG_REFACTOR = "feat(ios): ai-refactor ko_ batch rewrite"
CORE_TEMP_DIR_NAME = "Core_temp"

# KoAst 规则（已并入 skill_validate.scan_source）
# SDK 锚点四条：仍扫描+日志，但不挡 -p 补跑（未跑 transform 时过严）
KOAST_SDK_SOFT_RULES = frozenset({
    "sdk_ko_adjustLaunch",
    "sdk_ko_registerAnalyticsFb",
    "sdk_att_launch_routing",
})
KOAST_HARD_RULES = frozenset({
    "tuple_return",
    "named_tuple_return",
    "inout_param",
    "string_interpolation",
    "method_ref_array",
    "sdk_register_void_chain",
    "manual_control_flow",
    "manual_control_flow_bitmask",
    "closure_missing_self",
})

# 脚本硬门禁（监督复核 + 提交①前拦截，不依赖 agent 自觉）
SCRIPT_HARD_RULES = frozenset({
    "new_type_decl",
    "local_enum",
    "nested_function",
    "typealias",
    "discard_binding",
    "dead_computation_island",
    "new_memory_layout",
    "new_opaque_predicate",
    "baseline_method_copy",
    "unchanged_method_ratio",
    "forbidden_family",
    "switch_quota",
    "ternary_quota",
    "closure_wrap_quota",
    "iife_quota",
    "prep_exec_quota",
    "nil_force_quota",
    "horizontal_method_similar",
    "horizontal_method_streak",
    "horizontal_hotspot_family",
    "baseline_method_shallow",
    "missing_combo_comment",
    "combo_peer_collision",
    "combo_bd_collision",
    "combo_too_sparse",
    "combo_consecutive_b",
    "combo_bde_duplicate",
    "combo_locked_mismatch",
    "combo_removed_strategy",
    "guard_fallthrough",
    "inout_escaping_capture",
}) | KOAST_HARD_RULES
# autofix 循环上限（原 12；增量重扫后 4 轮通常足够）


def _partition_koast_soft_skill(
    hits: list[SkillViolation],
) -> tuple[list[SkillViolation], list[SkillViolation]]:
    blocking = [v for v in hits if v.rule not in KOAST_SDK_SOFT_RULES]
    soft = [v for v in hits if v.rule in KOAST_SDK_SOFT_RULES]
    return blocking, soft


def _log_koast_sdk_soft(filename: str, soft: list[SkillViolation]) -> None:
    if not soft:
        return
    print(f"    ℹ KoAst SDK 提示（非硬门禁 · {filename} · ×{len(soft)}）:")
    for v in soft:
        print(f"      [{v.rule}] L{v.line}: {v.message}")


def _partition_koast_soft_ast(
    hits: list[KoAstViolation],
) -> tuple[list[KoAstViolation], list[KoAstViolation]]:
    blocking = [v for v in hits if v.rule not in KOAST_SDK_SOFT_RULES]
    soft = [v for v in hits if v.rule in KOAST_SDK_SOFT_RULES]
    return blocking, soft


def _log_koast_sdk_soft_ast(filename: str, soft: list[KoAstViolation]) -> None:
    if not soft:
        return
    print(f"    ℹ KoAst SDK 提示（非硬门禁 · {filename} · ×{len(soft)}）:")
    for v in soft:
        print(f"      [{v.rule}] L{v.line}: {v.message}")

COMPLIANCE_AUTOFIX_MAX_ROUNDS = 4
# 合并审查 agent 最大轮次（无违规 1 轮 scan 即过；有违规才派 agent，至多 N 轮）
REVIEW_MAX_ROUNDS_DEFAULT = 6

# 扫描上下文缓存：基线 / forbidden / peer（不缓存扫描结果）
_BASELINE_CACHE: dict[tuple[int, str], str | None] = {}
_FORBIDDEN_CACHE: dict[int, list[str] | None] = {}
_PEER_SOURCES_CACHE: dict[tuple[int, int, str], tuple[tuple[str, str], ...]] = {}
COMMIT_MSG_COMPILE_FIX = "fix(ios): ai-refactor compile fixes"
COMMIT_MSG_GATE_STD = (
    "fix(ios): KoAst standardization for script-micro-refactor (seed={seed} round={round})"
)


@dataclass(frozen=True)
class RegroupGateConfig:
    micro_refactor_dir: Path
    seed_count: int
    seed_interval_minutes: int
    seed_start: str | None
    max_fix_rounds_per_seed: int
    explicit_seeds: tuple[str, ...] | None

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> RegroupGateConfig:
        gate = raw.get("regroup_gate", {})
        seeds = gate.get("seeds")
        return cls(
            micro_refactor_dir=Path(gate.get("micro_refactor_dir", "script-micro-refactor")),
            seed_count=int(gate.get("seed_count", 20)),
            seed_interval_minutes=int(gate.get("seed_interval_minutes", 5)),
            seed_start=gate.get("seed_start"),
            max_fix_rounds_per_seed=int(gate.get("max_fix_rounds_per_seed", 5)),
            explicit_seeds=tuple(seeds) if seeds else None,
        )


@dataclass(frozen=True)
class ToolConfig:
    core_dir: Path
    skill_dir: Path
    ios_dir: Path
    skip_files: frozenset[str]
    refactor_files: tuple[str, ...]
    batches: tuple[tuple[str, ...], ...]
    batch_size: int
    xcode_workspace: str
    xcode_scheme: str
    simulator_destination: str
    max_build_fix_rounds: int
    agent_parallel_default: int
    regroup_gate: RegroupGateConfig
    horizontal_diversity: HorizontalDiversityConfig

    @classmethod
    def load(cls, path: Path) -> ToolConfig:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            core_dir=Path(raw["core_dir"]),
            skill_dir=Path(raw.get("skill_dir", "skill")),
            ios_dir=Path(raw.get("ios_dir", ".")),
            skip_files=frozenset(raw.get("skip_files", [])),
            refactor_files=(),
            batches=(),
            batch_size=int(raw.get("batch_size", 5)),
            xcode_workspace=raw["xcode_workspace"],
            xcode_scheme=raw["xcode_scheme"],
            simulator_destination=raw["simulator_destination"],
            max_build_fix_rounds=int(raw.get("max_build_fix_rounds", 8)),
            agent_parallel_default=int(raw.get("agent_parallel_default", 4)),
            regroup_gate=RegroupGateConfig.from_raw(raw),
            horizontal_diversity=HorizontalDiversityConfig.from_raw(
                raw.get("horizontal_diversity")
            ),
        )


def discover_refactor_files(
    core: Path, skip_files: frozenset[str]
) -> tuple[str, ...]:
    """扫描 core_dir 下全部 *.swift，仅排除 skip_files。"""
    names: list[str] = []
    for path in sorted(core.glob("*.swift")):
        if path.name in skip_files:
            continue
        names.append(path.name)
    return tuple(names)


def resolve_batches_for_files(
    files: tuple[str, ...],
    *,
    batch_size: int,
) -> tuple[tuple[str, ...], ...]:
    """按 batch_size 将文件列表均分为并行 batch（组内并行、组间串行）。"""
    if not files:
        return ()
    file_order = list(files)
    return tuple(
        tuple(file_order[i : i + batch_size])
        for i in range(0, len(file_order), batch_size)
    )


def finalize_tool_config(cfg: ToolConfig, core: Path) -> ToolConfig:
    """以 core_dir 目录为准自动发现 refactor_files 与 batches。"""
    files = discover_refactor_files(core, cfg.skip_files)
    if not files:
        raise SystemExit(
            f"Core 目录无可用 *.swift（排除 {sorted(cfg.skip_files)}）: {core}"
        )
    batches = resolve_batches_for_files(files, batch_size=cfg.batch_size)
    return dataclass_replace(cfg, refactor_files=files, batches=batches)


@dataclass(frozen=True)
class PeerContext:
    batch_r: int | None
    peer_branches: tuple[str, ...]
    snapshot_dir: Path | None
    cfg: HorizontalDiversityConfig
    skip: bool = False


_ACTIVE_PEER_CONTEXT: PeerContext | None = None
_ACTIVE_ALL_BATCHES: list[list[str]] | None = None


def set_active_batches(batches: list[list[str]] | None) -> None:
    global _ACTIVE_ALL_BATCHES
    _ACTIVE_ALL_BATCHES = batches


def _intra_prior_files_for(
    filename: str,
    batch_filenames: list[str] | None = None,
) -> list[str] | None:
    if batch_filenames and filename in batch_filenames:
        return batch_filenames[: batch_filenames.index(filename)]
    if _ACTIVE_ALL_BATCHES:
        for batch in _ACTIVE_ALL_BATCHES:
            if filename in batch:
                return batch[: batch.index(filename)]
    return None


def set_active_peer_context(ctx: PeerContext | None) -> None:
    global _ACTIVE_PEER_CONTEXT
    _ACTIVE_PEER_CONTEXT = ctx
    _PEER_SOURCES_CACHE.clear()


def clear_scan_context_cache() -> None:
    """Core_temp 快照或 peer 上下文变更后调用。"""
    _BASELINE_CACHE.clear()
    _FORBIDDEN_CACHE.clear()
    _PEER_SOURCES_CACHE.clear()


def _cached_baseline(layout: RepoLayout, name: str) -> str | None:
    key = (id(layout.core_temp), name)
    if key in _BASELINE_CACHE:
        return _BASELINE_CACHE[key]
    baseline = read_core_baseline_source(layout, name)
    if baseline is None:
        baseline = git_baseline_source(layout.git_root, layout.core / name)
        if baseline is not None:
            print(f"    ⚠ 无 Core_temp 快照，回退 git HEAD 作基线: {name}")
        else:
            print(f"    ⚠ 无基线，跳过 preservation 检查: {name}")
    _BASELINE_CACHE[key] = baseline
    return baseline


def _cached_forbidden(layout: RepoLayout) -> list[str] | None:
    key = id(layout.core)
    if key not in _FORBIDDEN_CACHE:
        _FORBIDDEN_CACHE[key] = read_core_forbidden_families(layout.core)
    fam = _FORBIDDEN_CACHE[key]
    return fam or None


def _cached_peer_sources(
    layout: RepoLayout, name: str, peer_ctx: PeerContext | None
) -> list[tuple[str, str]] | None:
    if peer_ctx is None:
        return None
    cache_key = (id(layout), id(peer_ctx), name)
    if cache_key not in _PEER_SOURCES_CACHE:
        peers = resolve_peer_sources_for_file(layout, name, peer_ctx)
        _PEER_SOURCES_CACHE[cache_key] = tuple(peers)
    return list(_PEER_SOURCES_CACHE[cache_key])


def core_rel_for_file(layout: RepoLayout, filename: str) -> str:
    return (layout.core / filename).relative_to(layout.git_root).as_posix()


def resolve_peer_sources_for_file(
    layout: RepoLayout,
    filename: str,
    ctx: PeerContext,
) -> list[tuple[str, str]]:
    if ctx.skip or not ctx.cfg.enabled:
        return []
    core_rel = core_rel_for_file(layout, filename)
    peers: list[tuple[str, str]] = []
    if ctx.snapshot_dir is not None:
        peers = load_peers_from_snapshot_dir(
            ctx.snapshot_dir,
            filename,
            before_r=ctx.batch_r,
            min_r=ctx.cfg.peer_min_r,
        )
    peers.extend(
        load_peers_from_core_temp_dirs(
            layout.core,
            filename,
            before_r=ctx.batch_r,
            start_r=ctx.cfg.batch_start_r,
            min_r=ctx.cfg.peer_min_r,
        )
    )
    seen: set[str] = {label for label, _ in peers}
    if ctx.peer_branches:
        for branch, src in load_peers_from_branches(
            layout.git_root, core_rel, list(ctx.peer_branches)
        ):
            r = infer_peer_r_from_branch(branch)
            label = f"r{r}" if r is not None else branch
            if label in seen:
                continue
            peers.append((label, src))
            seen.add(label)
    if ctx.batch_r is not None and ctx.batch_r > effective_peer_start_r(ctx.cfg):
        for label, src in load_peers_from_batch_r(
            layout.git_root,
            core_rel,
            batch_r=ctx.batch_r,
            cfg=ctx.cfg,
        ):
            if label not in seen:
                peers.append((label, src))
                seen.add(label)
    return peers


def build_refactor_script_contract_block(
    layout: RepoLayout, filename: str, *, lite: bool = False, compact: bool = True
) -> str:
    """重构阶段：注入脚本阈值（默认 compact，不 dump 方法全表）。"""
    baseline = read_core_baseline_source(layout, filename)
    if baseline is None:
        return ""
    h_max = 0.85
    ctx = _ACTIVE_PEER_CONTEXT
    if ctx is not None and ctx.cfg.enabled:
        h_max = ctx.cfg.max_similarity
    return build_refactor_script_contract(
        baseline,
        filename=filename,
        horizontal_max_sim=h_max,
        lite=lite,
        compact=compact,
    )


def _baseline_method_names(layout: RepoLayout, filename: str) -> frozenset[str] | None:
    baseline = read_core_baseline_source(layout, filename)
    if baseline is None:
        return None
    return frozenset(_extract_ko_method_bodies(baseline).keys())


def build_horizontal_briefing_block(layout: RepoLayout, filename: str) -> str:
    """仅注入本文件存在的同名方法的 peer 占用（非全表 dump）。"""
    ctx = _ACTIVE_PEER_CONTEXT
    if ctx is None or ctx.skip or not ctx.cfg.enabled:
        return ""
    peer_sources = resolve_peer_sources_for_file(layout, filename, ctx)
    if not peer_sources:
        return ""
    only_methods = _baseline_method_names(layout, filename)
    return build_refactor_briefing(
        peer_sources,
        cfg=ctx.cfg,
        filename=filename,
        only_methods=only_methods,
    )


def build_peer_combo_briefing_block(layout: RepoLayout, filename: str) -> str:
    """整文件 refactor：注入 peer 各方法已登记 combo（Core{r}_temp 或 git show）。"""
    ctx = _ACTIVE_PEER_CONTEXT
    if ctx is None or ctx.skip or not ctx.cfg.enabled:
        return ""
    peer_sources = resolve_peer_sources_for_file(layout, filename, ctx)
    if not peer_sources:
        return ""
    only_methods = _baseline_method_names(layout, filename)
    return build_peer_combo_briefing(
        peer_sources=peer_sources,
        only_methods=only_methods,
        filename=filename,
    )


@dataclass(frozen=True)
class RepoLayout:
    git_root: Path
    project_root: Path
    tool_dir: Path
    ios: Path
    core: Path
    core_temp: Path
    skill: Path
    log_dir: Path
    xcodebuild_log: Path
    cfg: ToolConfig
    micro_root: Path
    gate_log_dir: Path
    runner_src: Path
    app_delegate: Path
    pbxproj: Path


def looks_like_project_root(path: Path) -> bool:
    return path.is_dir() and (path / "Runner").is_dir()


def find_repo_root(start: Path | None = None) -> Path:
    cur = (start or Path.cwd()).resolve()
    for parent in [cur, *cur.parents]:
        if (parent / ".git").exists():
            return parent
    raise SystemExit("未找到 git 仓库根目录（缺少 .git）")


def normalize_project_relative(project_root: Path, rel: str | Path) -> Path:
    """config 里若仍带 ios/ 前缀且 -p 已指向 ios 目录，则自动剥掉前缀。"""
    p = Path(rel)
    if p.parts and p.parts[0] == "ios" and looks_like_project_root(project_root):
        p = Path(*p.parts[1:]) if len(p.parts) > 1 else Path(".")
    return (project_root / p).resolve()


def resolve_project_root(explicit: Path | str | None) -> Path:
    raw = ""
    if explicit is not None:
        raw = str(explicit).strip()
    elif os.environ.get("KO_AST_PROJECT_ROOT", "").strip():
        raw = os.environ["KO_AST_PROJECT_ROOT"].strip()
    if raw:
        root = Path(raw).expanduser().resolve()
        if not looks_like_project_root(root):
            raise SystemExit(f"不是有效的 iOS 工程目录（缺少 Runner/）: {root}")
        return root
    for candidate in (TOOL_DIR.parent / "ios", find_repo_root(TOOL_DIR) / "ios"):
        if looks_like_project_root(candidate):
            return candidate.resolve()
    raise SystemExit(
        "请用 -p 指定 iOS 工程目录（含 Runner/），例如:\n"
        "  python3 ai-refactor/run.py -p /path/to/ios/"
    )


def resolve_micro_root(project_root: Path, rel: Path) -> Path:
    """解析 -m 路径：优先 SafeKit 仓库内 script-micro-refactor，不用 -p 工程内副本。"""
    if rel.is_absolute():
        return rel.resolve()
    in_tool = (TOOL_DIR.parent / rel).resolve()
    if in_tool.is_dir():
        return in_tool
    in_project = (project_root / rel).resolve()
    if in_project.is_dir():
        return in_project
    return in_tool


def path_for_prompt(path: Path, git_root: Path) -> str:
    try:
        return path.relative_to(git_root).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def repo_layout(
    project_root: Path,
    config_path: Path,
    micro_refactor_dir: Path | None = None,
) -> RepoLayout:
    git_root = find_repo_root(project_root)
    cfg = ToolConfig.load(config_path)
    ios = normalize_project_relative(project_root, cfg.ios_dir)
    if not ios.is_dir():
        raise SystemExit(f"ios 工程目录不存在: {ios}")
    core = normalize_project_relative(project_root, cfg.core_dir)
    if not core.is_dir():
        raise SystemExit(f"Core 目录不存在: {core}")
    cfg = finalize_tool_config(cfg, core)
    skill = (TOOL_DIR / "skill").resolve()
    if not skill.is_dir():
        raise SystemExit(f"skill 目录不存在: {skill}")
    log_key = f"{project_root.parent.name}-{project_root.name}"
    log_dir = TOOL_DIR / "logs" / log_key
    if micro_refactor_dir is not None:
        micro_root = Path(micro_refactor_dir).expanduser().resolve()
        if not micro_root.is_dir():
            raise SystemExit(f"script-micro-refactor 目录不存在: {micro_root}")
    else:
        gate = cfg.regroup_gate
        micro_root = resolve_micro_root(project_root, gate.micro_refactor_dir)
    transform_all = micro_root / "scripts/transform-all.py"
    if not transform_all.is_file():
        raise SystemExit(f"缺少 KoAst 流水线脚本: {transform_all}")
    return RepoLayout(
        git_root=git_root,
        project_root=project_root.resolve(),
        tool_dir=TOOL_DIR,
        ios=ios,
        core=core,
        core_temp=core.parent / CORE_TEMP_DIR_NAME,
        skill=skill,
        log_dir=log_dir,
        xcodebuild_log=log_dir / "xcodebuild-all.log",
        cfg=cfg,
        micro_root=micro_root,
        gate_log_dir=log_dir / "regroup-gate",
        runner_src=ios / "Runner/src",
        app_delegate=ios / "Runner/AppDelegate.swift",
        pbxproj=ios / "Runner.xcodeproj/project.pbxproj",
    )


def project_restore_paths(layout: RepoLayout) -> list[str]:
    return [
        path_for_prompt(layout.runner_src, layout.git_root),
        path_for_prompt(layout.app_delegate, layout.git_root),
        path_for_prompt(layout.pbxproj, layout.git_root),
    ]


def refactor_baseline_git_ref(layout: RepoLayout) -> str:
    """提交① 之后 HEAD 已是改版；续跑时取 refactor commit 的 parent。"""
    sha = git_refactor_commit_sha(layout.git_root)
    return f"{sha}^" if sha else "HEAD"


def read_core_baseline_source(layout: RepoLayout, filename: str) -> str | None:
    path = layout.core_temp / filename
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def core_peer_temp_dir(layout: RepoLayout, r: int) -> Path:
    return layout.core.parent / core_peer_temp_dir_name(r)


def _snapshot_core_tree_from_git_ref(
    layout: RepoLayout,
    dest: Path,
    git_ref: str,
) -> int:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    n = 0
    for name in layout.cfg.refactor_files:
        rel = path_for_prompt(layout.core / name, layout.git_root)
        proc = subprocess.run(
            ["git", "show", f"{git_ref}:{rel}"],
            cwd=layout.git_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            continue
        (dest / name).write_text(proc.stdout, encoding="utf-8")
        n += 1
    return n


def snapshot_core_baseline(
    layout: RepoLayout,
    dry_run: bool,
    *,
    from_git_ref: str | None = None,
) -> None:
    """重构前快照 Core → Core_temp，脚本审查对照此目录（避免提交①后 HEAD 已是改版）。"""
    dest = layout.core_temp
    dest_rel = path_for_prompt(dest, layout.git_root)
    print(f"\n==> 快照 Core 基线 → {dest_rel}")
    if dry_run:
        print("    [dry-run] 跳过 Core_temp 快照")
        return
    if from_git_ref:
        n = _snapshot_core_tree_from_git_ref(layout, dest, from_git_ref)
        clear_scan_context_cache()
        print(f"    ✓ 自 git {from_git_ref} 恢复 {n} 个 Core swift")
        return
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(layout.core, dest)
    clear_scan_context_cache()
    print(f"    ✓ 已拷贝 {len(layout.cfg.refactor_files)} 个 Core swift")


def _peer_snapshot_refs(ctx: PeerContext) -> list[tuple[int, str, str]]:
    """(r, label, git_ref) 待快照的横向 peer。"""
    refs: list[tuple[int, str, str]] = []
    seen_r: set[int] = set()
    if ctx.batch_r is not None and ctx.batch_r > effective_peer_start_r(ctx.cfg):
        start = effective_peer_start_r(ctx.cfg)
        for r in range(start, ctx.batch_r):
            branch = branch_for_r(ctx.cfg, r)
            refs.append((r, f"r{r}", branch))
            seen_r.add(r)
    extra_idx = 0
    for branch in ctx.peer_branches:
        r = infer_peer_r_from_branch(branch)
        if r is None:
            extra_idx += 1
            r = 10_000 + extra_idx
        if r in seen_r:
            continue
        seen_r.add(r)
        label = f"r{r}" if r < 10_000 else branch
        refs.append((r, label, branch))
    return refs


def snapshot_peer_cores(layout: RepoLayout, ctx: PeerContext, dry_run: bool) -> None:
    """横向 peer 快照 Core{r}_temp…，审查/简报优先读本地目录，无需切分支。"""
    if ctx.skip or not ctx.cfg.enabled:
        return
    refs = _peer_snapshot_refs(ctx)
    if not refs:
        return
    print(f"\n==> 快照横向 peer Core → Core{{r}}_temp（×{len(refs)}）")
    if dry_run:
        for r, label, git_ref in refs:
            dest_rel = path_for_prompt(core_peer_temp_dir(layout, r), layout.git_root)
            print(f"    [dry-run] {label} ← {git_ref} → {dest_rel}")
        return
    for r, label, git_ref in refs:
        dest = core_peer_temp_dir(layout, r)
        dest_rel = path_for_prompt(dest, layout.git_root)
        n = _snapshot_core_tree_from_git_ref(layout, dest, git_ref)
        if n == 0:
            shutil.rmtree(dest, ignore_errors=True)
            print(f"    ⚠ {label} ← {git_ref} 无 Core 文件，跳过")
        else:
            print(f"    ✓ {label} ← {git_ref} → {dest_rel}（{n} 个 Core swift）")


def _iter_core_temp_snapshot_dirs(layout: RepoLayout) -> list[Path]:
    parent = layout.core.parent
    out: list[Path] = []
    if layout.core_temp.exists():
        out.append(layout.core_temp)
    ref_root = parent / METHOD_PEER_REF_DIR_NAME
    if ref_root.is_dir():
        out.append(ref_root)
    if parent.is_dir():
        for path in sorted(parent.iterdir()):
            if path.is_dir() and CORE_PEER_TEMP_DIR_RE.match(path.name):
                out.append(path)
    return out


def remove_core_temp_snapshots(layout: RepoLayout, dry_run: bool) -> None:
    targets = _iter_core_temp_snapshot_dirs(layout)
    if not targets:
        return
    print(f"\n==> 收尾 · 删除 Core 快照目录 × {len(targets)}")
    for dest in targets:
        print(f"    - {path_for_prompt(dest, layout.git_root)}")
    if dry_run:
        return
    for dest in targets:
        shutil.rmtree(dest, ignore_errors=True)


def unstage_core_temp_from_git(layout: RepoLayout) -> None:
    """runner_src 整树 git add 会带上未跟踪的 Core*_temp，提交前从暂存区摘掉。"""
    rels = [
        path_for_prompt(p, layout.git_root)
        for p in _iter_core_temp_snapshot_dirs(layout)
    ]
    if not rels:
        return
    subprocess.run(
        ["git", "reset", "HEAD", "--", *rels],
        cwd=layout.git_root,
        check=False,
    )


def list_kor_files(layout: RepoLayout) -> list[Path]:
    return sorted(layout.runner_src.rglob("KoR*.swift"))


def remove_kor_files(layout: RepoLayout, dry_run: bool) -> int:
    if dry_run:
        return 0
    removed = 0
    for path in list_kor_files(layout):
        path.unlink(missing_ok=True)
        removed += 1
    return removed


def verify_transform_discarded(layout: RepoLayout, dry_run: bool) -> None:
    """seed 测试后必须无 KoR*；否则视为 restore 失败。"""
    if dry_run:
        return
    leftover = list_kor_files(layout)
    if leftover:
        names = ", ".join(p.relative_to(layout.project_root).as_posix() for p in leftover[:8])
        more = f" …共 {len(leftover)} 个" if len(leftover) > 8 else ""
        raise SystemExit(f"transform 产物未清理干净（KoR* 仍存在）: {names}{more}")


def discard_transform_artifacts(
    layout: RepoLayout,
    dry_run: bool,
    *,
    checkpoint: str | None = None,
    label: str = "restore · 丢弃 script-micro-refactor 改写（含 KoR*）",
) -> None:
    """删除 KoR*；仅当存在 transform 产物或指定 checkpoint 时才 git restore。"""
    kor = list_kor_files(layout) if not dry_run else []
    print(f"\n==> {label}")
    if checkpoint or kor:
        restore_project_baseline(
            layout, dry_run, checkpoint=checkpoint, label=label
        )
    elif dry_run:
        print("    [dry-run] 无 KoR*，跳过 git restore")
    else:
        print("    ✓ 无 KoR*，跳过 git restore（保留工作区重构改动）")
    verify_transform_discarded(layout, dry_run)
    if not dry_run and not checkpoint and not kor:
        print("    ✓ -p 工程保留当前 refactor（未跑 transform）")


def git_has_path_changes(repo_root: Path, paths: list[str]) -> bool:
    proc = subprocess.run(
        ["git", "status", "--porcelain", "--", *paths],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    return bool(proc.stdout.strip())


def commit_project_baseline(
    layout: RepoLayout,
    dry_run: bool,
    *,
    message: str,
    label: str = "git commit · -p 工程标准化基线（transform 门禁前）",
) -> bool:
    """提交 -p 工程 Runner 路径；transform 还原与门禁均基于 HEAD。"""
    paths = project_restore_paths(layout)
    print(f"\n==> {label}")
    if dry_run:
        print(f"    [dry-run] git add -- {' '.join(paths)}")
        print(f"    [dry-run] git commit -m {message!r}")
        return True
    verify_transform_discarded(layout, dry_run=False)
    if not git_has_path_changes(layout.git_root, paths):
        print("    工作区无变更，跳过 commit（将使用当前 HEAD）")
        return False
    subprocess.run(["git", "add", "--", *paths], cwd=layout.git_root, check=True)
    unstage_core_temp_from_git(layout)
    staged = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--", *paths],
        cwd=layout.git_root,
        check=True,
        text=True,
        capture_output=True,
    )
    staged_names = [ln.strip() for ln in staged.stdout.splitlines() if ln.strip()]
    kor_staged = [n for n in staged_names if Path(n).name.startswith("KoR")]
    if kor_staged:
        subprocess.run(["git", "reset", "HEAD", "--", *paths], cwd=layout.git_root, check=False)
        raise SystemExit(
            "拒绝 commit：暂存区含 KoR* transform 产物。"
            " gate 修复前须先 restore 丢弃 transform。"
            f" ({', '.join(kor_staged[:5])})"
        )
    proc = subprocess.run(
        ["git", "commit", "-m", message],
        cwd=layout.git_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        combined = proc.stdout + proc.stderr
        if "nothing to commit" in combined or "nothing added to commit" in combined:
            print("    无内容可提交")
            return False
        raise SystemExit(f"git commit 失败:\n{combined}")
    rev = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=layout.git_root,
        check=True,
        text=True,
        capture_output=True,
    )
    print(f"    ✓ {rev.stdout.strip()}  （后续 transform 失败将 restore 到此提交）")
    return True


def restore_project_baseline(
    layout: RepoLayout,
    dry_run: bool,
    *,
    checkpoint: str | None = None,
    label: str = "还原 -p 工程基线（丢弃 KoAst transform 产物）",
) -> None:
    """只还原 -p 工程内 Runner 相关路径；删除 KoR*.swift。不触碰 script-micro-refactor。"""
    paths = project_restore_paths(layout)
    print(f"\n==> {label}")
    if dry_run:
        src = checkpoint or "HEAD"
        print(f"    [dry-run] git restore --source={src} {' '.join(paths)}; 删 KoR*.swift")
        return
    source = checkpoint if checkpoint else "HEAD"
    subprocess.run(
        [
            "git",
            "restore",
            "--source",
            source,
            "--worktree",
            "--staged",
            "--",
            *paths,
        ],
        cwd=layout.git_root,
        check=False,
    )
    n = remove_kor_files(layout, dry_run=False)
    if n:
        print(f"    已删除 KoR*.swift × {n}")


def restore_runner_for_gate(
    layout: RepoLayout,
    dry_run: bool,
    checkpoint: str | None = None,
) -> None:
    discard_transform_artifacts(
        layout,
        dry_run,
        checkpoint=checkpoint,
        label="restore · 跑 transform 前还原 -p 工程",
    )


def git_refactor_commit_sha(repo_root: Path) -> str | None:
    proc = subprocess.run(
        ["git", "log", "-1", "--grep", COMMIT_MSG_REFACTOR, "--format=%H"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    sha = proc.stdout.strip()
    return sha or None


def run_subprocess_with_timeout(
    cmd: list[str],
    *,
    cwd: Path,
    timeout: int,
    label: str,
    dry_run: bool = False,
    capture_output: bool = True,
) -> tuple[int, str]:
    """运行外部命令并设总超时；超时 kill 进程树并返回 (-1, output)。"""
    print(f"$ {' '.join(_shell_quote(a) for a in cmd)}")
    if dry_run:
        print(f"    [dry-run] {label}")
        return 0, ""
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE if capture_output else subprocess.DEVNULL,
        stderr=subprocess.STDOUT if capture_output else subprocess.DEVNULL,
        text=capture_output,
        start_new_session=True,
    )
    _register_process(proc)
    try:
        if capture_output:
            out, _ = proc.communicate(timeout=timeout)
            return proc.returncode or 0, out or ""
        proc.wait(timeout=timeout)
        return proc.returncode or 0, ""
    except subprocess.TimeoutExpired:
        print(f"    ⏰ {label} 超时（{timeout // 60} 分钟）")
        _terminate_process_tree(proc)
        partial = ""
        if capture_output and proc.stdout:
            try:
                partial = proc.stdout.read() or ""
            except Exception:
                pass
        return -1, partial
    finally:
        _unregister_process(proc)


def _shell_quote(s: str) -> str:
    if re.fullmatch(r"[\w./:=+-]+", s):
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"


def run_cmd(args: list[str], *, cwd: Path, dry_run: bool, check: bool = True) -> None:
    print(f"$ {' '.join(_shell_quote(a) for a in args)}")
    if dry_run:
        return
    subprocess.run(args, cwd=cwd, check=check, text=True)


def git_current_branch(repo_root: Path) -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=repo_root,
        check=True,
        text=True,
        capture_output=True,
    )
    return proc.stdout.strip()


def git_branch_of_ref(repo_root: Path, ref: str, dry_run: bool) -> str:
    if dry_run:
        return sanitize_branch_segment(ref.replace("/", "-"))
    proc = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", ref],
        cwd=repo_root,
        check=True,
        text=True,
        capture_output=True,
    )
    name = proc.stdout.strip()
    if name == "HEAD":
        proc2 = subprocess.run(
            ["git", "symbolic-ref", "--short", ref],
            cwd=repo_root,
            check=False,
            text=True,
            capture_output=True,
        )
        if proc2.returncode == 0:
            return proc2.stdout.strip()
    return name


def sanitize_branch_segment(name: str) -> str:
    seg = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")
    return seg or "branch"


def set_cursor_api_key(key: str) -> None:
    """进程内缓存 API key，并行 spawn 时始终注入子进程 env/argv。"""
    global _CACHED_CURSOR_API_KEY
    k = (key or "").strip()
    _CACHED_CURSOR_API_KEY = k
    if k:
        os.environ["CURSOR_API_KEY"] = k


def _cursor_api_key() -> str:
    if _CACHED_CURSOR_API_KEY:
        return _CACHED_CURSOR_API_KEY
    return os.environ.get("CURSOR_API_KEY", "").strip()


def _agent_subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    key = _cursor_api_key()
    if key:
        env["CURSOR_API_KEY"] = key
    return env


def _build_agent_argv(
    *,
    workspace: Path,
    prompt: str,
    model: str | None = None,
) -> list[str]:
    args = [
        AGENT_BIN,
        "--print",
        "--force",
        "--trust",
        "--workspace",
        str(workspace),
    ]
    _append_agent_auth_args(args)
    _append_agent_output_args(args)
    if model:
        args.extend(["--model", model])
    args.append(prompt)
    return args


def _format_log_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes}B"
    return f"{num_bytes // 1024}KiB"


def _append_agent_output_args(args: list[str]) -> None:
    """stream-json 使日志随 tool 调用持续增长，避免 text 模式缓冲导致误杀。"""
    fmt = AGENT_OUTPUT_FORMAT.strip() or "stream-json"
    if fmt != "text":
        args.extend(["--output-format", fmt])
    if AGENT_STREAM_PARTIAL and fmt == "stream-json":
        args.append("--stream-partial-output")


def _append_agent_auth_args(args: list[str]) -> None:
    api_key = _cursor_api_key()
    if api_key:
        args.extend(["--api-key", api_key])


def agent_api_ready(*, probe: bool = True) -> bool:
    """agent 能否真正调 API（不只 status JSON 显示已登录）。"""
    if _cursor_api_key() or os.environ.get("CURSOR_AUTH_TOKEN", "").strip():
        return True
    status = agent_json_status()
    if status and status.get("isAuthenticated") and not probe:
        return True
    if not probe:
        return False
    try:
        proc = subprocess.run(
            [AGENT_BIN, "models"],
            capture_output=True,
            text=True,
            timeout=AGENT_STATUS_TIMEOUT_SECS,
            env=_agent_subprocess_env(),
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    text = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0 and not any(m in text for m in _AGENT_AUTH_MARKERS)


def agent_json_status() -> dict | None:
    try:
        proc = subprocess.run(
            [AGENT_BIN, "status", "--format", "json"],
            check=False,
            text=True,
            capture_output=True,
            timeout=AGENT_STATUS_TIMEOUT_SECS,
        )
    except FileNotFoundError:
        raise SystemExit(f"未找到 `{AGENT_BIN}`，请安装 Cursor Agent CLI。") from None
    except subprocess.TimeoutExpired:
        print(f"    ⚠ agent status 超时（{AGENT_STATUS_TIMEOUT_SECS}s）")
        return None
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def ensure_agent_logged_in(dry_run: bool, skip_login: bool) -> None:
    print("\n==> 检查 Cursor Agent 登录状态")
    api_key = _cursor_api_key()
    if api_key:
        set_cursor_api_key(api_key)
        if _API_KEY_POOL:
            print(
                f"    使用 API key #{_API_KEY_POOL_INDEX + 1}/{len(_API_KEY_POOL)}"
                f"（尾号 …{api_key[-4:]}）"
            )
        else:
            print(f"    使用 CURSOR_API_KEY 鉴权（尾号 …{api_key[-4:]}）")
        if not dry_run and not agent_api_ready(probe=True):
            raise SystemExit(
                "CURSOR_API_KEY 已设置但 agent models 鉴权失败，请检查 key 是否有效。"
            )
        return
    if agent_api_ready(probe=True):
        status = agent_json_status()
        email = ""
        if status:
            email = (status.get("userInfo") or {}).get("email", "")
        print(f"    已登录: {email or 'agent API 可用'}")
        return
    if skip_login:
        raise SystemExit(
            "未登录且指定了 --skip-login，中止。"
            "请设置 CURSOR_API_KEY / API_KEYS，或去掉 --skip-login 后重试。"
        )
    print("    未登录或 OAuth 态不可用，启动 agent login …")
    if dry_run:
        print(f"    [dry-run] 将执行: {AGENT_BIN} login")
        return
    proc = subprocess.run([AGENT_BIN, "login"], check=False, env=_agent_subprocess_env())
    if proc.returncode != 0:
        raise SystemExit("agent login 失败，请手动登录或设置 CURSOR_API_KEY 后重试。")
    if not agent_api_ready(probe=True):
        raise SystemExit(
            "login 后 agent models 仍不可用。"
            "批量跑批请设置 API_KEYS/CURSOR_API_KEY（OAuth 在子进程里易失效）。"
        )
    print("    登录成功。")


def _rel(path: Path) -> str:
    return path.as_posix()


# ---- 运行时「自创变换」驱动（让 AI 执行时自己想出新模式）----
#
# 关键思想：把固定模式写进 skill/bank，agent 只会反复用那几种 —— 即使随机抽取也仍是
# 固定集合。真正要的是：每次运行让 AI **自己思考、发明**针对本文件的新变换手法。
# 这里只注入抽象的「思考视角(lens)」+「自我约束(constraint)」来把 AI 的创造力推向不同
# 方向；具体手法由 AI 当场发明，而不是从清单里挑。

# 思考视角：抽象的切入角度，逼 AI 从不同思维出发去发明手法（不是具体模式）。
RUNTIME_LENSES = [
    "函数式视角：尽量把命令式副作用表达成值的变换与组合",
    "数据流图视角：先画清数据在方法间如何流动，再按一条全新的流动路径重组",
    "契约视角：把每个方法看成『输入契约 → 输出契约』，重新设计中间如何达成",
    "编译器视角：想象编译后的指令序列，怎么改能让指令/跳转真正不同",
    "状态视角：把隐式状态显式化，或反过来把显式状态收敛隐藏",
    "管线视角：把过程拆成可组合的阶段，阶段边界和原版不同",
    "事件视角：把顺序调用重新理解为『事件产生 → 响应』",
    "逆向视角：先写出你最不会写的朴素实现，然后做它结构上的反面",
    "职责视角：重新质疑现有方法的职责划分，按全新维度切分",
    "调用图视角：先规划一张和原版显著不同的方法调用关系图，再填实现",
    "方法体内架构模式视角：在『方法体内部』用闭包(字典/数组/组合)实现策略/命令/职责链/"
    "状态/装饰/建造者/观察者等设计模式，禁止新增类型或嵌套函数（见 refactor-strategies.md ★★ 节）",
]

# 自我约束：随机施加的限制，逼 AI 跳出惯性、当场想新办法满足它（不是具体模式）。
RUNTIME_CONSTRAINTS = [
    "本文件至少 3 个方法的实现思路必须是你『第一次想到』的，没在任何文档/示例见过",
    "任意两个方法的骨架不得相同（控制流形状必须各异）",
    "至少挑 2 个方法做『面目全非』的极端改造（功能等价，结构完全重组）",
    "方法数量与边界必须和原版明显不同（强制文件级拆/合/重分配）",
    "每个方法的『形状』（行数分布、嵌套层次）都要和原版不同",
    "尽量减少与原版相同的控制流关键字出现顺序",
    "优先改变方法之间的调用关系，而不只是方法内部",
    "让数据在落地前经过和原版不同的中间形态",
    "连续两个方法不得使用同一『吸引子』族（如闭包队列、多 guard 链、平行数组索引循环）",
    "识别为算法/底层调用形态的代码段：禁止仅加 guard 或重命名，必须做结构性改造",
    "每个 ko_ 方法（含极短方法）必须与 baseline 不同：禁止原样抄录；短方法也须体内实质变换",
    "同形态短方法群（≥3 个 <10 行方法）必须文件级批量重组（合并到调度表/逻辑吸收/交叉重分配），禁止逐个原地微调",
    "guard↔if 反转/提取变量别名 是同构变换，脚本归一化后骨架相同 → 判定为抄录；必须做实质性 CFG/调用图/数据流变换",
    "SDK/API 调用链方法（StoreKit/WebKit 等）禁止仅加 guard 或重命名：须 prep-exec 拆分/IIFE 包裹/闭包链包裹/参数预构建/吸收到调用者",
    "单策略上限：同一种变换手法最多用于 5 个方法；闭包包裹≤2（头号吸引子）、IIFE≤4、nil+!≤4、数据表≤5、prep-exec≤4、switch≤6、三元≤6",
    "重构完成后自检：统计每种手法使用次数，超限则回改超出方法换用其他手法",
    "极短方法（≤3行）尽可能不保留原样——优先：吸收进调用方/合并同族/交叉重分配/膨胀成中型/调度入口/链式重组/从零重写；仅变换空间为零时才兜底保留；不要每次选同一种",
    "⚠️ 同构陷阱：guard→嵌套if-let、switch→if-chain（或反向）在编译后完全等价——这不是变换！脚本归一化后骨架相同→判为抄录。必须做结构性改造（改调用图/数据流/方法边界），不是换控制流关键字",
    "禁止对同一方法做 '整体换控制流关键字'：如 baseline 是 switch 就全部改 if-chain，或 baseline 是 guard 就全部改嵌套 if-let。这会导致跨 run 100% 收敛",
]

# ── 禁止族：每次 run 随机禁用 2-3 族，强制 Agent 走不同路 ──
# 每族包含：族名、描述、示例写法（让 Agent 能准确识别并避开）
FORBIDDEN_FAMILIES = [
    {
        "name": "闭包包裹 (closure wrapping)",
        "desc": "用 let f: (...) -> T = { ... }; f(...) 包裹调用",
        "examples": "let action: () -> Void = { self.method() }; action() / let build: () -> X = { ... }; build()",
        "instead": "合并进调用方改调用图、拆分为子方法改方法边界、引入中间数据结构改数据流",
    },
    {
        "name": "IIFE (立即执行闭包)",
        "desc": "用 { ... }() 创建即时计算块",
        "examples": "let x: T = { guard ... return ... }() / let result = { compute() }()",
        "instead": "拆为独立 ko_ 子方法、用 reduce/fold 改数据流、引入中间变量+多步管线",
    },
    {
        "name": "guard 链 (guard chaining)",
        "desc": "连续多个 guard let/guard ... else { return } 做提前退出",
        "examples": "guard let a = x else { return } / guard condition else { return nil }",
        "instead": "拆分为校验子方法+执行子方法改调用图、用 tuple 打包参数改数据流、合并到调用方消除方法边界（⚠️ 禁止简单改成嵌套 if-let — 同构）",
    },
    {
        "name": "map/flatMap/compactMap 链",
        "desc": "用函数式链式变换处理数据",
        "examples": ".map { ... }.compactMap { ... }.filter { ... }",
        "instead": "for-in 循环+中间数组分步构建、引入累加器变量改数据流、拆为 collect→filter→commit 子方法",
    },
    {
        "name": "prep-exec 分离",
        "desc": "先构建闭包/参数再执行",
        "examples": "let exec: () -> T = { ... }; exec() / let params = buildParams(); doWork(params)",
        "instead": "直接在调用方内联、拆为独立 ko_ 子方法、用平行数组改数据结构",
    },
    {
        "name": "数据表驱动 (data table)",
        "desc": "用数组/字典/元组表存储映射关系再遍历",
        "examples": "let table: [(String, () -> Void)] = [...]; for (k, v) in table { ... }",
        "instead": "闭包字典查找+分派、拆为独立 ko_ 子方法各自处理、引入协调层改调用图",
    },
    {
        "name": "三元表达式密集 (ternary-heavy)",
        "desc": "大量使用 condition ? a : b 做分支",
        "examples": "let x = cond ? valueA : valueB",
        "instead": "拆分为子方法各返回不同值、用中间变量+条件赋值改数据流、引入策略闭包字典",
    },
    {
        "name": "if-let 绑定链",
        "desc": "连续多个 if let 做可选解包",
        "examples": "if let a = x as? T, let b = a.prop { ... }",
        "instead": "合并到调用方消除方法边界、用 .flatMap 改数据流形态、拆分为校验+执行两个子方法（⚠️ 禁止简单改成 guard — 同构）",
    },
    {
        "name": "子方法提取 (extract to ko_)",
        "desc": "将逻辑拆分为新的 ko_ 子方法",
        "examples": "ko_xxxHelper() / ko_xxxStep1(); ko_xxxStep2()",
        "instead": "逻辑吸收进调用方改调用图、用闭包参数传递改数据流、引入中间数据结构重组方法边界",
    },
    {
        "name": "switch-case 调度",
        "desc": "用 switch 分派不同分支",
        "examples": "switch name { case \"A\": doA() case \"B\": doB() ... }",
        "instead": "闭包字典查找+分派、拆分分支为独立子方法改调用图、引入状态变量+循环改控制流（⚠️ 禁止简单改成 if-chain — 同构）",
    },
]

# compact prompt：每族一行检测标准（与 skill_validate 对齐）
FORBIDDEN_DETECT_COMPACT: dict[str, str] = {
    "闭包包裹 (closure wrapping)": "检测：let f: (...) -> T = { ... }; f(...)",
    "IIFE (立即执行闭包)": "检测：{ ... }() 或 let x = { ... }()",
    "guard 链 (guard chaining)": "检测：方法内 ≥2 个 guard",
    "map/flatMap/compactMap 链": "检测：相邻 .map/.flatMap/.compactMap 链",
    "prep-exec 分离": "检测：let exec: / let ctx = ( 再 invoke",
    "数据表驱动 (data table)": "检测：[(key, closure)] 或字典表 + for 遍历分派",
    "三元表达式密集 (ternary-heavy)": "检测：方法内 ≥2 个 ?? 或 ? :（不计 ?. / ?()）",
    "if-let 绑定链": "检测：if let a, let b 逗号链（单条 if let 不算）",
    "子方法提取 (extract to ko_)": "检测：相对 baseline 新增 >4 个 ko_ 子方法",
    "switch-case 调度": "检测：方法内 switch { case ... }",
}


def build_runtime_variation_block(
    seed_material: str, base_seed: int, *, verbose: bool = False
) -> tuple[str, list[str]]:
    """每文件派生禁止族（默认 compact：仅族名；verbose 才 dump 长文）。"""
    rng = random.Random(f"{base_seed}:{seed_material}")
    forbidden = rng.sample(FORBIDDEN_FAMILIES, k=3)
    forbidden_names = [f["name"] for f in forbidden]
    if not verbose:
        lines = "\n".join(
            f"- **{f['name']}**：{FORBIDDEN_DETECT_COMPACT.get(f['name'], f['desc'])}"
            for f in forbidden
        )
        return (
            "**本次禁用变换族**（任一方法命中 → `forbidden_family` FAIL）：\n"
            f"{lines}\n"
            "换用 strategy-catalog combo 其他维。",
            forbidden_names,
        )

    lenses = rng.sample(RUNTIME_LENSES, k=3)
    constraints = rng.sample(RUNTIME_CONSTRAINTS, k=2)
    invent_n = rng.choice([6, 7, 8])
    lns = "\n".join(f"- {t}" for t in lenses)
    cns = "\n".join(f"- {t}" for t in constraints)
    forbidden_block = "\n".join(
        f"  {i+1}. **{f['name']}**：{f['desc']}\n"
        f"     禁止写法举例：`{f['examples']}`\n"
        f"     替代方向：{f['instead']}"
        for i, f in enumerate(forbidden)
    )
    return (
        "**本次运行：自己发明变换手法（不要套用文档里的模式）**\n\n"
        f"variation-seed: {base_seed} · file: {seed_material}\n\n"
        "## ⛔ 本次禁止的变换族（随机选定，强制走不同路）\n\n"
        "**以下 3 种变换手法本次运行中完全禁用，一个方法都不能用：**\n\n"
        f"{forbidden_block}\n\n"
        "违反禁止族 = 监督不通过。必须用禁止族之外的手法。\n\n"
        "## 发明你自己的变换手册\n\n"
        f"- 针对本文件，在**禁止族之外**自己思考想出 {invent_n} 种变换手法，写进交付物并编号\n"
        "- 这些手法**不得直接来自 skill/patterns 文档的示例**（文档只用于理解什么算"
        "『实质变换』，不是模板）\n"
        "- 每种手法注明：它改变了 CFG / 调用图 / 数据流 的哪一部分\n"
        "- 然后把你自创的手法分配到各方法，连续方法不得用同一种\n\n"
        "## ⚠️ 拒绝第一直觉（反收敛核心规则）\n\n"
        "**对每个方法，你脑中最先想到的变换方式，其他 run 也一定会想到！**\n"
        "你必须：\n"
        "1. 对每个方法先想出 3 种可行变换\n"
        "2. **丢弃第 1 种**（最自然的那个 = 收敛源）\n"
        "3. 从第 2、3 种中选一种使用\n\n"
        "本次思考视角（随机给定，用来把你的发明推向不同方向）：\n"
        f"{lns}\n\n"
        "本次自我约束（随机给定，强制你跳出惯性现场想新办法）：\n"
        f"{cns}\n\n"
        "注意：视角、约束和禁止族共同作用——逼你走出「最自然」的那条路。\n\n"
        "## ⚠️ 同构变换 = 假变换（编译后完全等价，脚本自动拦截）\n\n"
        "以下变换看起来不同但编译后一样，**脚本归一化后骨架 100% 相同 → 判为 baseline_method_copy**：\n"
        "- `guard let x = y else { return } … use(x)` ↔ `if let x = y { use(x) }` — **同构**\n"
        "- `switch status { case \"a\": … case \"b\": … }` ↔ `if status == \"a\" { … } else if status == \"b\" { … }` — **同构**\n"
        "- `let v = expr; use(v)` ↔ `use(expr)` — **同构**（v 仅用一次时）\n\n"
        "v5 实测：`ko_webScriptLogPurchase` 的 5/10 runs 全部把 guard 改成嵌套 if-let → maxXsim=100%。\n"
        "v5 实测：`ko_webOpenPurchaseResult` 的 4/10 runs 全部把 switch 改成 if-chain → maxXsim=100%。\n"
        "**如果你的变换只是换了控制流关键字（guard↔if、switch↔if-chain），那不是变换。必须改数据流/调用图/方法边界。**"
    ), forbidden_names


_STANDALONE_FORBIDDEN_LINE = re.compile(r"^// forbidden:\s*.+\n?", re.MULTILINE)


def stamp_file_forbidden_header(path: Path, families: list[str]) -> None:
    """脚本落盘本文件禁止族（不依赖 agent 手写）；扫描以该行为准。"""
    if not families or not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    line = f"// forbidden: {', '.join(families)}\n"
    # 只替换独立 `// forbidden:`，不动 metadata 里的 `//   forbidden:`
    text = _STANDALONE_FORBIDDEN_LINE.sub("", text, count=1)
    if text.startswith(line):
        return
    path.write_text(line + text, encoding="utf-8")


def ensure_file_forbidden_stamped(
    layout: RepoLayout, filename: str, variation_seed: int
) -> list[str]:
    """派生并写入本文件 `// forbidden:`，返回族名列表。"""
    _, names = build_runtime_variation_block(filename, variation_seed)
    stamp_file_forbidden_header(layout.core / filename, names)
    return names


def build_file_refactor_prompt(
    layout: RepoLayout,
    filename: str,
    variation_seed: int = 0,
    *,
    lite: bool = False,
    batch_filenames: list[str] | None = None,
    verbose_prompt: bool = False,
) -> str:
    core_file = layout.core / filename
    core_rel = path_for_prompt(core_file, layout.git_root)
    skill = path_for_prompt(layout.skill, layout.git_root)
    baseline = f"git show HEAD:{core_rel}"
    variation_block = ""
    if not lite:
        variation_block, _ = build_runtime_variation_block(
            filename, variation_seed, verbose=verbose_prompt
        )
    horizontal_block = build_horizontal_briefing_block(layout, filename)
    peer_combo_block = build_peer_combo_briefing_block(layout, filename)
    only_methods = _baseline_method_names(layout, filename)
    intra_block = ""
    if batch_filenames:
        intra_block = build_intra_batch_combo_briefing(
            current_file=filename,
            batch_files=batch_filenames,
            core_dir=layout.core,
            only_methods=only_methods,
        )
    context_blocks: list[str] = []
    contract_block = build_refactor_script_contract_block(
        layout, filename, compact=not verbose_prompt
    )
    if contract_block:
        context_blocks.append(contract_block)
    if variation_block:
        context_blocks.append(variation_block)
    if horizontal_block:
        context_blocks.append(horizontal_block)
    if peer_combo_block:
        context_blocks.append(peer_combo_block)
    if intra_block:
        context_blocks.append(intra_block)
    context = "\n\n".join(context_blocks)

    prompt = textwrap.dedent(
        f"""
        ### Task: refactor {filename}

        **只改** {core_rel} · **基线** `{baseline}` · combo 配方见 {skill}/strategy-catalog.md

        {context}

        **要求**：先读文件头 `// forbidden:`（**本文件**禁用族，脚本已写入，零命中）→ 脑中选 combo → **每个** `ko_*`（含新拆 helper）体首行 `// combo:` → 编码；
        连续方法 B 不同、(B,D,E) 同文件不重复；同名方法避开上表 peer/batch combo 与 (B,D)；三元密集方法全文件 ≤6；闭包包裹单调用全文件 ≤2；**闭包内 ko_* 须 self.**。
        **禁止**：stdout 报告/表格；guard↔if / switch↔if-chain 同构；仅改名换皮；`_ = expr`；
        无副作用计算岛、常量 opaque predicate、`Int.min` 门闩、`MemoryLayout` 混淆、Mix/Acc/Li 模板。
        新增计算必须连接 baseline 业务返回值、状态写入、调用参数或回调结果。
        **勿删/改** 文件头 `// forbidden:` 行。

        {AGENT_NO_REPORT_RULE}

        **交付**：已保存 {filename}
        """
    ).strip()
    return prompt


def build_review_prompt(
    layout: RepoLayout,
    filename: str,
    violations: list[SkillViolation],
    *,
    fast: bool = False,
) -> str:
    """合并审查 prompt：仅修脚本列出的违规（快速路径，一趟）。"""
    skill = path_for_prompt(layout.skill, layout.git_root)
    core_rel = path_for_prompt(layout.core / filename, layout.git_root)
    baseline = f"git show HEAD:{core_rel}"
    catalog = f"{skill}/strategy-catalog.md"
    horizontal = f"{skill}/horizontal-diversity.md"
    if violations:
        issues = "\n".join(f"- [{v.rule}] L{v.line}: {v.message}" for v in violations)
    else:
        issues = "（无）"

    horizontal_block = ""
    if any(
        v.rule.startswith("horizontal_")
        or v.rule.startswith("baseline_method")
        for v in violations
    ):
        horizontal_block = textwrap.dedent(
            f"""
            **骨架类 FAIL 修法**：只改违规方法；**换 B 或 C 结构族**（如 closure_route→string_plan、jobs_queue→prep_exec，见 {horizontal} §结构族 / catalog §高风险）。
            **禁止** guard↔if、改 binding 名、从 peer checkout 整方法。
            """
        ).strip()

    peer_combo_block = ""
    if any(
        v.rule.startswith("combo")
        or v.rule.startswith("horizontal_")
        or v.rule == "missing_combo_comment"
        for v in violations
    ):
        peer_combo_block = build_peer_combo_briefing_block(layout, filename)

    return textwrap.dedent(
        f"""
        ### Task: 审查 {filename}（仅修下列项）

        只改 {core_rel}；**只动违规方法**；基线 `{baseline}`

        **违规**：
        {issues}

        {horizontal_block}

        {peer_combo_block}

        修法：combo/配额 → {catalog} 换 B/D（优先）；KoAst 项 → {skill}/koast-friendly.md；禁 guard↔if、改名换皮、新增类型/enum。

        **REVIEW: PASS 无效**：上述违规未清零前**必须改代码**；不得因文件末已有 REVIEW: PASS 而跳过。

        {AGENT_NO_REPORT_RULE}

        **交付**：已保存 {filename} + `REVIEW: PASS` 或 `REVIEW: FAIL`（仅脚本 0 违规后可写 PASS）
        """
    ).strip()


_REVIEW_MARKER_RE = re.compile(
    r"^\s*//?\s*REVIEW:\s*(PASS|FAIL)\s*$", re.MULTILINE | re.IGNORECASE
)


def strip_review_markers(layout: RepoLayout, filenames: list[str]) -> None:
    """派 review agent 前清除旧 REVIEW 标记，避免 agent 误认已通过。"""
    for name in filenames:
        path = layout.core / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        new = _REVIEW_MARKER_RE.sub("", text).rstrip() + "\n"
        if new != text:
            path.write_text(new, encoding="utf-8")


def collect_script_hard_violations(
    layout: RepoLayout, filenames: list[str], *, parallel: int = 1
) -> dict[str, list[SkillViolation]]:
    all_hits = collect_skill_violations(layout, filenames, parallel=parallel)
    return {
        name: [v for v in hits if v.rule in SCRIPT_HARD_RULES]
        for name, hits in all_hits.items()
        if any(v.rule in SCRIPT_HARD_RULES for v in hits)
    }


def run_script_hard_gate(
    layout: RepoLayout,
    filenames: list[str],
    *,
    label: str,
    parallel: int = 1,
) -> int:
    """脚本硬门禁：有违规则 FAIL（用于提交前最后一道拦截）。"""
    by_file = collect_script_hard_violations(
        layout, filenames, parallel=parallel
    )
    if not by_file:
        print(f"    ✓ {label} 通过")
        return 0
    total = sum(len(hits) for hits in by_file.values())
    print(f"\n    FAIL: {label} 未通过（{total} 条硬规则违规）:")
    for name, hits in sorted(by_file.items()):
        print(format_skill_report(hits, name))
    return 1


def _forbidden_families_for_path(
    path: Path, *, fallback: list[str] | None = None
) -> list[str] | None:
    """逐文件读 `// forbidden:`；无头时才回退 fallback（不再用 Core 首文件冒充全局）。"""
    if path.is_file():
        try:
            fam = parse_forbidden_families(path.read_text(encoding="utf-8"))
        except OSError:
            fam = []
        if fam:
            return fam
    return fallback or None


def _collect_one_skill_file(
    layout: RepoLayout,
    name: str,
    *,
    forbidden: list[str] | None,
    peer_ctx: PeerContext | None,
    batch_filenames: list[str] | None,
    combo_locked_registry: dict[str, dict[str, str]] | None = None,
) -> tuple[str, list[SkillViolation]]:
    path = layout.core / name
    baseline = _cached_baseline(layout, name)
    peer_sources = _cached_peer_sources(layout, name, peer_ctx)
    horizontal_cfg = peer_ctx.cfg if peer_ctx is not None else None
    intra_prior = _intra_prior_files_for(name, batch_filenames)
    hits = skill_scan_file(
        path,
        baseline=baseline,
        forbidden_families=_forbidden_families_for_path(path, fallback=forbidden),
        peer_sources=peer_sources,
        horizontal_cfg=horizontal_cfg,
        intra_batch_prior_files=intra_prior or None,
        core_dir=layout.core,
        combo_locked_registry=combo_locked_registry,
    )
    return name, hits


def collect_skill_violations(
    layout: RepoLayout,
    filenames: list[str],
    *,
    parallel: int = 1,
    batch_filenames: list[str] | None = None,
) -> dict[str, list[SkillViolation]]:
    if not filenames:
        return {}
    # fallback 仅用于尚无文件头的中间态；有头时 _collect_one 会覆盖为逐文件
    forbidden = _cached_forbidden(layout)
    peer_ctx = _ACTIVE_PEER_CONTEXT
    combo_locked_registry = load_combo_locked_registry(layout.log_dir)
    out: dict[str, list[SkillViolation]] = {}
    workers = min(max(1, parallel), len(filenames))
    if workers <= 1:
        for name in filenames:
            _, hits = _collect_one_skill_file(
                layout,
                name,
                forbidden=forbidden,
                peer_ctx=peer_ctx,
                batch_filenames=batch_filenames,
                combo_locked_registry=combo_locked_registry,
            )
            if hits:
                blocking, soft = _partition_koast_soft_skill(hits)
                _log_koast_sdk_soft(name, soft)
                if blocking:
                    out[name] = blocking
        return out
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                _collect_one_skill_file,
                layout,
                name,
                forbidden=forbidden,
                peer_ctx=peer_ctx,
                batch_filenames=batch_filenames,
                combo_locked_registry=combo_locked_registry,
            )
            for name in filenames
        ]
        for fut in as_completed(futures):
            name, hits = fut.result()
            if hits:
                blocking, soft = _partition_koast_soft_skill(hits)
                _log_koast_sdk_soft(name, soft)
                if blocking:
                    out[name] = blocking
    return out


def _print_autofix_results(changed: dict[str, dict[str, int]]) -> None:
    for name, stats in sorted(changed.items()):
        detail = ", ".join(f"{rule}×{count}" for rule, count in stats.items())
        print(f"    ✓ 自动修复 {name}: {detail}")


def _try_autofix_files(
    layout: RepoLayout,
    filenames: list[str],
    *,
    dry_run: bool,
) -> bool:
    if dry_run:
        return False
    paths = [layout.core / name for name in filenames]
    changed = apply_autofix_files(paths)
    if not changed:
        return False
    _print_autofix_results(changed)
    return True


def _run_compliance_gate(
    *,
    title: str,
    layout: RepoLayout,
    filenames: list[str],
    collect: Any,
    format_violations: Any,
    build_fix_prompt: Any,
    log_prefix: str,
    agent_label: str,
    max_rounds: int,
    no_fix: bool,
    dry_run: bool,
    parallel: int = 1,
    parallel_scan: int = 1,
    initial_autofix: bool = True,
    autofix_max_rounds: int = COMPLIANCE_AUTOFIX_MAX_ROUNDS,
) -> int:
    """先自动修复可确定性问题，剩余违规派 agent 修复，通过后进入下一阶段。"""
    print(f"\n==> {title}")

    all_names = list(filenames)
    dirty = set(all_names)

    def _scan(names: list[str]) -> dict[str, Any]:
        if parallel_scan > 1 and collect is collect_skill_violations:
            return collect(layout, names, parallel=parallel_scan)
        return collect(layout, names)

    def _scan_dirty() -> dict[str, Any]:
        if not dirty:
            return {}
        return _scan(sorted(dirty))

    if initial_autofix and not dry_run and not no_fix:
        _try_autofix_files(layout, all_names, dry_run=dry_run)

    for _ in range(autofix_max_rounds):
        by_file = _scan_dirty()
        dirty -= {n for n in dirty if n not in by_file}
        if not by_file:
            print("    ✓ 通过")
            return 0
        if dry_run or no_fix:
            break
        if _try_autofix_files(layout, list(by_file.keys()), dry_run=dry_run):
            dirty = set(by_file.keys())
            continue
        break

    for round_idx in range(1, max_rounds + 1):
        by_file = _scan_dirty()
        dirty -= {n for n in dirty if n not in by_file}
        if not by_file:
            print(f"    ✓ 通过（第 {round_idx} 轮前已无违规）")
            return 0

        print(f"\n    第 {round_idx}/{max_rounds} 轮 — {len(by_file)} 个文件有违规:")
        for name, hits in sorted(by_file.items()):
            print(format_violations(hits, name))

        if dry_run or no_fix:
            return 1

        if log_prefix == "review" and not dry_run:
            strip_review_markers(layout, list(by_file.keys()))

        if _try_autofix_files(layout, list(by_file.keys()), dry_run=dry_run):
            dirty = set(by_file.keys())
            by_file = _scan_dirty()
            dirty -= {n for n in dirty if n not in by_file}
            if not by_file:
                print(f"    ✓ 自动修复后通过（第 {round_idx} 轮）")
                return 0
            print(f"    仍剩 {len(by_file)} 个文件需 agent 修复…")

        def _fix_one(name: str, hits: Any) -> tuple[str, int]:
            prompt = build_fix_prompt(layout, name, hits)
            log = layout.log_dir / f"{log_prefix}_r{round_idx}_{name.replace('.swift', '')}.log"
            fix_idle = (
                AGENT_REVIEW_IDLE_TIMEOUT_SECS
                if log_prefix == "review"
                else None
            )
            rc = run_agent_prompt(
                layout,
                prompt,
                log,
                dry_run,
                f"{agent_label} {name}",
                idle_timeout=fix_idle,
            )
            return name, rc

        workers = min(max(1, parallel), len(by_file))
        if workers <= 1:
            for name, hits in sorted(by_file.items()):
                name, rc = _fix_one(name, hits)
                if rc != 0:
                    print(f"    ⚠ agent 修复 {name} 退出码 {rc}，继续下一轮扫描")
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {
                    pool.submit(_fix_one, name, hits): name
                    for name, hits in sorted(by_file.items())
                }
                for fut in as_completed(futures):
                    name, rc = fut.result()
                    if rc != 0:
                        print(f"    ⚠ agent 修复 {name} 退出码 {rc}，继续下一轮扫描")
                    else:
                        print(f"    完成: {name}")

        dirty = set(by_file.keys())
        by_file = _scan_dirty()
        dirty -= {n for n in dirty if n not in by_file}
        if not by_file:
            print(f"    ✓ agent 修复后通过（第 {round_idx} 轮）")
            return 0

    by_file = _scan_dirty()
    if by_file:
        print(f"\n    FAIL: 仍有 {len(by_file)} 个文件未通过")
        phase = (
            "1.1-review"
            if log_prefix == "review"
            else "1.5-koast"
            if log_prefix.startswith("koast")
            else log_prefix
        )
        for name, hits in sorted(by_file.items()):
            record_pipeline_failure(
                phase, name, "gate_fail", f"{len(hits)} violations remaining"
            )
        return 1
    return 0


def run_fast_file_review(
    layout: RepoLayout,
    filenames: list[str],
    *,
    max_rounds: int = 1,
    no_fix: bool,
    dry_run: bool,
    parallel: int = 1,
) -> int:
    """逐方法路径：autofix + 统一 scan（skill+KoAst+combo）；0 违规不派 agent。"""
    print(f"\n==> 阶段 1.1 · 统一脚本复核（skill + KoAst + combo）")
    if not dry_run and not no_fix:
        _try_autofix_files(layout, filenames, dry_run=dry_run)
    by_file = collect_skill_violations(
        layout, filenames, parallel=max(1, parallel)
    )
    if not by_file:
        print("    ✓ 脚本审查通过（0 违规）")
        return 0
    if dry_run or no_fix:
        for name, hits in sorted(by_file.items()):
            print(format_skill_report(hits, name))
        return 1
    return _run_compliance_gate(
        title=f"阶段 1.1 · 定向修复（{len(by_file)} 个文件有违规）",
        layout=layout,
        filenames=list(by_file.keys()),
        collect=collect_skill_violations,
        format_violations=format_skill_report,
        build_fix_prompt=lambda layout, filename, violations: build_review_prompt(
            layout, filename, violations, fast=True
        ),
        log_prefix="review",
        agent_label="review",
        max_rounds=max_rounds,
        no_fix=no_fix,
        dry_run=dry_run,
        parallel=parallel,
        parallel_scan=max(1, parallel),
        initial_autofix=False,
        autofix_max_rounds=2,
    )


def run_review_gate(
    layout: RepoLayout,
    filenames: list[str],
    *,
    max_rounds: int,
    no_fix: bool,
    dry_run: bool,
    parallel: int = 1,
    title: str | None = None,
    fast: bool = False,
) -> int:
    """合并审查门禁（脚本优先：0 违规不派 agent；有违规快速定向修）。"""
    gate_title = title or (
        "阶段 1.1 · 快速审查（仅修脚本违规）"
        if fast
        else "阶段 1.1 · 重构审查门禁（脚本 autofix → agent 核验+定向修）"
    )

    def _build_prompt(
        layout: RepoLayout, filename: str, violations: list[SkillViolation]
    ) -> str:
        return build_review_prompt(layout, filename, violations, fast=fast)

    return _run_compliance_gate(
        title=gate_title,
        layout=layout,
        filenames=filenames,
        collect=collect_skill_violations,
        format_violations=format_skill_report,
        build_fix_prompt=_build_prompt,
        log_prefix="review",
        agent_label="review",
        max_rounds=max_rounds,
        no_fix=no_fix,
        dry_run=dry_run,
        parallel=parallel,
        parallel_scan=max(1, parallel),
    )


def run_koast_gate(
    layout: RepoLayout,
    filenames: list[str],
    *,
    max_rounds: int,
    no_fix: bool,
    dry_run: bool,
    parallel: int = 1,
) -> int:
    return _run_compliance_gate(
        title="阶段 1.5 · KoAst 标准化门禁（自动修复 → agent → 下一步）",
        layout=layout,
        filenames=filenames,
        collect=collect_koast_violations,
        format_violations=format_report,
        build_fix_prompt=build_koast_fix_prompt,
        log_prefix="koast_fix",
        agent_label="koast",
        max_rounds=max_rounds,
        no_fix=no_fix,
        dry_run=dry_run,
        parallel=parallel,
    )


def run_koast_repair(
    layout: RepoLayout,
    filenames: list[str],
    *,
    dry_run: bool,
    no_fix: bool,
    max_rounds: int = 2,
    title: str = "KoAst 补修（编译后）",
    parallel: int = 1,
) -> int:
    """编译修复后或流水线末尾的 KoAst 兜底：自动修复 → agent。"""
    return _run_compliance_gate(
        title=title,
        layout=layout,
        filenames=filenames,
        collect=collect_koast_violations,
        format_violations=format_report,
        build_fix_prompt=build_koast_fix_prompt,
        log_prefix="koast_repair",
        agent_label="koast repair",
        max_rounds=max_rounds,
        no_fix=no_fix,
        dry_run=dry_run,
        parallel=parallel,
    )


def build_koast_fix_prompt(
    layout: RepoLayout, filename: str, violations: list[KoAstViolation]
) -> str:
    skill = path_for_prompt(layout.skill, layout.git_root)
    core_rel = path_for_prompt(layout.core / filename, layout.git_root)
    issues = "\n".join(f"- [{v.rule}] L{v.line}: {v.message}" for v in violations)
    return textwrap.dedent(
        f"""
        ### Task: KoAst 标准化修复 {filename}（仅改形态，逻辑等价）

        约束：读 {skill}/koast-friendly.md 全文；只允许修改 {core_rel}
        禁止 xcodebuild；禁止改其它文件。

        `python3 koast_validate.py` / run.py 阶段 1.5 检出以下问题，须全部消除：

        {issues}

        修复原则：
        - SDK：ko_adjustInit 内 local closure + launch()；ko_registerAnalytics 内 FB 保持 inline
        - 元组返回 → 多个单值 ko_* 方法；inout 参数 → 返回新字典/数组
        - manual_control_flow：去掉 route/flag/phase 载体+dispatch，恢复自然 if/guard/switch 或拆子方法
        - closure_missing_self：闭包内所有 ko_* 改 self.ko_*()
        - 保持 ko_ 方法名、字面量、ko_set 键不变

        {AGENT_NO_REPORT_RULE}

        交付：已保存的 {filename}（不要输出修复说明到 stdout）
        """
    ).strip()


def collect_koast_violations(
    layout: RepoLayout, filenames: list[str]
) -> dict[str, list[KoAstViolation]]:
    out: dict[str, list[KoAstViolation]] = {}
    for name in filenames:
        path = layout.core / name
        hits = scan_file(path)
        if not hits:
            continue
        blocking, soft = _partition_koast_soft_ast(hits)
        _log_koast_sdk_soft_ast(name, soft)
        if blocking:
            out[name] = blocking
    return out


def build_compile_fix_prompt(layout: RepoLayout, filename: str, error_excerpt: str) -> str:
    skill = path_for_prompt(layout.skill, layout.git_root)
    core_rel = path_for_prompt(layout.core / filename, layout.git_root)
    return textwrap.dedent(
        f"""
        ### Task: 修复 {filename} 的 xcodebuild 编译错误（仅编译，不改逻辑）

        约束：读 {skill}/SKILL.md 与 {skill}/koast-friendly.md
        只允许修改：{core_rel}

        xcodebuild error 摘录：
        ```
        {error_excerpt.strip()}
        ```

        要求：只修编译 error；不要运行 xcodebuild。

        **KoAst 编译修复铁律（修完须满足，否则后续门禁 FAIL）**：
        - 闭包 / `DispatchQueue` / `append {{` 内调用 `ko_*` **必须**写 `self.ko_*()`
        - 方法体内直接调用 `ko_*()` **不需要** `self.`

        **Swift 典型坏写法（修编译时禁止再引入）**：
        - `String.withUTF8` **mutating**：禁 `let s.withUTF8`、禁 `\"x\".withUTF8`、禁 `s = s.withUTF8 {{ return s }}`
        - **禁 `_ = expr` / `let _ = expr`**（`discard_binding`）
        - **禁无副作用计算岛**：局部算术/分支/循环/指针 probe 的结果未进入业务返回值、状态写入、调用参数或回调结果
        - **禁常量 opaque predicate、Int.min 门闩、MemoryLayout 混淆、Mix/Acc/Li 模板**
        - 局部绑定禁 `@escaping`：`let work: () -> Void = {{ … }}`（勿 `let work: @escaping …`）
        - 禁自赋值 `x = x`；`#selector` 目标须 `@objc`，否则直接调方法
        """
    ).strip()


def build_final_review_prompt(layout: RepoLayout, branch_name: str) -> str:
    """已弃用 agent 复审；保留供 --dry-run 打印。实际阶段 4 走脚本硬门禁。"""
    skill = path_for_prompt(layout.skill, layout.git_root)
    files = ", ".join(layout.cfg.refactor_files)
    return textwrap.dedent(
        f"""
        （阶段 4 已改为脚本硬门禁，不派 agent。）
        分支：{branch_name}；文件：{files}；skill：{skill}/refactor-review.md §六
        """
    ).strip()


def _read_log_tail(log_path: Path, max_bytes: int = 8192) -> str:
    try:
        size = log_path.stat().st_size
        if size <= 0:
            return ""
        with log_path.open("rb") as f:
            f.seek(max(0, size - max_bytes))
            return f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def _log_shows_reconnect(tail: str) -> bool:
    return any(m in tail for m in _AGENT_RECONNECT_MARKERS)


def _log_shows_fatal_agent_error(tail: str) -> str | None:
    for m in _AGENT_FATAL_MARKERS:
        if m in tail:
            return m
    return None


def _log_shows_retriable_agent_error(tail: str) -> bool:
    if _log_shows_fatal_agent_error(tail):
        return False
    return any(m in tail for m in _AGENT_RETRIABLE_MARKERS)


def _wait_agent_with_watchdog(
    proc: subprocess.Popen[str],
    log_path: Path,
    *,
    total_timeout: int,
    idle_timeout: int,
    idle_after_reconnect: int,
    label: str,
) -> tuple[int | None, str]:
    """监控 agent 子进程：总时长上限 + 日志停滞检测。返回 (exit_code, reason)。"""
    start = time.monotonic()
    last_size = log_path.stat().st_size if log_path.exists() else 0
    last_growth = start
    last_heartbeat = start

    while proc.poll() is None:
        now = time.monotonic()
        elapsed = now - start
        if elapsed >= total_timeout:
            _terminate_process_tree(proc)
            return None, "timeout"

        try:
            size = log_path.stat().st_size
        except OSError:
            size = last_size

        if size > last_size:
            last_size = size
            last_growth = now

        if now - last_heartbeat >= AGENT_HEARTBEAT_INTERVAL_SECS:
            idle_s = int(now - last_growth)
            print(
                f"    … agent 运行中 [{label}] "
                f"{int(elapsed // 60)}m{int(elapsed % 60):02d}s "
                f"log={_format_log_size(last_size)} idle={idle_s}s",
                flush=True,
            )
            last_heartbeat = now

        tail = _read_log_tail(log_path)
        fatal = _log_shows_fatal_agent_error(tail)
        if fatal:
            _terminate_process_tree(proc)
            return proc.returncode, f"fatal:{fatal}"

        idle_limit = (
            idle_after_reconnect if _log_shows_reconnect(tail) else idle_timeout
        )
        if now - last_growth >= idle_limit:
            _terminate_process_tree(proc)
            reason = "stall_reconnect" if idle_limit <= idle_after_reconnect else "stall"
            return None, reason

        time.sleep(AGENT_POLL_INTERVAL_SECS)

    return proc.returncode, "ok"


def _record_agent_failure(label: str, reason: str, detail: str = "") -> None:
    record_pipeline_failure(_agent_phase_from_label(label), label, reason, detail)


def run_agent_prompt(
    layout: RepoLayout,
    prompt: str,
    log_path: Path,
    dry_run: bool,
    label: str,
    *,
    workspace: Path | None = None,
    cwd: Path | None = None,
    model: str | None = None,
    timeout: int | None = None,
    idle_timeout: int | None = None,
) -> int:
    layout.log_dir.mkdir(parents=True, exist_ok=True)
    ws = workspace or layout.git_root
    run_cwd = cwd or ws
    print(f"\n==> agent [{label}] → log: {log_path}")
    if workspace and workspace != layout.git_root:
        print(f"    workspace: {ws}")
    if dry_run:
        print(f"    [dry-run] prompt 前 100 字: {prompt[:100]}…")
        return 0

    effective_timeout = timeout if timeout is not None else AGENT_TIMEOUT_SECS
    effective_idle = idle_timeout if idle_timeout is not None else AGENT_IDLE_TIMEOUT_SECS
    max_attempts = 1 + AGENT_TIMEOUT_RETRIES
    attempt = 0
    while attempt < max_attempts:
        attempt += 1
        if attempt > 1:
            print(f"    ↻ 第 {attempt}/{max_attempts} 次重试 [{label}]（不 restore，保留当前改动）")
            if AGENT_RETRY_BACKOFF_SECS > 0:
                time.sleep(AGENT_RETRY_BACKOFF_SECS)
        header = f"# {label} (attempt {attempt}/{max_attempts})\n\n{prompt}\n\n---\n\n"
        log_path.write_text(header, encoding="utf-8")
        args = _build_agent_argv(workspace=ws, prompt=prompt, model=model)
        if not _cursor_api_key():
            print(f"    ✗ 未设置 CURSOR_API_KEY，agent 可能走 OAuth/keychain 失败 [{label}]")

        key_rotated = False
        rc: int | None = None
        reason = "ok"
        # CURSOR_API_KEY 时仅短暂锁 spawn，等待在锁外 → 真正文件并行。
        # （旧逻辑锁住全程会把 --parallel N 退化成串行。）
        with log_path.open("a", encoding="utf-8", buffering=1) as logf:
            with _AGENT_SPAWN_LOCK:
                proc = subprocess.Popen(
                    args,
                    cwd=run_cwd,
                    stdout=logf,
                    stderr=subprocess.STDOUT,
                    text=True,
                    start_new_session=True,
                    env=_agent_subprocess_env(),
                )
                _register_process(proc)
            try:
                rc, reason = _wait_agent_with_watchdog(
                    proc,
                    log_path,
                    total_timeout=effective_timeout,
                    idle_timeout=effective_idle,
                    idle_after_reconnect=AGENT_IDLE_AFTER_RECONNECT_SECS,
                    label=label,
                )
            finally:
                _unregister_process(proc)
            logf.flush()

            if reason == "timeout":
                elapsed_min = effective_timeout / 60
                print(f"    ⏰ agent 总超时（{elapsed_min:.0f} 分钟）[{label}]")
                logf.write(
                    f"\n\n--- TIMEOUT after {effective_timeout}s (attempt {attempt}) ---\n"
                )
            elif reason == "stall":
                idle_min = effective_idle / 60
                print(
                    f"    ⏰ agent 日志 {idle_min:.0f} 分钟无增长 [{label}]"
                    f"（若 log 长期仅 header，检查 agent 输出格式）"
                )
                logf.write(
                    f"\n\n--- STALL idle>{effective_idle}s (attempt {attempt}) ---\n"
                )
            elif reason == "stall_reconnect":
                idle_min = AGENT_IDLE_AFTER_RECONNECT_SECS / 60
                print(
                    f"    ⏰ agent 重连卡住（{idle_min:.0f} 分钟无新输出，Connection lost）[{label}]"
                )
                logf.write(
                    f"\n\n--- STALL reconnect idle>{AGENT_IDLE_AFTER_RECONNECT_SECS}s "
                    f"(attempt {attempt}) ---\n"
                )
            elif reason.startswith("fatal:"):
                marker = reason.split(":", 1)[1]
                tail_fatal = _read_log_tail(log_path)
                if _log_shows_key_exhausted(tail_fatal) and _rotate_cursor_api_key():
                    logf.write(
                        f"\n\n--- KEY_ROTATE after {marker} (attempt {attempt}) ---\n"
                    )
                    attempt = 0
                    key_rotated = True
                else:
                    print(f"    ✗ agent 不可恢复错误（{marker}）[{label}]")
                    logf.write(f"\n\n--- FATAL: {marker} (attempt {attempt}) ---\n")
                    _record_agent_failure(label, "fatal", marker)
                    return 1

        if key_rotated:
            continue

        tail = _read_log_tail(log_path)
        if reason in ("timeout", "stall", "stall_reconnect"):
            if attempt < max_attempts:
                continue
            print(f"    ✗ 超时/卡住重试已耗尽（{max_attempts} 次）[{label}] → 跳过，继续下一项")
            _record_agent_failure(
                label,
                reason,
                f"重试耗尽 {max_attempts} 次; log={log_path.name}",
            )
            return -1

        if rc != 0:
            print(f"    ⚠ agent 退出码 {rc}")
            if any(m in tail for m in _AGENT_AUTH_MARKERS):
                print(
                    f"    ✗ agent 鉴权失败 [{label}]"
                    "（请确认 CURSOR_API_KEY；并行时建议 parallel=1）"
                )
                if _rotate_cursor_api_key():
                    attempt = 0
                    continue
                if attempt < max_attempts:
                    print(f"    ↺ 鉴权重试 [{label}]")
                    if AGENT_AUTH_RETRY_BACKOFF_SECS > 0:
                        time.sleep(AGENT_AUTH_RETRY_BACKOFF_SECS)
                    continue
                _record_agent_failure(label, "auth_fail", f"exit={rc}")
                return 1
            if attempt < max_attempts and _log_shows_retriable_agent_error(tail):
                print(f"    ↺ 检测到可恢复网络错误，重试 [{label}]")
                continue
            _record_agent_failure(label, "exit_code", str(rc))
        else:
            print("    ✓ agent 完成")
        return rc if rc is not None else 1
    _record_agent_failure(label, "stall", "未知失败")
    return -1


_METADATA_HEADER_RE = re.compile(
    r"^// ai-refactor metadata\n(?://   .+\n)+\n?",
    re.MULTILINE,
)


def format_local_dt(dt: datetime) -> str:
    """格式化为本地时区时间，含偏移量（如 +08:00）。"""
    local = dt.astimezone()
    tz = local.strftime("%z")
    if len(tz) == 5:
        tz = f"{tz[:3]}:{tz[3:]}"
    return f"{local.strftime('%Y-%m-%d %H:%M:%S')} {tz}"


def format_elapsed(secs: float) -> str:
    total = int(secs)
    hours, rem = divmod(total, 3600)
    mins, s = divmod(rem, 60)
    if hours:
        return f"{hours}h{mins:02d}m{s:02d}s"
    return f"{mins}m{s:02d}s"


@dataclass
class PipelineFailure:
    time: str
    phase: str
    target: str
    reason: str
    detail: str = ""


_PIPELINE_FAILURES: list[PipelineFailure] = []
_PIPELINE_FAILURE_LOCK = threading.Lock()
_ACTIVE_FAILURE_LOG: Path | None = None


def init_failure_log(path: Path | None) -> None:
    global _ACTIVE_FAILURE_LOG
    with _PIPELINE_FAILURE_LOCK:
        _PIPELINE_FAILURES.clear()
    _ACTIVE_FAILURE_LOG = path


def record_pipeline_failure(
    phase: str, target: str, reason: str, detail: str = ""
) -> None:
    entry = PipelineFailure(
        time=format_local_dt(datetime.now().astimezone()),
        phase=phase,
        target=target,
        reason=reason,
        detail=detail,
    )
    with _PIPELINE_FAILURE_LOCK:
        _PIPELINE_FAILURES.append(entry)
    msg = f"    ✗ FAIL [{phase}] {target}: {reason}"
    if detail:
        msg += f" — {detail}"
    print(msg, flush=True)


def flush_failure_log(*paths: Path | None) -> int:
    with _PIPELINE_FAILURE_LOCK:
        entries = list(_PIPELINE_FAILURES)
    if not entries:
        return 0
    lines = ["time\tphase\ttarget\treason\tdetail"]
    for e in entries:
        lines.append(
            f"{e.time}\t{e.phase}\t{e.target}\t{e.reason}\t{e.detail.replace(chr(9), ' ')}"
        )
    text = "\n".join(lines) + "\n"
    seen: set[Path] = set()
    for raw in paths:
        if raw is None:
            continue
        p = raw.resolve()
        if p in seen:
            continue
        seen.add(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return len(entries)


def _agent_phase_from_label(label: str) -> str:
    if label.startswith("review "):
        return "1.1-review"
    if label.startswith("koast"):
        return "1.5-koast"
    if "structure" in label.lower():
        return "1A-structure"
    if label.endswith(".swift"):
        return "1-refactor"
    return "agent"


@dataclass
class RefactorRunMeta:
    """重构流水线计时与元数据，提交前写入 Swift 文件头。"""

    variation_seed: int
    filenames: list[str]
    started_at: datetime
    agent_model: str | None = None
    forbidden_families: list[str] | None = None
    refactor_elapsed: float = 0.0
    fix_elapsed: float = 0.0
    _fix_t0: float | None = None

    def mark_refactor_done(self, refactor_secs: float) -> None:
        self.refactor_elapsed = refactor_secs
        self._fix_t0 = time.monotonic()

    def snapshot_fix_elapsed(self) -> float:
        if self._fix_t0 is None:
            return 0.0
        self.fix_elapsed = time.monotonic() - self._fix_t0
        return self.fix_elapsed


def stamp_refactor_metadata(
    layout: RepoLayout,
    meta: RefactorRunMeta,
    *,
    committed_at: datetime | None = None,
) -> None:
    """在第一个重构文件头部插入/更新元数据注释。"""
    if not meta.filenames:
        return
    target = layout.core / meta.filenames[0]
    if not target.is_file():
        return
    content = target.read_text(encoding="utf-8")
    content = _METADATA_HEADER_RE.sub("", content, count=1)

    lines = [
        "// ai-refactor metadata",
        f"//   started:   {format_local_dt(meta.started_at)}",
    ]
    if committed_at is not None:
        lines.append(f"//   committed: {format_local_dt(committed_at)}")
    lines.extend(
        [
            f"//   refactor:  {format_elapsed(meta.refactor_elapsed)}",
            f"//   fix:       {format_elapsed(meta.fix_elapsed)}",
            f"//   seed:      {meta.variation_seed}",
        ]
    )
    if meta.agent_model:
        lines.append(f"//   model:     {meta.agent_model}")
    lines.append(f"//   files:     {', '.join(meta.filenames)}")
    lines.append(f"//   timeout:   {AGENT_TIMEOUT_SECS}s")
    if meta.forbidden_families:
        lines.append(f"//   forbidden: {', '.join(meta.forbidden_families)}")
    lines.append("")

    target.write_text("\n".join(lines) + "\n" + content, encoding="utf-8")
    print(f"    ✓ 元数据已写入 {meta.filenames[0]} 头部")


def _autofix_closure_self_file(layout: RepoLayout, filename: str) -> int:
    """1B 每方法 agent 落盘后立刻补闭包 self.（确定性脚本，不派 agent）。"""
    stats = apply_autofix_file(layout.core / filename)
    return int(stats.get("closure_missing_self", 0))


def _combo_select_gate(
    layout: RepoLayout,
    *,
    filename: str,
    method_name: str,
    baseline_git: str,
    core_rel: str,
    skill: str,
    batch_tag: str,
    stem: str,
    idx: int,
    bindings: set[str],
    baseline_body: str,
    combo_block: str,
    intra_file_block: str,
    peer_sources: list[tuple[str, str]],
    intra_prior_files: list[str],
    dry_run: bool,
    agent_model: str | None,
) -> str | None:
    """有 peer/intra 同名 combo 时：AI 给 5 候选 → 脚本本地选最远合法 → 定稿。"""
    peer_combo_map = collect_peer_combos(peer_sources) if peer_sources else {}
    intra = (
        collect_combos_from_files(layout.core, intra_prior_files)
        if intra_prior_files
        else {}
    )
    entries = peer_combo_entries_for_method(
        method_name, peer_combos=peer_combo_map, intra_batch=intra
    )
    if not entries:
        return None

    draft_dir = layout.log_dir / "combo_draft"
    draft_dir.mkdir(parents=True, exist_ok=True)
    combo_draft = draft_dir / f"{batch_tag}_{stem}_m{idx:02d}_{method_name}.txt"
    draft_rel = path_for_prompt(combo_draft, layout.git_root)

    select_state = ComboSelectGateState()
    reject_notes: list[str] = []

    print(f"    → 1B-select combo（peer {len(entries)} 条）")

    while True:
        if dry_run:
            return None

        select_prompt = build_combo_select_prompt(
            core_rel=core_rel,
            skill=skill,
            baseline_git=baseline_git,
            filename=filename,
            method_name=method_name,
            combo_draft_rel=draft_rel,
            bindings=bindings,
            baseline_body=baseline_body,
            combo_avoidance_block=combo_block,
            intra_file_avoidance=intra_file_block,
            reject_notes=reject_notes or None,
        )
        select_log = layout.log_dir / f"{batch_tag}_{stem}_m{idx:02d}_{method_name}_combo.log"
        rc = run_agent_prompt(
            layout,
            select_prompt,
            select_log,
            dry_run,
            f"select {method_name}",
            model=agent_model,
        )
        if rc != 0:
            print(f"    ⚠ combo 选型 agent 失败，跳过闸门")
            return None

        text = combo_draft.read_text(encoding="utf-8") if combo_draft.is_file() else ""
        step = resolve_combo_select_from_draft(
            select_state,
            text,
            method_name=method_name,
            peer_entries=entries,
            draft_rel=draft_rel,
            filename=filename,
        )
        reject_notes = step.reject_notes

        if step.kind == "accepted":
            detail = ""
            if step.reject_notes:
                detail = f"（{step.reject_notes[0]}）"
            print(f"    ✓ combo 定稿 `{step.combo}`{detail}")
            if step.combo:
                record_combo_locked(
                    layout.log_dir, filename, method_name, step.combo
                )
            return step.combo

        if step.kind == "skip_gate":
            if select_state.agent_rounds > COMBO_SELECT_MAX_ROUNDS:
                print(
                    f"    ⚠ combo 选型已达 {COMBO_SELECT_MAX_ROUNDS} 轮上限，跳过闸门"
                )
            else:
                print(f"    ⚠ combo 选型 {COMBO_SELECT_MAX_DISTANCE_RETRIES} 次失败，跳过闸门")
            return None

        for msg in step.reject_notes:
            print(f"      {msg[:120]}")
        print(
            f"    ↻ combo 重选 {select_state.distance_attempts}/"
            f"{COMBO_SELECT_MAX_DISTANCE_RETRIES}"
        )


def run_method_by_method_refactor(
    layout: RepoLayout,
    filename: str,
    *,
    dry_run: bool,
    batch_tag: str,
    variation_seed: int,
    agent_model: str | None = None,
    method_fix_rounds: int = 0,
    skip_structure_a: bool = False,
    batch_filenames: list[str] | None = None,
    skip_method_scan: bool = True,
) -> int:
    """阶段 1A 文件级结构（可跳过）+ 阶段 1B 逐方法（prompt 内联 peer/combo 避让，默认不在此扫脚本）。"""
    if not dry_run:
        ensure_file_forbidden_stamped(layout, filename, variation_seed)
    baseline = read_core_baseline_source(layout, filename)
    if baseline is None:
        print(f"    ⚠ {filename} 无 Core_temp 基线，无法逐方法重构")
        return 1

    core_rel = path_for_prompt(layout.core / filename, layout.git_root)
    skill = path_for_prompt(layout.skill, layout.git_root)
    baseline_git = f"git show HEAD:{core_rel}"
    peer_ctx = _ACTIVE_PEER_CONTEXT
    peer_sources: list[tuple[str, str]] = []
    h_cfg: HorizontalDiversityConfig | None = None
    if peer_ctx is not None:
        peer_sources = resolve_peer_sources_for_file(layout, filename, peer_ctx)
        h_cfg = peer_ctx.cfg

    contract_block = build_refactor_script_contract_block(layout, filename, lite=True)
    stem = filename.replace(".swift", "")

    if skip_structure_a:
        print(f"\n==> 跳过阶段 1A · 文件级结构（--skip-structure-a）")
    else:
        print(f"\n==> 阶段 1A · 文件级结构 {filename}")
        struct_prompt = build_file_structure_refactor_prompt(
            core_rel=core_rel,
            skill=skill,
            baseline_git=baseline_git,
            filename=filename,
            contract_block=contract_block,
        )
        struct_log = layout.log_dir / f"{batch_tag}_{stem}_structure.log"
        rc = run_agent_prompt(
            layout, struct_prompt, struct_log, dry_run, f"structure {filename}", model=agent_model
        )
        if rc != 0:
            return rc

    current = (layout.core / filename).read_text(encoding="utf-8")
    cur_bodies = _extract_ko_method_bodies(current)
    base_bodies = _extract_ko_method_bodies(baseline)
    ordered = [m for m in baseline_method_order(baseline) if m in cur_bodies]
    ordered += sorted(
        (set(cur_bodies) - set(ordered)),
        key=lambda m: cur_bodies[m][0],
    )
    total = len(ordered)
    print(f"\n==> 阶段 1B · 逐方法重构 {filename}（{total} 个方法）")

    intra_prior_files: list[str] = []
    if batch_filenames and filename in batch_filenames:
        intra_prior_files = batch_filenames[: batch_filenames.index(filename)]
    peer_combo_map = collect_peer_combos(peer_sources) if peer_sources else {}

    for idx, name in enumerate(ordered, 1):
        print(f"\n--- 方法 {idx}/{total}: {name} ---")
        current = (layout.core / filename).read_text(encoding="utf-8")
        intra_sources: list[tuple[str, str]] = []
        for pf in intra_prior_files:
            p = layout.core / pf
            if p.is_file():
                intra_sources.append((pf, p.read_text(encoding="utf-8")))

        prior_in_file: list[tuple[str, str]] = []
        for prior_name in ordered[: idx - 1]:
            combo = collect_combos_from_source(current).get(prior_name)
            if combo:
                prior_in_file.append((prior_name, combo))

        horizontal_hint = ""
        if peer_sources:
            horizontal_hint = build_method_horizontal_avoid_hint(
                name, peer_sources, cfg=h_cfg, filename=filename
            )

        if name in base_bodies:
            _, baseline_body = base_bodies[name]
            bindings = _local_binding_names(baseline_body)
        else:
            baseline_body = cur_bodies[name][1]
            bindings = _local_binding_names(baseline_body)

        intra_batch = collect_combos_from_files(layout.core, intra_prior_files)
        combo_block = build_method_combo_avoidance_block(
            name,
            intra_batch=intra_batch,
            peer_combos=peer_combo_map,
            filename=filename,
        )
        intra_file_block = build_intra_file_combo_avoidance(prior_in_file)

        locked_combo = _combo_select_gate(
            layout,
            filename=filename,
            method_name=name,
            baseline_git=baseline_git,
            core_rel=core_rel,
            skill=skill,
            batch_tag=batch_tag,
            stem=stem,
            idx=idx,
            bindings=bindings,
            baseline_body=baseline_body,
            combo_block=combo_block,
            intra_file_block=intra_file_block,
            peer_sources=peer_sources,
            intra_prior_files=intra_prior_files,
            dry_run=dry_run,
            agent_model=agent_model,
        )

        combo_for_apply = ""
        if not locked_combo:
            entries = peer_combo_entries_for_method(
                name, peer_combos=peer_combo_map, intra_batch=intra_batch
            )
            if entries:
                combo_for_apply = build_method_combo_avoidance_block(
                    name,
                    intra_batch=intra_batch,
                    peer_combos=peer_combo_map,
                    include_distance_rules=False,
                )

        method_prompt = build_single_method_refactor_prompt(
            core_rel=core_rel,
            skill=skill,
            baseline_git=baseline_git,
            filename=filename,
            method_name=name,
            method_index=idx,
            method_total=total,
            bindings=bindings,
            baseline_body=baseline_body,
            combo_avoidance_block=combo_for_apply,
            horizontal_avoid_block=horizontal_hint,
            intra_file_avoidance=intra_file_block,
            locked_combo=locked_combo,
        )
        method_log = layout.log_dir / f"{batch_tag}_{stem}_m{idx:02d}_{name}.log"
        rc = run_agent_prompt(
            layout,
            method_prompt,
            method_log,
            dry_run,
            f"{name} ({idx}/{total})",
            model=agent_model,
        )
        if rc != 0:
            return rc

        if not dry_run:
            n = _autofix_closure_self_file(layout, filename)
            if n:
                print(f"    ✓ autofix 闭包 self ×{n}")

        if dry_run or skip_method_scan:
            continue

        vios: list[SkillViolation] = []
        for fix_round in range(1, method_fix_rounds + 1):
            current = (layout.core / filename).read_text(encoding="utf-8")
            vios = scan_single_method(
                current,
                baseline,
                name,
                filename,
                peer_sources=peer_sources or None,
                horizontal_cfg=h_cfg,
                intra_batch_prior_files=intra_prior_files or None,
                core_dir=layout.core,
                locked_combo=locked_combo,
            )
            if not vios:
                print(f"    ✓ `{name}` 脚本核验通过")
                break
            print(f"    ⚠ `{name}` {len(vios)} 条违规 → 定向修复 {fix_round}/{method_fix_rounds}")
            for v in vios:
                print(f"      [{v.rule}] {v.message[:90]}")
            fix_prompt = build_single_method_fix_prompt(
                core_rel=core_rel,
                filename=filename,
                method_name=name,
                baseline_git=baseline_git,
                violations=vios,
            )
            fix_log = layout.log_dir / f"{batch_tag}_{stem}_m{idx:02d}_{name}_fix{fix_round}.log"
            rc = run_agent_prompt(
                layout,
                fix_prompt,
                fix_log,
                dry_run,
                f"fix {name} r{fix_round}",
                model=agent_model,
            )
            if rc != 0:
                return rc
            if not dry_run:
                n = _autofix_closure_self_file(layout, filename)
                if n:
                    print(f"    ✓ autofix 闭包 self ×{n}（fix r{fix_round}）")
        else:
            if vios:
                print(f"    FAIL: `{name}` 仍有 {len(vios)} 条违规")
                return 1

    return 0


def run_file_agents(
    layout: RepoLayout,
    filenames: list[str],
    dry_run: bool,
    parallel: int,
    batch_tag: str,
    variation_seed: int = 0,
    *,
    lite_prompt: bool = False,
    agent_model: str | None = None,
    review: bool = False,
    review_max_rounds: int = REVIEW_MAX_ROUNDS_DEFAULT,
    review_no_fix: bool = False,
    method_by_method: bool = False,
    method_fix_rounds: int = 0,
    skip_structure_a: bool = False,
    verbose_prompt: bool = False,
    skip_method_scan: bool = True,
) -> list[int]:
    """整文件 refactor 可并行（--parallel）；逐方法仍同 batch 内串行。"""
    codes: list[int] = []

    def _one(name: str) -> tuple[str, int]:
        use_mbm = method_by_method
        if not use_mbm:
            h_cfg = (
                _ACTIVE_PEER_CONTEXT.cfg
                if _ACTIVE_PEER_CONTEXT is not None
                else layout.cfg.horizontal_diversity
            )
            if name in h_cfg.method_by_method_files:
                use_mbm = True
                print(f"    → {name} 为横向热点文件，自动逐方法重构")
        if not dry_run:
            ensure_file_forbidden_stamped(layout, name, variation_seed)
        if use_mbm:
            rc = run_method_by_method_refactor(
                layout,
                name,
                dry_run=dry_run,
                batch_tag=batch_tag,
                variation_seed=variation_seed,
                agent_model=agent_model,
                method_fix_rounds=method_fix_rounds,
                skip_structure_a=skip_structure_a,
                batch_filenames=filenames,
                skip_method_scan=skip_method_scan,
            )
        else:
            prompt = build_file_refactor_prompt(
                layout,
                name,
                variation_seed,
                lite=lite_prompt,
                batch_filenames=filenames,
                verbose_prompt=verbose_prompt,
            )
            log = layout.log_dir / f"{batch_tag}_{name.replace('.swift', '')}.log"
            rc = run_agent_prompt(layout, prompt, log, dry_run, name, model=agent_model)
        if rc == -1:
            record_pipeline_failure(
                "1B-method" if method_by_method else "1-refactor",
                name,
                "stall",
                "agent idle/timeout 重试耗尽",
            )
        elif rc != 0:
            record_pipeline_failure(
                "1B-method" if method_by_method else "1-refactor",
                name,
                "exit_code",
                str(rc),
            )
        if rc == 0 and review and not dry_run:
            rev_rc = run_fast_file_review(
                layout,
                [name],
                max_rounds=review_max_rounds,
                no_fix=review_no_fix,
                dry_run=dry_run,
                parallel=1,
            )
            if rev_rc != 0:
                record_pipeline_failure(
                    "1.1-review", name, "gate_fail", "审查门禁未通过"
                )
                rc = rev_rc
        return name, rc

    workers = min(max(1, parallel), len(filenames))
    if method_by_method or workers <= 1:
        for name in filenames:
            _, code = _one(name)
            codes.append(code)
        return codes

    print(
        f"\n    整文件并行 ×{workers}：{', '.join(filenames)}"
        f"（启动错开 {AGENT_PARALLEL_STAGGER_SECS}s；combo 避让靠 prompt + 1.1 scan）"
    )

    def _one_staggered(name: str, stagger_idx: int) -> tuple[str, int]:
        delay = stagger_idx * AGENT_PARALLEL_STAGGER_SECS
        if delay > 0:
            time.sleep(delay)
        return _one(name)

    results: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_one_staggered, name, i): name
            for i, name in enumerate(filenames)
        }
        for fut in as_completed(futures):
            name, code = fut.result()
            results[name] = code
    return [results[n] for n in filenames]


def run_xcodebuild(layout: RepoLayout, dry_run: bool, *, skip_pod_install: bool = False) -> int:
    print("\n==> 统一 xcodebuild")
    ios = layout.ios
    cfg = layout.cfg
    if not dry_run and not skip_pod_install:
        run_subprocess_with_timeout(
            ["pod", "install"],
            cwd=ios,
            timeout=SUBPROCESS_CMD_TIMEOUT_SECS,
            label="pod install",
            dry_run=dry_run,
            capture_output=False,
        )
    elif not dry_run and skip_pod_install:
        print("    （跳过 pod install，沿用上次依赖）")

    cmd = [
        "xcodebuild",
        "-workspace",
        cfg.xcode_workspace,
        "-scheme",
        cfg.xcode_scheme,
        "-destination",
        cfg.simulator_destination,
        "build",
    ]
    if dry_run:
        print(f"    [dry-run] cd {ios} && {' '.join(cmd)}")
        return 0

    code, out = run_subprocess_with_timeout(
        cmd,
        cwd=ios,
        timeout=SUBPROCESS_CMD_TIMEOUT_SECS,
        label="xcodebuild",
        dry_run=dry_run,
    )
    layout.xcodebuild_log.write_text(out, encoding="utf-8")
    errors = [ln for ln in out.splitlines() if "error:" in ln]
    print(f"    退出码 {code}，error 行数 {len(errors)}")
    for ln in errors[:15]:
        print(f"      {ln}")
    if len(errors) > 15:
        print(f"      … 见 {layout.xcodebuild_log}")
    return code


def errors_by_swift_file(build_log: str, *, include_kor: bool = False) -> dict[str, list[str]]:
    by_file: dict[str, list[str]] = {}
    for line in build_log.splitlines():
        if "error:" not in line:
            continue
        m = re.search(r"Runner/src/Core/(Ko\w+\.swift)", line)
        if m:
            name = m.group(1)
            if name.startswith("KoR") and not include_kor:
                continue
            by_file.setdefault(name, []).append(line)
    return by_file


_GATE_SYNC_ERROR = re.compile(
    r"missing argument for parameter|extra argument|cannot convert value of type",
    re.I,
)


def micro_koast_has_changes(micro_root: Path) -> bool:
    """-m packages/KoAst 是否有未提交改动（含未跟踪）。"""
    ko_ast = "packages/KoAst"
    proc = subprocess.run(
        ["git", "status", "--porcelain", "--", ko_ast],
        cwd=micro_root,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(f"    ⚠ 无法检测 -m 改动（git status 失败）: {micro_root}")
        return False
    return bool(proc.stdout.strip())


def infer_gate_transform_pass(build_log: str) -> str:
    """根据 build 日志 error 行推断优先修的 -m transform pass。"""
    errors = [ln for ln in build_log.splitlines() if "error:" in ln]
    blob = "\n".join(errors)
    lower = blob.lower()
    if re.search(r"\bKoRRet_", blob):
        return "return-wrap"
    if "void-merge" in lower:
        return "void-merge"
    if "control-flow" in lower:
        return "control-flow"
    if "call-chain" in lower:
        return "call-chain"
    return "regroup"


def rebuild_ko_ast_release(layout: RepoLayout, dry_run: bool) -> int:
    """gate-koast-fix 后强制重建 release ko-ast。"""
    ko_ast = layout.micro_root / "packages/KoAst"
    print(f"\n==> 重建 ko-ast release（-m 已改动）")
    if dry_run:
        return 0
    env = {**os.environ, "KO_AST_FORCE_BUILD": "1"}
    proc = subprocess.run(
        ["swift", "build", "-c", "release", "-q"],
        cwd=ko_ast,
        env=env,
        text=True,
    )
    if proc.returncode != 0:
        print("    FAIL: ko-ast release 构建失败")
    else:
        print("    ✓ ko-ast release 已重建")
    return proc.returncode


def gate_fix_recommendation(build_log: str) -> tuple[str, str, str | None]:
    """判断门禁失败修 -p 还是 -m。返回 (mode, reason, transform_pass)。"""
    errors = [ln for ln in build_log.splitlines() if "error:" in ln]
    if not errors:
        return "p_core", "无 Swift error 行，默认 -p", None

    core_hits = [e for e in errors if re.search(r"Runner/src/Core/Ko(?!R)\w+\.swift", e)]
    kor_hits = [e for e in errors if re.search(r"KoR\w*\.swift", e)]
    sync_hits = [e for e in errors if _GATE_SYNC_ERROR.search(e)]

    if core_hits and not kor_hits:
        return "p_core", f"Core 源文件直接报错 ×{len(core_hits)}", None

    if kor_hits and sync_hits:
        pass_name = infer_gate_transform_pass(build_log)
        return (
            "micro",
            f"KoR* 内 missing/extra 实参（{pass_name} call-site sync），-p 标准化无法修复",
            pass_name,
        )

    if kor_hits:
        pass_name = infer_gate_transform_pass(build_log)
        return "micro", f"KoR* 生成物编译错误，修 -m（{pass_name}）", pass_name

    return "p_core", "默认 -p Core", None


def build_gate_project_fix_prompt(
    layout: RepoLayout,
    seed: str,
    round_idx: int,
    error_excerpt: str,
    *,
    kor_upstream: bool,
) -> str:
    skill = path_for_prompt(layout.skill, layout.git_root)
    allowed = ", ".join(layout.cfg.refactor_files)
    micro = path_for_prompt(layout.micro_root, layout.git_root)
    upstream = (
        "错误出现在 KoR* 生成物中：请修 **上游 Core 源码** 的 KoAst 友好形态，"
        "不要手改 KoR*.swift。"
        if kor_upstream
        else "优先修报错文件；若属通用形态问题，按类型在相关 Core 文件中标准化。"
    )
    return textwrap.dedent(
        f"""
        ### Task: regroup 门禁失败 — 标准化 -p 工程（seed={seed} round={round_idx}）

        {upstream}

        **禁止**修改 script-micro-refactor（`-m`）：{micro}
        **禁止**手改 KoR*.swift 生成物凑编译。

        只允许修改 -p Core 内：{allowed}
        读 {skill}/koast-friendly.md、{skill}/SKILL.md §闭包与 self。

        修复策略（按优先级）：
        1. 调整 Core 源码形态，避免 **此类** transform/regroup 问题（元组/inout/插值/SDK 锚点/闭包 self 等）
        2. 仅修编译 error，逻辑等价
        3. **不要**改 `-m` 工具链（太慢；仅人类确认 KoAst bug 且 Core 无法规避时再单独处理）

        xcodebuild error 摘录：
        ```
        {error_excerpt.strip()}
        ```

        不要运行 xcodebuild。须在 **已 restore、无 KoR*** 的 Core 基线上修改；由 run.py 校验后 commit。
        """
    ).strip()


def build_gate_micro_fix_prompt(
    layout: RepoLayout,
    seed: str,
    round_idx: int,
    error_excerpt: str,
    *,
    transform_pass: str,
) -> str:
    micro = path_for_prompt(layout.micro_root, layout.git_root)
    test_hint = {
        "regroup": "RegroupRoutingCallArgumentSyncTests / WrapCallSyncTests",
        "params": "WrapCallSyncTests",
        "return-wrap": "ReturnWrapCallSiteTests",
        "control-flow": "ControlFlow*Tests",
        "void-merge": "VoidMergeTransformTests",
        "call-chain": "CallChainTransformTests",
    }.get(transform_pass, "KoAstTests")
    return textwrap.dedent(
        f"""
        ### Task: regroup 门禁失败 — 修 -m KoAst `{transform_pass}`（seed={seed} round={round_idx}）

        判定：**-p 标准化无法修复**（KoR* 漏参/实参 sync）。只修工具链。

        **只改** `-m`：`{micro}`（packages/KoAst 等，重点 `{transform_pass}` 相关 Pass）
        **禁止**改 `{path_for_prompt(layout.project_root, layout.git_root)}` Runner/src
        **禁止**手改 KoR*.swift

        必读：{path_for_prompt(layout.skill / "micro-refactor-fix.md", layout.git_root)}

        验收：
        1. 补 **swift test**（`swift test --filter {test_hint}` + 全量）
        2. 同一 seed 跑 `transform {transform_pass}` 或全流水线后 xcodebuild 应通过

        xcodebuild error 摘录：
        ```
        {error_excerpt.strip()}
        ```
        """
    ).strip()


def invoke_gate_micro_fix_agent(
    layout: RepoLayout,
    seed: str,
    log_path: Path,
    round_idx: int,
    dry_run: bool,
    *,
    transform_pass: str,
) -> int:
    if dry_run:
        print(f"\n==> gate 修 -m KoAst/{transform_pass} round={round_idx} seed={seed} [dry-run]")
        return 0
    excerpt = "\n".join(
        ln
        for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if "error:" in ln
    )[:8000]
    prompt = build_gate_micro_fix_prompt(
        layout, seed, round_idx, excerpt, transform_pass=transform_pass
    )
    log = layout.gate_log_dir / f"gate-micro-{transform_pass}-r{round_idx}-{seed}.log"
    print(f"\n==> gate 修 -m KoAst/{transform_pass}（agent fallback）round={round_idx} seed={seed}")
    return run_agent_prompt(
        layout,
        prompt,
        log,
        dry_run,
        f"gate micro/{transform_pass} seed={seed}",
        workspace=layout.micro_root,
        cwd=layout.micro_root,
    )


def invoke_gate_toolchain_fix(
    layout: RepoLayout,
    seed: str,
    log_path: Path,
    round_idx: int,
    dry_run: bool,
    *,
    transform: str,
) -> int:
    """调用 ai-refactor/scripts/gate-koast-fix.sh；路径全部 CLI 传入。"""
    fix_sh = layout.tool_dir / "scripts" / "gate-koast-fix.sh"
    if not fix_sh.is_file():
        print(f"    ⚠ gate-koast-fix 不存在: {fix_sh}")
        return 1
    cmd = [
        "bash",
        str(fix_sh),
        "--project-root",
        str(layout.ios),
        "--micro-root",
        str(layout.micro_root),
        "--log",
        str(log_path),
        "--seed",
        seed,
        "--round",
        str(round_idx),
        "--transform",
        transform,
        "--skill-dir",
        str(layout.skill),
        "--no-tests",
    ]
    print(f"\n==> gate-koast-fix KoAst/{transform} round={round_idx} seed={seed}")
    if dry_run:
        cmd.append("--dry-run")
        subprocess.run(cmd, cwd=layout.tool_dir, check=False)
        return 0
    code, _ = run_subprocess_with_timeout(
        cmd,
        cwd=layout.tool_dir,
        timeout=GATE_KOAST_FIX_TIMEOUT_SECS,
        label=f"gate-koast-fix seed={seed}",
        dry_run=dry_run,
        capture_output=False,
    )
    return code


def run_gate_fix_after_failure(
    layout: RepoLayout,
    seed: str,
    log_path: Path,
    round_idx: int,
    *,
    p_core_attempts: int,
    p_core_max_attempts: int,
    gate_fix_micro: bool,
    no_commit: bool,
    dry_run: bool,
    checkpoint: str | None,
) -> tuple[int, bool]:
    """restore 后修复。返回 (p_core_attempts, 是否继续门禁下一轮 transform)。"""
    discard_transform_artifacts(
        layout,
        dry_run,
        checkpoint=checkpoint,
        label=f"gate 修复前 restore · seed={seed} round={round_idx}",
    )

    log_text = "" if dry_run else log_path.read_text(encoding="utf-8", errors="replace")
    mode, reason, transform_pass = gate_fix_recommendation(log_text)
    use_micro = gate_fix_micro or mode == "micro"
    if not use_micro and p_core_attempts >= p_core_max_attempts:
        use_micro = True
        transform_pass = transform_pass or infer_gate_transform_pass(log_text)
        reason = f"-p 已尝试 {p_core_attempts} 次，改 -m（{transform_pass}）"

    micro_pass = transform_pass or "regroup"
    print(
        f"\n==> gate 修复策略: "
        f"{'-m KoAst/' + micro_pass if use_micro else '-p Core'} — {reason}"
    )

    if use_micro:
        fix_sh = layout.tool_dir / "scripts" / "gate-koast-fix.sh"
        if fix_sh.is_file():
            rc = invoke_gate_toolchain_fix(
                layout, seed, log_path, round_idx, dry_run, transform=micro_pass
            )
        else:
            print(f"    ⚠ 无 gate-koast-fix.sh，回退内置 agent")
            rc = invoke_gate_micro_fix_agent(
                layout,
                seed,
                log_path,
                round_idx,
                dry_run,
                transform_pass=micro_pass,
            )
            rc = 0 if dry_run else rc
        if dry_run:
            return p_core_attempts, True
        if rc != 0:
            print(
                f"\nSTOP: gate-koast-fix 失败 (exit={rc})，不继续对 -p 跑 transform；"
                f"请修 {layout.micro_root}/packages/KoAst 后重跑门禁"
            )
            return p_core_attempts, False
        rebuild_ko_ast_release(layout, dry_run)
        print(
            f"\n==> 工具链已更新 · 继续 seed={seed} "
            f"round {round_idx + 1}（transform-all + xcodebuild 验证）"
        )
        return p_core_attempts, True

    invoke_gate_project_fix(layout, seed, log_path, round_idx, dry_run)
    if not dry_run and not no_commit:
        committed = commit_project_baseline(
            layout,
            dry_run=False,
            message=COMMIT_MSG_GATE_STD.format(seed=seed, round=round_idx),
            label=f"提交③ KoAst 标准化 · seed={seed} round={round_idx}",
        )
        if not committed:
            print("    ⚠ -p 修复未产生可提交变更")
    return p_core_attempts + 1, True


def invoke_gate_project_fix(
    layout: RepoLayout,
    seed: str,
    log_path: Path,
    round_idx: int,
    dry_run: bool,
) -> None:
    if dry_run:
        print(f"\n==> gate 标准化修复 -p 工程 round={round_idx} seed={seed} [dry-run]")
        return
    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    by_file = errors_by_swift_file(log_text, include_kor=True)
    if not by_file:
        print(f"\n==> gate 修复：日志中无 Swift error 行，跳过 agent")
        return
    kor_only = all(name.startswith("KoR") for name in by_file)
    if kor_only and any(_GATE_SYNC_ERROR.search(ln) for lines in by_file.values() for ln in lines):
        print(
            "    跳过 -p agent：KoR* 漏参属 -m call-site sync，"
            "应由 gate_fix_recommendation 走 micro"
        )
        return
    print(f"\n==> gate 标准化修复 -p 工程 round={round_idx} seed={seed}")
    if kor_only:
        excerpt = "\n".join(
            line for lines in by_file.values() for line in lines[:50]
        )
        prompt = build_gate_project_fix_prompt(
            layout, seed, round_idx, excerpt, kor_upstream=True
        )
        log = layout.gate_log_dir / f"gate-fix-r{round_idx}-{seed}-upstream.log"
        run_agent_prompt(layout, prompt, log, dry_run, f"gate upstream seed={seed}")
        return
    for filename, lines in sorted(by_file.items()):
        if filename.startswith("KoR") or filename in layout.cfg.skip_files:
            continue
        prompt = build_gate_project_fix_prompt(
            layout,
            seed,
            round_idx,
            "\n".join(lines[:40]),
            kor_upstream=False,
        )
        log = (
            layout.gate_log_dir
            / f"gate-fix-r{round_idx}-{seed}_{filename.replace('.swift', '')}.log"
        )
        run_agent_prompt(
            layout,
            prompt,
            log,
            dry_run,
            f"gate {filename}",
        )


def run_compile_fix_agents(
    layout: RepoLayout,
    file_errors: dict[str, list[str]],
    dry_run: bool,
    round_idx: int,
    *,
    parallel: int = 1,
) -> None:
    touched: list[str] = []

    def _fix_one(filename: str, lines: list[str]) -> str:
        prompt = build_compile_fix_prompt(layout, filename, "\n".join(lines[:40]))
        log = layout.log_dir / f"fix_r{round_idx}_{filename.replace('.swift', '')}.log"
        run_agent_prompt(
            layout,
            prompt,
            log,
            dry_run,
            f"fix {filename}",
        )
        return filename

    items = [
        (fn, ln)
        for fn, ln in sorted(file_errors.items())
        if fn not in layout.cfg.skip_files
    ]
    workers = min(max(1, parallel), len(items)) if items else 1
    if workers <= 1:
        for filename, lines in items:
            touched.append(_fix_one(filename, lines))
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_fix_one, fn, ln) for fn, ln in items]
            for fut in as_completed(futures):
                name = fut.result()
                touched.append(name)
                print(f"    完成: {name}")
    if touched and not dry_run:
        _try_autofix_files(layout, touched, dry_run=dry_run)


def run_baseline_build_and_fix(
    layout: RepoLayout,
    *,
    dry_run: bool,
    no_commit: bool,
    run_meta: RefactorRunMeta | None = None,
    refactor_filenames: list[str] | None = None,
) -> int:
    """transform 门禁前：-p 基线（无 KoR*）须 xcodebuild 通过；失败走阶段 3 编译修复。"""
    discard_transform_artifacts(
        layout,
        dry_run,
        checkpoint=None,
        label="门禁前 · 确保无 transform 产物",
    )
    print("\n==> 阶段 3 · 基线 xcodebuild（transform 前，须通过才进门禁）")
    max_rounds = layout.cfg.max_build_fix_rounds
    for round_idx in range(1, max_rounds + 1):
        code = run_xcodebuild(
            layout, dry_run, skip_pod_install=(round_idx > 1)
        )
        if code == 0:
            print(f"\n==> 基线 xcodebuild 通过（第 {round_idx} 轮）")
            repair_files = refactor_filenames or (
                run_meta.filenames if run_meta is not None else list(layout.cfg.refactor_files)
            )
            if not dry_run and repair_files:
                leftovers = collect_koast_violations(layout, repair_files)
                if leftovers:
                    print("\n==> 阶段 3 · 编译后 KoAst 补修")
                    repair_rc = run_koast_repair(
                        layout,
                        repair_files,
                        dry_run=dry_run,
                        no_fix=False,
                        max_rounds=2,
                        parallel=max(1, layout.cfg.agent_parallel_default),
                    )
                    if repair_rc != 0:
                        return repair_rc
                    code = run_xcodebuild(
                        layout, dry_run, skip_pod_install=True
                    )
                    if code != 0:
                        print("\nFAIL: KoAst 补修后 xcodebuild 未通过")
                        return 1
            if not dry_run and not no_commit:
                if not git_refactor_commit_sha(layout.git_root):
                    print(
                        "\nFAIL: 缺少提交① refactor commit，"
                        "拒绝提交② compile fix（请先完成阶段 1 commit）"
                    )
                    return 1
                if run_meta is not None:
                    run_meta.snapshot_fix_elapsed()
                    stamp_refactor_metadata(
                        layout,
                        run_meta,
                        committed_at=datetime.now().astimezone(),
                    )
                commit_project_baseline(
                    layout,
                    dry_run=False,
                    message=COMMIT_MSG_COMPILE_FIX,
                    label="提交② ai 修编译完成",
                )
            return 0
        if dry_run:
            print("    [dry-run] 基线未通过，将不进入 transform")
            return 1
        log_text = layout.xcodebuild_log.read_text(encoding="utf-8", errors="replace")
        by_file = errors_by_swift_file(log_text)
        if not by_file:
            print("    有 error 但无法映射到 Core 文件，中止")
            return 1
        print(f"\n==> 阶段 3 · 修编译 round {round_idx}/{max_rounds}")
        run_compile_fix_agents(
            layout,
            by_file,
            dry_run,
            round_idx,
            parallel=max(1, layout.cfg.agent_parallel_default),
        )
    print(
        "\nFAIL: 基线 xcodebuild 仍未通过，**不进入** script-micro-refactor transform。"
        f" 日志: {layout.xcodebuild_log}"
    )
    return 1


def resolve_batches(cfg: ToolConfig, only_files: list[str] | None) -> list[list[str]]:
    if not only_files:
        return [list(b) for b in cfg.batches]
    allowed = [f for f in only_files if f not in cfg.skip_files]
    unknown = set(only_files) - set(cfg.refactor_files)
    if unknown:
        raise SystemExit(
            f"未知或不可重构文件: {', '.join(sorted(unknown))}"
            f"（可用: {', '.join(cfg.refactor_files)}）"
        )
    return [allowed]


def parse_minute_seed(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d-%H-%M")


def format_minute_seed(when: datetime) -> str:
    return when.strftime("%Y-%m-%d-%H-%M")


def generate_gate_seeds(gate: RegroupGateConfig, *, seed_count: int | None = None) -> list[str]:
    if gate.explicit_seeds:
        return list(gate.explicit_seeds)
    count = seed_count if seed_count is not None else gate.seed_count
    now = datetime.now().replace(second=0, microsecond=0)
    if gate.seed_start:
        start = parse_minute_seed(gate.seed_start)
    else:
        start = now - timedelta(minutes=gate.seed_interval_minutes * (count - 1))
    return [
        format_minute_seed(start + timedelta(minutes=gate.seed_interval_minutes * i))
        for i in range(count)
    ]


def run_transform_all(layout: RepoLayout, seed: str, dry_run: bool) -> int:
    transform_all = layout.micro_root / "scripts/transform-all.py"
    if not transform_all.is_file():
        raise SystemExit(f"缺少 transform-all.py: {transform_all}")
    cmd = [
        sys.executable,
        str(transform_all),
        "--project-root",
        str(layout.ios),
        "--seed",
        seed,
    ]
    print(f"\n==> transform-all seed={seed}")
    if dry_run:
        print(f"$ {' '.join(_shell_quote(a) for a in cmd)}")
        return 0
    code, _ = run_subprocess_with_timeout(
        cmd,
        cwd=layout.git_root,
        timeout=SUBPROCESS_CMD_TIMEOUT_SECS,
        label=f"transform-all seed={seed}",
        dry_run=dry_run,
        capture_output=False,
    )
    return code


def run_gate_xcodebuild(layout: RepoLayout, log_path: Path, dry_run: bool) -> int:
    print("\n==> xcodebuild（重组门禁）")
    cfg = layout.cfg
    cmd = [
        "xcodebuild",
        "-workspace",
        cfg.xcode_workspace,
        "-scheme",
        cfg.xcode_scheme,
        "-destination",
        cfg.simulator_destination,
        "CODE_SIGNING_ALLOWED=NO",
        "build",
    ]
    if dry_run:
        print(f"    [dry-run] cd {layout.ios} && {' '.join(cmd)}")
        return 0
    layout.gate_log_dir.mkdir(parents=True, exist_ok=True)
    code, out = run_subprocess_with_timeout(
        cmd,
        cwd=layout.ios,
        timeout=SUBPROCESS_CMD_TIMEOUT_SECS,
        label="xcodebuild（重组门禁）",
        dry_run=dry_run,
    )
    log_path.write_text(out, encoding="utf-8")
    errors = [ln for ln in out.splitlines() if "error:" in ln]
    print(f"    退出码 {code}，error 行数 {len(errors)}")
    for ln in errors[:15]:
        print(f"      {ln}")
    if len(errors) > 15:
        print(f"      … 见 {log_path}")
    return code


def run_regroup_gate_seed(
    layout: RepoLayout,
    seed: str,
    *,
    max_rounds: int,
    no_fix: bool,
    gate_fix_micro: bool,
    no_commit: bool,
    dry_run: bool,
    checkpoint: str | None,
) -> int:
    layout.gate_log_dir.mkdir(parents=True, exist_ok=True)
    p_core_max = 2
    p_core_attempts = 0
    try:
        for round_idx in range(1, max_rounds + 1):
            print(f"\n{'#' * 40}\n# seed={seed} round {round_idx}/{max_rounds}\n{'#' * 40}")
            restore_runner_for_gate(layout, dry_run, checkpoint)
            pipe_code = run_transform_all(layout, seed, dry_run)
            if pipe_code != 0:
                print(f"FAIL pipeline seed={seed}")
                return 2
            log = layout.gate_log_dir / f"build-{seed}-round{round_idx}.log"
            build_code = run_gate_xcodebuild(layout, log, dry_run)
            if build_code == 0:
                latest = layout.gate_log_dir / "latest-build.log"
                if not dry_run:
                    latest.write_text(log.read_text(encoding="utf-8"), encoding="utf-8")
                print(f"=== OK seed={seed} ({round_idx} round(s)) ===")
                discard_transform_artifacts(
                    layout,
                    dry_run,
                    checkpoint=checkpoint,
                    label=f"seed={seed} 通过 · restore transform",
                )
                return 0
            if not dry_run:
                (layout.gate_log_dir / "latest-build.log").write_text(
                    log.read_text(encoding="utf-8"),
                    encoding="utf-8",
                )
            if no_fix or round_idx >= max_rounds:
                print(f"STOP: build failed seed={seed} log={log}")
                return 3
            p_core_attempts, should_retry = run_gate_fix_after_failure(
                layout,
                seed,
                log,
                round_idx,
                p_core_attempts=p_core_attempts,
                p_core_max_attempts=p_core_max,
                gate_fix_micro=gate_fix_micro,
                no_commit=no_commit,
                dry_run=dry_run,
                checkpoint=checkpoint,
            )
            if not should_retry:
                print(f"STOP: 等待工具链修复 · seed={seed}")
                return 4
        return 3
    finally:
        discard_transform_artifacts(
            layout,
            dry_run,
            checkpoint=checkpoint,
            label=f"seed={seed} 结束 · 丢弃 transform 产物",
        )


def run_regroup_gate(
    layout: RepoLayout,
    *,
    seeds: list[str] | None,
    seed_count: int | None,
    start_from: str | None,
    max_rounds: int | None,
    no_fix: bool,
    gate_fix_micro: bool,
    no_commit: bool,
    dry_run: bool,
    checkpoint: str | None = None,
) -> int:
    gate = layout.cfg.regroup_gate
    if seeds is not None:
        seed_list = seeds
    else:
        seed_list = generate_gate_seeds(gate, seed_count=seed_count)
    if start_from:
        try:
            seed_list = seed_list[seed_list.index(start_from) :]
        except ValueError as exc:
            raise SystemExit(f"--gate-start-from 不在 seed 列表: {start_from}") from exc
    rounds = max_rounds or gate.max_fix_rounds_per_seed
    transform_all = layout.micro_root / "scripts/transform-all.py"
    if not transform_all.is_file():
        raise SystemExit(f"缺少 KoAst 流水线: {transform_all}")

    print("\n==> 阶段 5 · 重组门禁")
    print(f"    micro: {layout.micro_root}")
    print(f"    restore: {'checkpoint tree' if checkpoint else 'git HEAD（须已 commit 标准化基线）'}")
    if gate_fix_micro:
        print("    失败修复: -m gate-koast-fix（ai-refactor/scripts）")
    elif no_fix:
        print("    失败修复: 关闭（--gate-no-fix）")
    else:
        print("    失败修复: 先 -p Core（≤2 次）→ 再 -m KoAst；每次修复前 restore")
    print(f"    seed 数: {len(seed_list)}  max_rounds/seed: {rounds}")
    print(f"    seeds: {', '.join(seed_list)}")

    ok = 0
    fail = 0
    failed_seeds: list[tuple[str, int]] = []
    total = len(seed_list)
    for i, seed in enumerate(seed_list, 1):
        print(f"\n>>> [{i}/{total}] seed={seed}")
        code = run_regroup_gate_seed(
            layout,
            seed,
            max_rounds=rounds,
            no_fix=no_fix,
            gate_fix_micro=gate_fix_micro,
            no_commit=no_commit,
            dry_run=dry_run,
            checkpoint=checkpoint,
        )
        if code == 0:
            ok += 1
            continue
        fail += 1
        failed_seeds.append((seed, code))
        if not dry_run:
            _print_regroup_gate_summary(total, ok, fail, failed_seeds)
            print(
                f"\nSTOP: seed={seed} 失败。修复后从该 seed 继续:\n"
                f"  python3 {layout.tool_dir / 'run.py'} -p {layout.project_root} "
                f"-m {layout.micro_root} "
                f"--regroup-gate-only "
                f"--gate-start-from {seed}"
            )
            return 1

    _print_regroup_gate_summary(total, ok, fail, failed_seeds)
    return 0


def _print_regroup_gate_summary(
    total: int,
    ok: int,
    fail: int,
    failed_seeds: list[tuple[str, int]],
) -> None:
    attempted = ok + fail
    rate = (ok / attempted * 100.0) if attempted else 0.0
    print("\n" + "=" * 60)
    print("script-micro-refactor seed 验证汇总")
    print(f"  计划 seed 数: {total}")
    print(f"  已验证:       {attempted}")
    print(f"  成功:         {ok}")
    print(f"  失败:         {fail}")
    print(f"  成功率:       {rate:.1f}% ({ok}/{attempted})")
    if failed_seeds:
        print("  失败 seed:")
        for seed, code in failed_seeds:
            kind = {2: "pipeline", 3: "build", 4: "fix-exhausted"}.get(code, f"exit={code}")
            print(f"    - {seed} ({kind})")
    if fail == 0 and attempted > 0:
        print("  结果:         全部通过 ✓")
    print("=" * 60)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="KoKernel ko_ 批量重构（ai-refactor · Cursor Agent）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument(
        "-p",
        "--project-root",
        type=Path,
        metavar="DIR",
        help="iOS 工程根目录（含 Runner/）；默认 KO_AST_PROJECT_ROOT 或 ../ios",
    )
    p.add_argument(
        "-m",
        "--micro-refactor-dir",
        type=Path,
        metavar="DIR",
        help="script-micro-refactor 目录（含 scripts/transform-all.py）；默认 SafeKit 仓库内，不用 -p 工程内副本",
    )
    p.add_argument("--dry-run", action="store_true", help="只打印步骤，不改仓库")
    p.add_argument("--skip-login", action="store_true", help="不自动 agent login")
    p.add_argument(
        "--keys-file",
        type=Path,
        default=None,
        help="多把 Cursor API key（每行一把；usage limit 时自动切换）",
    )
    p.add_argument(
        "--key-start-index",
        type=int,
        default=None,
        metavar="N",
        help="从第 N 把 key 开始（1-based；默认 1 或环境变量 KEY_START_INDEX）",
    )
    p.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"配置文件（默认 {DEFAULT_CONFIG.name}）",
    )
    p.add_argument(
        "--parallel",
        type=int,
        default=None,
        metavar="N",
        help="每 batch 最大并行 agent 数（默认读 config）",
    )
    p.add_argument("--only-file", action="append", metavar="KoXxx.swift")
    p.add_argument(
        "--method-by-method",
        action="store_true",
        help="阶段 1：1A 文件级结构 → 1B 逐方法（附 peer 实现参考 + 即时脚本核验）",
    )
    p.add_argument(
        "--method-fix-rounds",
        type=int,
        default=0,
        metavar="N",
        help="--method-by-method 时每方法最多定向修复轮数（默认 0；须配合 --method-scan）",
    )
    p.add_argument(
        "--method-scan",
        action="store_true",
        help="1B 每方法即时脚本核验（默认关，由文件末统一 scan + 审查 agent 兜底）",
    )
    p.add_argument(
        "--skip-structure-a",
        action="store_true",
        help="--method-by-method 时跳过 1A 文件级结构 agent（直接按 baseline 方法序逐方法改写）",
    )
    p.add_argument("--skip-build", action="store_true", help="跳过 xcodebuild 阶段")
    # ── 阶段 1.1 合并审查门禁（原 1.1 监督 + 1.2 合规 + 1.3 SKILL 三合一，重构后逐文件立即执行）──
    p.add_argument(
        "--skip-review-gate",
        action="store_true",
        help="跳过阶段 1.1 合并审查门禁（多样性 / 逻辑等价 / SKILL 合规）",
    )
    p.add_argument(
        "--review-max-rounds",
        type=int,
        default=None,
        metavar="N",
        help="合并审查门禁 agent 最大轮次（默认 6；0 违规不派 agent，有违规至多 N 轮）",
    )
    p.add_argument(
        "--review-no-fix",
        action="store_true",
        help="合并审查门禁只检查不派 agent 回改",
    )
    p.add_argument(
        "--stop-after-review",
        action="store_true",
        help="审查门禁通过后立即退出（跳过 KoAst / 编译 / 整体复审）",
    )
    # ── 旧 1.1/1.2/1.3 参数：保留为兼容别名（仅当三者全部 skip 才等价 --skip-review-gate）──
    p.add_argument(
        "--skip-supervision-gate",
        action="store_true",
        help="（兼容别名）旧阶段 1.1；与 --skip-refactor-check-gate/--skip-skill-gate 同时给出 → --skip-review-gate",
    )
    p.add_argument(
        "--supervision-max-rounds",
        type=int,
        default=1,
        metavar="N",
        help="（兼容别名）并入 --review-max-rounds",
    )
    p.add_argument(
        "--supervision-no-fix",
        action="store_true",
        help="（兼容别名）并入 --review-no-fix",
    )
    p.add_argument(
        "--skip-refactor-check-gate",
        action="store_true",
        help="（兼容别名）旧阶段 1.2",
    )
    p.add_argument(
        "--refactor-check-max-rounds",
        type=int,
        default=1,
        metavar="N",
        help="（兼容别名）并入 --review-max-rounds",
    )
    p.add_argument(
        "--refactor-check-no-fix",
        action="store_true",
        help="（兼容别名）并入 --review-no-fix",
    )
    p.add_argument(
        "--skip-skill-gate",
        action="store_true",
        help="（兼容别名）旧阶段 1.3",
    )
    p.add_argument(
        "--skill-max-rounds",
        type=int,
        default=1,
        metavar="N",
        help="（兼容别名）并入 --review-max-rounds",
    )
    p.add_argument(
        "--skill-no-fix",
        action="store_true",
        help="（兼容别名）并入 --review-no-fix",
    )
    p.add_argument(
        "--skip-koast-gate",
        action="store_true",
        help="跳过阶段 1.5 KoAst 门禁（默认已并入统一 scan；仅 --koast-gate 时单独跑）",
    )
    p.add_argument(
        "--koast-gate",
        action="store_true",
        help="单独跑阶段 1.5 KoAst 标准化门禁（默认 KoAst 规则已在统一 scan 中）",
    )
    p.add_argument(
        "--koast-max-rounds",
        type=int,
        default=3,
        metavar="N",
        help="KoAst 标准化 fix 最大轮次（默认 3）",
    )
    p.add_argument(
        "--koast-no-fix",
        action="store_true",
        help="KoAst 门禁只检查不派 agent 修复",
    )
    p.add_argument(
        "--skip-regroup-gate",
        action="store_true",
        help="（已废弃，默认已跳过 seed 验证）",
    )
    p.add_argument(
        "--regroup-gate-only",
        action="store_true",
        help="仅跑 script-micro-refactor seed 验证（非默认流水线）",
    )
    p.add_argument(
        "-s",
        "--seed-count",
        type=int,
        default=None,
        metavar="N",
        help="重组门禁 seed 数量（默认 config.regroup_gate.seed_count=20）",
    )
    p.add_argument(
        "--gate-seeds",
        metavar="S1,S2,...",
        help="重组门禁 seed 列表（逗号分隔，覆盖 -s / config）",
    )
    p.add_argument(
        "--gate-start-from",
        metavar="SEED",
        help="重组门禁从该 seed 开始（含）",
    )
    p.add_argument(
        "--gate-no-fix",
        action="store_true",
        help="重组门禁 build 失败时不自动修复",
    )
    p.add_argument(
        "--gate-fix-micro",
        action="store_true",
        help="门禁失败时强制走 -m gate-koast-fix（默认按错误类型自动判定）",
    )
    p.add_argument(
        "--no-commit",
        action="store_true",
        help="transform 门禁前/后不自动 git commit（默认会 commit 标准化基线）",
    )
    p.add_argument(
        "--gate-max-rounds",
        type=int,
        default=None,
        metavar="N",
        help="单 seed 最大 fix 轮次（默认 config.regroup_gate）",
    )
    p.add_argument(
        "--refactor-only",
        action="store_true",
        help="只运行重构，完成后立即退出（不提交、不检查、不编译）",
    )
    p.add_argument(
        "--skip-all-gates",
        action="store_true",
        help="试跑预设：跳过审查/KoAst/编译/复审/横向 peer/逐方法脚本核验；"
        "等价于 --refactor-only --no-commit --skip-horizontal-gate 且 method-fix-rounds=0",
    )
    p.add_argument(
        "--continue-refactor",
        action="store_true",
        help="跳过阶段 1（须 HEAD 已有提交①），从门禁/编译续跑",
    )
    p.add_argument(
        "--stop-after-supervision",
        action="store_true",
        help="（兼容别名）= --stop-after-review",
    )
    p.add_argument(
        "--skip-final-review",
        action="store_true",
        help="跳过阶段 4 整体复审",
    )
    p.add_argument(
        "--lite-prompt",
        action="store_true",
        help="跳过 variation 块；配合 --fast-diversity 加速批量测试",
    )
    p.add_argument(
        "--verbose-prompt",
        action="store_true",
        help="注入完整 variation/方法全表（默认仅 compact 上下文）",
    )
    p.add_argument(
        "--agent-model",
        metavar="MODEL",
        default="auto",
        help="传给 agent --model（默认 auto）",
    )
    p.add_argument(
        "--fast-diversity",
        action="store_true",
        help="多样性批量预设：lite-prompt + 审查后即停 + 跳过 KoAst/编译/复审",
    )
    p.add_argument(
        "--variation-seed",
        type=int,
        default=None,
        metavar="N",
        help="运行时变换随机种子（默认每次随机；指定后可复现同一组随机指令）",
    )
    p.add_argument(
        "--batch-r",
        type=int,
        default=None,
        metavar="N",
        help="batch 版本号 r（如 5 表示 A_Stage/1.5_r5）；自动 git show r2…r(N-1) 作横向 peer",
    )
    p.add_argument(
        "--peer-branches",
        type=str,
        default=None,
        metavar="B1,B2",
        help="额外横向 peer 分支（逗号分隔），与 --batch-r 可叠加",
    )
    p.add_argument(
        "--peer-branch-template",
        type=str,
        default=None,
        metavar="TPL",
        help="覆盖 config 的 branch_template（如 'A_Stage/2.{r}-ai'），--batch-r 据此定位本 batch 版本分支",
    )
    p.add_argument(
        "--peer-legacy-branch-template",
        type=str,
        default=None,
        metavar="TPL",
        help="较早 peer 的分支模板（如 'A_Stage/1.{r}-ai'）；与 --peer-legacy-max-r 联用",
    )
    p.add_argument(
        "--peer-legacy-max-r",
        type=int,
        default=None,
        metavar="N",
        help="r≤N 的 peer 用 --peer-legacy-branch-template，否则用 --peer-branch-template",
    )
    p.add_argument(
        "--peer-min-r",
        type=int,
        default=None,
        metavar="N",
        help="横向 peer 起始 r（低于此值的已交付版不参与快照/比对；如 28 排除规则前旧版）",
    )
    p.add_argument(
        "--peer-snapshot-dir",
        type=Path,
        default=None,
        metavar="DIR",
        help="peer 快照根目录（每文件子目录 r{N}.swift）；离线横向比对",
    )
    p.add_argument(
        "--skip-horizontal-gate",
        action="store_true",
        help="跳过横向多样性脚本检查（仅纵向 vs HEAD）",
    )
    p.add_argument(
        "--agent-timeout",
        type=int,
        default=None,
        metavar="SECS",
        help=(
            f"单次 agent 总时长上限（默认 {AGENT_TIMEOUT_SECS}s={AGENT_TIMEOUT_SECS // 60}min；"
            f"fast-diversity 默认 20min），超时/卡住自动重试最多 {AGENT_TIMEOUT_RETRIES} 次"
        ),
    )
    p.add_argument(
        "--agent-idle-timeout",
        type=int,
        default=None,
        metavar="SECS",
        help=(
            f"agent 日志无增长判定卡住（默认 {AGENT_IDLE_TIMEOUT_SECS // 60}min；"
            f"Connection lost 后 {AGENT_IDLE_AFTER_RECONNECT_SECS // 60}min）"
        ),
    )
    p.add_argument(
        "--agent-timeout-retries",
        type=int,
        default=None,
        metavar="N",
        help=(
            f"agent 超时/卡住后额外重试次数（默认 {AGENT_TIMEOUT_RETRIES}，"
            f"共 1+N 次尝试）"
        ),
    )
    p.add_argument(
        "--agent-output-format",
        choices=("stream-json", "json", "text"),
        default=None,
        help=(
            "agent --print 输出格式（默认 stream-json，避免 text 缓冲导致日志长期无增长误杀）"
        ),
    )
    p.add_argument(
        "--failure-log",
        type=Path,
        default=None,
        metavar="PATH",
        help="流水线失败明细 TSV（phase/target/reason）；默认写入 logs/…/pipeline_failures.tsv",
    )
    return p.parse_args()


def main() -> int:
    global AGENT_TIMEOUT_SECS, AGENT_IDLE_TIMEOUT_SECS, AGENT_TIMEOUT_RETRIES, AGENT_OUTPUT_FORMAT
    args = parse_args()
    if args.koast_gate:
        args.skip_koast_gate = False
    else:
        args.skip_koast_gate = True
    if args.skip_all_gates:
        args.refactor_only = True
        args.no_commit = True
        args.skip_review_gate = True
        args.skip_koast_gate = True
        args.skip_build = True
        args.skip_final_review = True
        args.skip_horizontal_gate = True
        args.method_fix_rounds = 0
    if args.fast_diversity:
        args.lite_prompt = True
        args.stop_after_review = True
        args.skip_koast_gate = True
        args.skip_build = True
        args.skip_final_review = True
        args.no_commit = True
        if args.agent_timeout is None:
            AGENT_TIMEOUT_SECS = 20 * 60
        if args.agent_idle_timeout is None:
            AGENT_IDLE_TIMEOUT_SECS = 5 * 60

    # ── 合并审查门禁：归一旧 1.1/1.2/1.3 兼容别名 ──
    if (
        args.skip_supervision_gate
        and args.skip_refactor_check_gate
        and args.skip_skill_gate
    ):
        args.skip_review_gate = True
    if args.review_max_rounds is None:
        args.review_max_rounds = max(
            args.supervision_max_rounds,
            args.refactor_check_max_rounds,
            args.skill_max_rounds,
            REVIEW_MAX_ROUNDS_DEFAULT,
        )
    if (
        args.supervision_no_fix
        and args.refactor_check_no_fix
        and args.skill_no_fix
    ):
        args.review_no_fix = True
    if args.stop_after_supervision:
        args.stop_after_review = True
    if args.agent_timeout is not None:
        AGENT_TIMEOUT_SECS = args.agent_timeout
    if args.agent_idle_timeout is not None:
        AGENT_IDLE_TIMEOUT_SECS = args.agent_idle_timeout
    if args.agent_timeout_retries is not None:
        AGENT_TIMEOUT_RETRIES = max(0, args.agent_timeout_retries)
    if args.agent_output_format is not None:
        AGENT_OUTPUT_FORMAT = args.agent_output_format
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(line_buffering=True)
    project_root = resolve_project_root(args.project_root)
    layout = repo_layout(
        project_root,
        args.config.resolve(),
        micro_refactor_dir=args.micro_refactor_dir,
    )
    parallel = args.parallel or layout.cfg.agent_parallel_default
    # CURSOR_API_KEY 走环境变量，可并行；勿再压成 1。
    # 历史「API key 模式 → 1」是为 OAuth keychain 争用，现已不需要。
    if parallel > 1 and _cursor_api_key():
        print(f"\n==> API key 模式: 文件并行 ×{parallel}（环境变量鉴权，允许并发）")

    gate_seeds: list[str] | None = None
    if args.gate_seeds:
        gate_seeds = [s.strip() for s in args.gate_seeds.split(",") if s.strip()]
    if gate_seeds and args.seed_count is not None:
        raise SystemExit("不能同时使用 -s/--seed-count 与 --gate-seeds")
    if args.seed_count is not None and args.seed_count < 1:
        raise SystemExit("-s/--seed-count 须 ≥ 1")

    variation_seed = (
        args.variation_seed
        if args.variation_seed is not None
        else random.randrange(1_000_000)
    )

    peer_branches: tuple[str, ...] = ()
    if args.peer_branches:
        peer_branches = tuple(
            b.strip() for b in args.peer_branches.split(",") if b.strip()
        )
    horizontal_cfg = layout.cfg.horizontal_diversity
    if args.peer_branch_template:
        horizontal_cfg = dataclass_replace(
            horizontal_cfg, branch_template=args.peer_branch_template
        )
    if args.peer_legacy_branch_template:
        horizontal_cfg = dataclass_replace(
            horizontal_cfg, legacy_branch_template=args.peer_legacy_branch_template
        )
    if args.peer_legacy_max_r is not None:
        horizontal_cfg = dataclass_replace(
            horizontal_cfg, legacy_branch_max_r=args.peer_legacy_max_r
        )
    if args.peer_min_r is not None:
        horizontal_cfg = dataclass_replace(horizontal_cfg, peer_min_r=args.peer_min_r)
    set_active_peer_context(
        PeerContext(
            batch_r=args.batch_r,
            peer_branches=peer_branches,
            snapshot_dir=args.peer_snapshot_dir,
            cfg=horizontal_cfg,
            skip=args.skip_horizontal_gate,
        )
    )
    if args.batch_r is not None and not args.skip_horizontal_gate:
        peer_start = effective_peer_start_r(horizontal_cfg)
        extra = f" peer-min-r={peer_start}" if horizontal_cfg.peer_min_r is not None else ""
        print(
            f"  横向 peer: batch-r={args.batch_r}{extra} "
            f"(git {horizontal_cfg.branch_template.format(r='…')}…)"
        )

    try:
        return _main_pipeline(args, layout, parallel, variation_seed, gate_seeds)
    finally:
        if not args.dry_run and not args.regroup_gate_only:
            n = remove_kor_files(layout, dry_run=False)
            if n:
                print(f"\n==> 收尾 · 删除 KoR*.swift × {n}")
            remove_core_temp_snapshots(layout, dry_run=False)


def _main_pipeline(
    args: argparse.Namespace,
    layout: RepoLayout,
    parallel: int,
    variation_seed: int,
    gate_seeds: list[str] | None,
) -> int:
    print("ai-refactor — ko_ 批量流水线")
    print(f"  工具目录: {layout.tool_dir}")
    print(f"  工程目录: {layout.project_root}")
    print(f"  仓库根:   {layout.git_root}")
    print(f"  skill:    {layout.skill}")
    print(f"  micro:    {layout.micro_root}")
    print(f"  dry-run:  {args.dry_run}")
    print(f"  变换种子: {variation_seed}（每次随机；--variation-seed 可复现）")
    print(f"  agent-model: {args.agent_model}")
    print(
        f"  agent-timeout: {AGENT_TIMEOUT_SECS}s（总上限）"
        f"  idle: {AGENT_IDLE_TIMEOUT_SECS}s（无输出判定卡住；"
        f"重连 {AGENT_IDLE_AFTER_RECONNECT_SECS}s；"
        f"审查 {AGENT_REVIEW_IDLE_TIMEOUT_SECS}s）"
        f"  retries: {AGENT_TIMEOUT_RETRIES}（共 {1 + AGENT_TIMEOUT_RETRIES} 次）"
    )
    print(f"  agent-output: {AGENT_OUTPUT_FORMAT}")
    if args.lite_prompt:
        print("  lite-prompt: 是（精简 prompt）")
    if args.fast_diversity:
        print("  fast-diversity: 是（重构→审查后退出）")
    if args.skip_all_gates:
        print("  skip-all-gates: 是（仅重构 agent，无脚本核验/门禁/编译/commit）")
    if args.regroup_gate_only:
        gate = layout.cfg.regroup_gate
        n = args.seed_count if args.seed_count is not None else gate.seed_count
        if gate_seeds:
            print(f"  gate:     {len(gate_seeds)} seeds（--gate-seeds）")
        else:
            print(f"  gate:     {n} seeds（间隔 {gate.seed_interval_minutes}min）")

    checkpoint: str | None = None

    failure_log_path = (
        args.failure_log.resolve()
        if args.failure_log
        else layout.log_dir / "pipeline_failures.tsv"
    )
    init_failure_log(failure_log_path)
    print(f"  失败记录: {failure_log_path}")

    keys_file = args.keys_file
    if keys_file is None:
        env_kf = os.environ.get("API_KEYS_FILE", "").strip()
        if env_kf:
            keys_file = Path(env_kf)
    key_start = args.key_start_index
    if key_start is None:
        key_start = int(os.environ.get("KEY_START_INDEX", "1") or "1")
    key_start = max(1, key_start)
    n_keys = init_api_key_pool(
        keys_file=keys_file, start_index=key_start - 1
    )
    if n_keys > 0:
        print(
            f"  API key 池: {n_keys} 把，当前 #{_API_KEY_POOL_INDEX + 1}"
            + (
                "（额度或鉴权失败时自动切换）"
                if n_keys > 1
                else ""
            )
        )

    if args.regroup_gate_only:
        ensure_agent_logged_in(args.dry_run, args.skip_login)
        if not args.skip_build:
            baseline_rc = run_baseline_build_and_fix(
                layout,
                dry_run=args.dry_run,
                no_commit=args.no_commit,
            )
            if baseline_rc != 0:
                return baseline_rc
        return run_regroup_gate(
            layout,
            seeds=gate_seeds,
            seed_count=args.seed_count,
            start_from=args.gate_start_from,
            max_rounds=args.gate_max_rounds,
            no_fix=args.gate_no_fix,
            gate_fix_micro=args.gate_fix_micro,
            no_commit=args.no_commit,
            dry_run=args.dry_run,
            checkpoint=checkpoint,
        )

    ensure_agent_logged_in(args.dry_run, args.skip_login)

    branch_name = git_current_branch(layout.git_root)
    print(f"\n==> 在当前分支 {branch_name} 上直接重构")

    batches = resolve_batches(layout.cfg, args.only_file)
    set_active_batches(batches)
    skip_note = ", ".join(sorted(layout.cfg.skip_files)) or "（无）"
    all_files = [name for batch in batches for name in batch]
    print(
        f"\n==> 重构范围: {len(all_files)} 个文件"
        f"（{layout.cfg.core_dir} 下全部 *.swift，排除 {skip_note}）"
    )
    print("\n==> batch 计划:")
    for i, batch in enumerate(batches, 1):
        print(f"    {i}: {', '.join(batch)}")

    failed = 0
    review_ok = args.skip_review_gate
    koast_ok = args.skip_koast_gate
    xcodebuild_ok = args.skip_build

    first_forbidden: list[str] = []
    if all_files:
        _, first_forbidden = build_runtime_variation_block(all_files[0], variation_seed)

    if args.continue_refactor:
        snapshot_core_baseline(
            layout,
            args.dry_run,
            from_git_ref=refactor_baseline_git_ref(layout),
        )
    else:
        snapshot_core_baseline(layout, args.dry_run)

    peer_ctx = _ACTIVE_PEER_CONTEXT
    if peer_ctx is not None:
        snapshot_peer_cores(layout, peer_ctx, args.dry_run)

    run_meta = RefactorRunMeta(
        variation_seed=variation_seed,
        filenames=all_files,
        started_at=datetime.now().astimezone(),
        agent_model=args.agent_model if args.agent_model != "auto" else None,
        forbidden_families=first_forbidden or None,
    )

    refactor_t0 = time.monotonic()
    refactor_codes: list[int] = []
    refactor_committed = False

    if args.continue_refactor:
        if not git_refactor_commit_sha(layout.git_root):
            raise SystemExit(
                "--continue-refactor 需要 HEAD 上已有提交① "
                f"({COMMIT_MSG_REFACTOR})"
            )
        print("\n==> --continue-refactor: 跳过阶段 1，从门禁/编译续跑")
        refactor_committed = True
        run_meta.mark_refactor_done(0)
    else:
        # 正常流程：每个文件重构成功后立即跑合并审查门禁（重构→审查耦合，不等全部文件）
        review_per_file = not args.skip_review_gate and not args.refactor_only
        mode = (
            "逐方法（跳过1A）"
            if args.method_by_method and args.skip_structure_a
            else "逐方法（1A 结构 + 1B prompt 内联 peer/combo）"
            if args.method_by_method
            else "整文件"
        )
        for i, batch in enumerate(batches, 1):
            print(f"\n==> 阶段 1 · batch {i}/{len(batches)}（{mode} → 逐文件审查）")
            if not args.method_by_method and parallel > 1:
                print(f"    文件并行度: {min(parallel, len(batch))}（整文件 agent 同批并发）")
            codes = run_file_agents(
                layout,
                batch,
                args.dry_run,
                max(1, parallel),
                f"batch{i:02d}",
                variation_seed=variation_seed,
                lite_prompt=args.lite_prompt,
                agent_model=args.agent_model,
                review=review_per_file,
                review_max_rounds=args.review_max_rounds,
                review_no_fix=args.review_no_fix,
                method_by_method=args.method_by_method,
                method_fix_rounds=args.method_fix_rounds,
                skip_structure_a=args.skip_structure_a,
                verbose_prompt=args.verbose_prompt,
                skip_method_scan=not args.method_scan,
            )
            refactor_codes.extend(codes)
            failed += sum(1 for c in codes if c != 0)

        run_meta.mark_refactor_done(time.monotonic() - refactor_t0)

        if (
            not args.dry_run
            and not args.no_commit
            and refactor_codes
            and any(c == 0 for c in refactor_codes)
        ):
            refactor_committed = commit_project_baseline(
                layout,
                args.dry_run,
                message=COMMIT_MSG_REFACTOR,
                label="提交① ai 重构完成（阶段 1 后落盘，门禁继续）",
            )

    if refactor_codes and any(c == -1 for c in refactor_codes):
        stalled = sum(1 for c in refactor_codes if c == -1)
        print(
            f"\n==> 警告: {stalled}/{len(refactor_codes)} 个文件 refactor agent 超时/卡住"
            f"（每项最多 {1 + AGENT_TIMEOUT_RETRIES} 次，已跳过继续）"
        )
        failed += stalled

    if refactor_codes and all(c != 0 for c in refactor_codes):
        print("\n==> 警告: refactor 阶段无文件 agent 成功完成，仍尝试后续门禁/编译")
        record_pipeline_failure(
            "1-refactor", "ALL", "all_failed", f"{len(refactor_codes)} files"
        )
        failed += len(refactor_codes)

    if args.refactor_only:
        if not args.dry_run:
            run_meta.snapshot_fix_elapsed()
            stamp_refactor_metadata(layout, run_meta)
        print("\n==> --refactor-only: 重构完成，跳过后续步骤")
        print(f"    重构文件: {', '.join(all_files)}")
        print(f"    日志目录: {layout.log_dir}")
        return 0 if failed == 0 else 1

    # 阶段 1.1 合并审查门禁：
    # - 正常流程：已在重构后逐文件执行（run_file_agents 内），全量 0 违规时可跳过脚本复核
    # - --continue-refactor：跳过了阶段 1，逐文件审查未发生 → 在此对全部文件补跑一次完整审查
    if not args.skip_review_gate:
        if args.continue_refactor:
            review_rc = run_review_gate(
                layout,
                all_files,
                max_rounds=args.review_max_rounds,
                no_fix=args.review_no_fix,
                dry_run=args.dry_run,
                parallel=max(1, parallel),
                fast=True,
            )
            if review_rc != 0:
                failed += 1
                record_pipeline_failure(
                    "1.1-review", "ALL", "gate_fail", f"exit={review_rc}"
                )
            else:
                review_ok = True
        elif args.dry_run:
            review_ok = True
        elif refactor_codes and all(c == 0 for c in refactor_codes):
            print(
                "    ✓ 跳过阶段 1.1 脚本复核（全部文件逐文件审查已通过，0 违规）"
            )
            review_ok = True
        else:
            review_ok = run_script_hard_gate(
                layout,
                all_files,
                label="阶段 1.1 审查 · 脚本复核（部分文件未逐文件审查）",
                parallel=max(1, parallel),
            ) == 0
            if not review_ok:
                failed += 1
                record_pipeline_failure(
                    "1.1-review", "ALL", "script_gate_fail", "脚本硬门禁未通过"
                )

    if args.stop_after_review:
        if not args.dry_run:
            run_meta.snapshot_fix_elapsed()
            stamp_refactor_metadata(layout, run_meta)
        print("\n==> --stop-after-review: 审查门禁结束，跳过后续步骤")
        print(f"    重构文件: {', '.join(all_files)}")
        print(f"    日志目录: {layout.log_dir}")
        return 0 if failed == 0 else 1

    if not args.skip_koast_gate:
        koast_rc = run_koast_gate(
            layout,
            all_files,
            max_rounds=args.koast_max_rounds,
            no_fix=args.koast_no_fix,
            dry_run=args.dry_run,
            parallel=max(1, parallel),
        )
        if koast_rc != 0:
            failed += 1
            record_pipeline_failure(
                "1.5-koast", "ALL", "gate_fail", f"exit={koast_rc}"
            )
        else:
            koast_ok = True

    if (
        not args.dry_run
        and not args.no_commit
        and failed == 0
        and (args.skip_review_gate or review_ok)
        and (args.skip_koast_gate or koast_ok)
    ):
        if review_ok and args.skip_koast_gate:
            print("    ✓ 跳过提交前硬门禁（逐文件统一 scan 已通过）")
        elif run_script_hard_gate(
            layout,
            all_files,
            label="提交①前 · 脚本硬门禁",
            parallel=max(1, parallel),
        ) != 0:
            failed += 1
            record_pipeline_failure(
                "1.1-review", "ALL", "pre_commit_gate_fail", "提交①前脚本硬门禁"
            )
        elif not refactor_committed:
            if args.skip_build:
                run_meta.snapshot_fix_elapsed()
                stamp_refactor_metadata(
                    layout,
                    run_meta,
                    committed_at=datetime.now().astimezone(),
                )
            commit_project_baseline(
                layout,
                args.dry_run,
                message=COMMIT_MSG_REFACTOR,
                label="提交① ai 重构完成",
            )
            refactor_committed = True
        elif args.skip_build:
            run_meta.snapshot_fix_elapsed()
            stamp_refactor_metadata(
                layout,
                run_meta,
                committed_at=datetime.now().astimezone(),
            )
            commit_project_baseline(
                layout,
                args.dry_run,
                message=COMMIT_MSG_REFACTOR,
                label="提交① 更新元数据",
            )

    if not args.skip_build:
        if run_baseline_build_and_fix(
            layout,
            dry_run=args.dry_run,
            no_commit=args.no_commit,
            run_meta=run_meta if not args.dry_run and not args.no_commit else None,
            refactor_filenames=all_files,
        ) != 0:
            failed += 1
            xcodebuild_ok = False
            record_pipeline_failure("2-xcodebuild", "Runner", "build_fail", "见 xcodebuild.log")
        else:
            xcodebuild_ok = True

    if not args.skip_final_review:
        if args.skip_build and review_ok and (args.skip_koast_gate or koast_ok):
            print(
                "\n==> 跳过阶段 4 · 整体复审（未编译且前置门禁已通过）"
            )
        else:
            print("\n==> 阶段 4 · 整体复审（脚本硬门禁）")
            if run_script_hard_gate(
                layout, all_files, label="阶段 4 · 整体复审",
                parallel=max(1, parallel),
            ) != 0:
                failed += 1
                record_pipeline_failure(
                    "4-final-review", "ALL", "script_gate_fail", "脚本硬门禁未通过"
                )
    else:
        print("\n==> 跳过阶段 4 · 整体复审")

    if not args.dry_run and not args.skip_koast_gate:
        leftovers = collect_koast_violations(layout, all_files)
        if leftovers:
            print("\n==> 阶段 4.5 · KoAst 终检补修")
            repair_rc = run_koast_repair(
                layout,
                all_files,
                dry_run=args.dry_run,
                no_fix=args.koast_no_fix,
                max_rounds=2,
                title="KoAst 终检补修",
                parallel=max(1, parallel),
            )
            if repair_rc != 0:
                failed += 1
                record_pipeline_failure(
                    "4.5-koast-repair", "ALL", "repair_fail", f"exit={repair_rc}"
                )
            else:
                leftovers = collect_koast_violations(layout, all_files)
                if leftovers:
                    print("\n⚠ KoAst 标准化仍有违规（transform 已还原）:")
                    for name, hits in sorted(leftovers.items()):
                        print(format_report(hits, name))
                        record_pipeline_failure(
                            "4.5-koast-repair",
                            name,
                            "violations_remain",
                            f"{len(hits)} hits",
                        )
                    failed += 1

    if not args.dry_run and args.no_commit and failed == 0:
        run_meta.snapshot_fix_elapsed()
        stamp_refactor_metadata(layout, run_meta)

    if not args.dry_run:
        n_fail = flush_failure_log(
            failure_log_path, layout.log_dir / "pipeline_failures.tsv"
        )
        if n_fail:
            print(f"\n==> 失败记录 {n_fail} 项 → {failure_log_path}")

    print("\n" + "=" * 60)
    if failed:
        print(f"完成（{failed} 个阶段异常），日志: {layout.log_dir}")
        return 1
    print(f"完成。分支: {branch_name}  日志: {layout.log_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
