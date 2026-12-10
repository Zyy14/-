#!/usr/bin/env python3
"""对门禁失败的版本做最小改动定向修复（仅违规文件，review agent 只动违规方法）。"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import replace as dataclass_replace
from datetime import datetime
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL))

from run import (  # noqa: E402
    DEFAULT_CONFIG,
    PeerContext,
    clear_scan_context_cache,
    collect_script_hard_violations,
    commit_project_baseline,
    format_skill_report,
    remove_core_temp_snapshots,
    repo_layout,
    resolve_batches,
    run_baseline_build_and_fix,
    run_review_gate,
    run_script_hard_gate,
    set_active_batches,
    set_active_peer_context,
    set_cursor_api_key,
    snapshot_core_baseline,
    snapshot_peer_cores,
)

GATE_FIX_MSG = "fix(ios): ai-refactor gate fixes"
COMPILE_FIX_GREP = "fix(ios): ai-refactor compile fixes"


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def branch_for(peer_template: str, r: int) -> str:
    return peer_template.format(r=r)


def load_api_key(keys_file: Path | None) -> None:
    if os.environ.get("CURSOR_API_KEY", "").strip():
        set_cursor_api_key(os.environ["CURSOR_API_KEY"].strip())
        return
    if keys_file and keys_file.is_file():
        for line in keys_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                set_cursor_api_key(line)
                print(f"  API key 尾号 …{line[-8:]}", flush=True)
                return
    raise SystemExit("需要 CURSOR_API_KEY 或 --keys-file")


def _parse_only_files(raw: str | None) -> list[str] | None:
    if not raw or not raw.strip():
        return None
    return [x.strip() for x in raw.replace(" ", ",").split(",") if x.strip()]


def setup_context(
    layout,
    peer_template: str,
    base_branch: str,
    r: int,
    *,
    only_files: list[str] | None = None,
) -> list[str]:
    batches = resolve_batches(layout.cfg, only_files)
    set_active_batches(batches)
    all_files = [n for b in batches for n in b]
    clear_scan_context_cache()
    # tip 补修不沿用他次 run 的 1B-select 锁表（否则会假阳性 combo_locked_mismatch）
    locked = layout.log_dir / "combo_locked_registry.tsv"
    if locked.exists():
        locked.unlink()
    snapshot_core_baseline(layout, False, from_git_ref=base_branch)
    h_cfg = dataclass_replace(
        layout.cfg.horizontal_diversity,
        branch_template=peer_template,
        peer_min_r=1,
    )
    peer_ctx = PeerContext(
        batch_r=r,
        peer_branches=(),
        snapshot_dir=None,
        cfg=h_cfg,
        skip=False,
    )
    set_active_peer_context(peer_ctx)
    snapshot_peer_cores(layout, peer_ctx, False)
    return all_files


def teardown(layout) -> None:
    remove_core_temp_snapshots(layout, False)
    set_active_peer_context(None)
    clear_scan_context_cache()


def _has_core_changes(git_root: Path) -> bool:
    cp = git(git_root, "status", "--porcelain", "--", "ios/Runner/src/Core")
    return bool(cp.stdout.strip())


def mark_done(state_dir: Path, r: int, br: str, git_root: Path) -> None:
    ref = git(
        git_root,
        "log",
        br,
        "--grep=feat(ios): ai-refactor ko_ batch rewrite",
        "-1",
        "--format=%H",
    ).stdout.strip()
    fix = git(
        git_root,
        "log",
        br,
        "--grep=fix(ios): ai-refactor compile fixes",
        "-1",
        "--format=%H",
    ).stdout.strip()
    gate = git(git_root, "log", br, "--grep", GATE_FIX_MSG, "-1", "--format=%H").stdout.strip()
    head = git(git_root, "log", "-1", "--oneline", br).stdout.strip()
    lines = [
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        f"branch={br}",
        f"refactor_commit={ref}",
        f"compile_fix_commit={fix}",
    ]
    if gate:
        lines.append(f"gate_fix_commit={gate}")
    lines.extend(["gate_fix=pass", head, ""])
    (state_dir / f"done_r{r}").write_text("\n".join(lines), encoding="utf-8")
    for name in (f"fail_r{r}", f"fail_r{r}.reason", f"fail_r{r}.failures.tsv"):
        p = state_dir / name
        if p.exists():
            p.unlink()


def _compile_fix_sha(git_root: Path, br: str) -> str:
    return git(
        git_root, "log", br, f"--grep={COMPILE_FIX_GREP}", "-1", "--format=%H"
    ).stdout.strip()


def _run_xcodebuild_phase(layout, all_files: list[str], *, dry_run: bool) -> int:
    print("\n==> 阶段 3 · xcodebuild（门禁后修编译）", flush=True)
    return run_baseline_build_and_fix(
        layout,
        dry_run=dry_run,
        no_commit=False,
        refactor_filenames=all_files,
    )


def mark_fail(state_dir: Path, r: int, reason: str) -> None:
    (state_dir / f"fail_r{r}").write_text(
        datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "\n", encoding="utf-8"
    )
    (state_dir / f"fail_r{r}.reason").write_text(reason + "\n", encoding="utf-8")


def fix_one(
    layout,
    *,
    git_root: Path,
    peer_template: str,
    base_branch: str,
    state_dir: Path,
    r: int,
    review_rounds: int,
    parallel: int,
    dry_run: bool,
    only_files: list[str] | None = None,
) -> bool:
    br = branch_for(peer_template, r)
    print(f"\n{'=' * 60}\n修复 r={r} {br}\n{'=' * 60}", flush=True)

    cp = git(git_root, "checkout", br)
    if cp.returncode != 0:
        print(f"checkout 失败: {cp.stderr.strip()}", flush=True)
        mark_fail(state_dir, r, f"checkout fail: {cp.stderr.strip()}")
        return False

    all_files = setup_context(
        layout, peer_template, base_branch, r, only_files=only_files
    )
    by_file = collect_script_hard_violations(layout, all_files, parallel=parallel)
    if not by_file:
        print(f"  r={r} 已无硬违规", flush=True)
        if dry_run:
            teardown(layout)
            return False
        if _compile_fix_sha(git_root, br):
            print(f"  r={r} 已有提交② compile fix，标记完成", flush=True)
            mark_done(state_dir, r, br, git_root)
            teardown(layout)
            return True
        build_rc = _run_xcodebuild_phase(layout, all_files, dry_run=False)
        teardown(layout)
        if build_rc == 0:
            print(f"  ✓ r={r} xcodebuild 完成", flush=True)
            mark_done(state_dir, r, br, git_root)
            return True
        mark_fail(state_dir, r, "xcodebuild/compile fix failed (no gate violations)")
        return False

    violators = sorted(by_file.keys())
    total = sum(len(v) for v in by_file.values())
    print(f"  初始违规: {total} 条 / {len(violators)} 文件", flush=True)
    for name in violators:
        print(format_skill_report(by_file[name], name), flush=True)

    if dry_run:
        teardown(layout)
        return False

    rc = run_review_gate(
        layout,
        violators,
        max_rounds=review_rounds,
        no_fix=False,
        dry_run=False,
        parallel=max(1, parallel),
        title=f"r={r} · 门禁定向修复（{len(violators)} 文件）",
        fast=True,
    )

    if rc == 0 or _has_core_changes(git_root):
        committed = commit_project_baseline(
            layout,
            False,
            message=GATE_FIX_MSG,
            label=f"提交 gate 修复 r={r}",
        )
        if committed:
            print("  已提交 gate 修复", flush=True)

    by_file = collect_script_hard_violations(layout, all_files, parallel=parallel)
    final_rc = run_script_hard_gate(
        layout, all_files, label=f"r={r} 复检", parallel=parallel
    )

    if final_rc != 0:
        teardown(layout)
        remain = sum(len(v) for v in by_file.values())
        print(f"  ✗ r={r} 仍有 {remain} 条硬违规 (review exit={rc})", flush=True)
        mark_fail(state_dir, r, f"gate fix: {remain} hard violations remain (review rc={rc})")
        return False

    print(f"  ✓ r={r} 门禁修复成功", flush=True)
    # 修编译可能再次引入 forbidden/quota；须 gate→build→gate 闭环
    for attempt in range(1, 3):
        teardown(layout)
        build_rc = _run_xcodebuild_phase(layout, all_files, dry_run=False)
        if build_rc != 0:
            mark_fail(state_dir, r, f"xcodebuild/compile fix failed after gate fix (attempt {attempt})")
            return False
        all_files = setup_context(
            layout, peer_template, base_branch, r, only_files=only_files
        )
        by_file = collect_script_hard_violations(layout, all_files, parallel=parallel)
        final_rc = run_script_hard_gate(
            layout, all_files, label=f"r={r} 编译后复检#{attempt}", parallel=parallel
        )
        if final_rc == 0:
            print(f"  ✓ r={r} 编译后复检通过", flush=True)
            teardown(layout)
            mark_done(state_dir, r, br, git_root)
            return True
        violators = sorted(by_file.keys())
        remain = sum(len(v) for v in by_file.values())
        print(f"  ⚠ 编译后复现 {remain} 条硬违规，再定向修（attempt {attempt})", flush=True)
        for name in violators:
            print(format_skill_report(by_file[name], name), flush=True)
        rc = run_review_gate(
            layout,
            violators,
            max_rounds=review_rounds,
            no_fix=False,
            dry_run=False,
            parallel=max(1, parallel),
            title=f"r={r} · 编译后回潮修复（{len(violators)} 文件）",
            fast=True,
        )
        if rc == 0 or _has_core_changes(git_root):
            commit_project_baseline(
                layout,
                False,
                message=GATE_FIX_MSG,
                label=f"提交 gate 修复 r={r} post-compile#{attempt}",
            )
        by_file = collect_script_hard_violations(layout, all_files, parallel=parallel)
        if run_script_hard_gate(
            layout, all_files, label=f"r={r} 回潮后复检#{attempt}", parallel=parallel
        ) != 0:
            teardown(layout)
            remain = sum(len(v) for v in by_file.values())
            mark_fail(
                state_dir,
                r,
                f"gate fix post-compile: {remain} hard violations remain (attempt {attempt})",
            )
            return False

    teardown(layout)
    mark_fail(state_dir, r, "gate/compile churn exceeded 2 post-compile repair attempts")
    return False


def main() -> int:
    p = argparse.ArgumentParser(description="门禁失败版本最小改动定向修复")
    p.add_argument(
        "--git-root",
        type=Path,
        default=Path(os.environ["GIT_ROOT"]) if os.environ.get("GIT_ROOT") else None,
        required="GIT_ROOT" not in os.environ,
        help="目标 git 仓库根目录（或设环境变量 GIT_ROOT）",
    )
    p.add_argument("--ios-dir", type=Path, default=None)
    p.add_argument(
        "--base-branch",
        default=os.environ.get("BASE_BRANCH") or None,
        required="BASE_BRANCH" not in os.environ,
        help="base 分支（或设环境变量 BASE_BRANCH）",
    )
    p.add_argument(
        "--peer-template",
        default=os.environ.get("PEER_BRANCH_TEMPLATE") or None,
        required="PEER_BRANCH_TEMPLATE" not in os.environ,
        help="python format 模板，如 B_Stage/ai_2.0_{r}（或设 PEER_BRANCH_TEMPLATE）",
    )
    p.add_argument(
        "--state-dir",
        type=Path,
        default=Path(os.environ["STATE_DIR"]) if os.environ.get("STATE_DIR") else None,
        required="STATE_DIR" not in os.environ,
        help="batch 状态目录（或设环境变量 STATE_DIR）",
    )
    p.add_argument("--start", type=int, default=3, help="起始 r（含）")
    p.add_argument("--end", type=int, default=10, help="结束 r（含）")
    p.add_argument("--only", type=str, default="", help="仅指定版本，逗号分隔如 4,6,10")
    p.add_argument(
        "--only-files",
        type=str,
        default="",
        help="仅扫描/修复指定文件，逗号分隔如 KoData.swift,KoBusinessLogic.swift",
    )
    p.add_argument(
        "--review-rounds",
        type=int,
        default=6,
        help="review agent 最大轮次（默认 6；无违规 1 轮即过，与 batch REVIEW_MAX_ROUNDS 对齐）",
    )
    p.add_argument("--parallel", type=int, default=4)
    p.add_argument("--keys-file", type=Path, default=None)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    only_files = _parse_only_files(args.only_files)

    ios_dir = args.ios_dir or (args.git_root / "ios")
    keys_file = args.keys_file or (args.state_dir / ".api_keys")

    if args.only.strip():
        rs = [int(x.strip()) for x in args.only.split(",") if x.strip()]
    else:
        rs = list(range(args.start, args.end + 1))

    args.state_dir.mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        load_api_key(keys_file if keys_file.exists() else None)

    layout = repo_layout(ios_dir, DEFAULT_CONFIG)
    layout.log_dir.mkdir(parents=True, exist_ok=True)

    ok = 0
    for r in rs:
        if fix_one(
            layout,
            git_root=args.git_root,
            peer_template=args.peer_template,
            base_branch=args.base_branch,
            state_dir=args.state_dir,
            r=r,
            review_rounds=args.review_rounds,
            parallel=args.parallel,
            dry_run=args.dry_run,
            only_files=only_files,
        ):
            ok += 1

    git(args.git_root, "checkout", args.base_branch)
    print(f"\n完成: {ok}/{len(rs)} 版本通过", flush=True)
    return 0 if ok == len(rs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
