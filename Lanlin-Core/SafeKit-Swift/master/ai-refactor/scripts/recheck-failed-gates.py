#!/usr/bin/env python3
"""对检查失败的版本只跑脚本硬门禁复检（不派 agent、不改代码）。

注意：
- 复检针对 **已 commit** 的分支内容；工作区 `ios/Runner/src/Core` 若有未提交改动，
  会先 `git stash push` 暂存（message=recheck-temp），复检结束后 `stash pop` 还原。
- 不会 `git checkout -- Core` 丢弃改动。
"""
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
    format_skill_report,
    remove_core_temp_snapshots,
    repo_layout,
    resolve_batches,
    set_active_batches,
    set_active_peer_context,
    snapshot_core_baseline,
    snapshot_peer_cores,
)

STASH_MSG = "recheck-temp"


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


def stash_core_if_dirty(git_root: Path) -> bool:
    cp = git(git_root, "status", "--porcelain", "--", "ios/Runner/src/Core")
    if not cp.stdout.strip():
        return False
    git(git_root, "stash", "push", "-m", STASH_MSG, "--", "ios/Runner/src/Core")
    return True


def pop_recheck_stash(git_root: Path) -> None:
    cp = git(git_root, "stash", "list")
    if STASH_MSG not in cp.stdout:
        return
    git(git_root, "stash", "pop")
    print("  已还原 recheck 前 stash 的 Core 工作区改动", flush=True)


def main() -> int:
    p = argparse.ArgumentParser(description="门禁失败版本纯脚本复检（不派 agent）")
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
        help="python format 模板（或设 PEER_BRANCH_TEMPLATE）",
    )
    p.add_argument(
        "--state-dir",
        type=Path,
        default=Path(os.environ["STATE_DIR"]) if os.environ.get("STATE_DIR") else None,
        required="STATE_DIR" not in os.environ,
        help="batch 状态目录（或设环境变量 STATE_DIR）",
    )
    p.add_argument("--start", type=int, default=3)
    p.add_argument("--end", type=int, default=10)
    p.add_argument("--only", type=str, default="")
    p.add_argument(
        "--only-files",
        type=str,
        default="",
        help="仅复检指定文件，逗号分隔",
    )
    args = p.parse_args()
    only_files = None
    if args.only_files.strip():
        only_files = [x.strip() for x in args.only_files.replace(" ", ",").split(",") if x.strip()]

    ios_dir = args.ios_dir or (args.git_root / "ios")
    if args.only.strip():
        rs = [int(x.strip()) for x in args.only.split(",") if x.strip()]
    else:
        rs = list(range(args.start, args.end + 1))

    args.state_dir.mkdir(parents=True, exist_ok=True)
    report = args.state_dir / f"recheck_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    lines_out: list[str] = [f"=== recheck {datetime.now()} ===", ""]

    def log(msg: str) -> None:
        print(msg, flush=True)
        lines_out.append(msg)

    layout = repo_layout(ios_dir, DEFAULT_CONFIG)
    batches = resolve_batches(layout.cfg, only_files)
    set_active_batches(batches)
    all_files = [n for b in batches for n in b]
    results: list[tuple[int, str, int]] = []
    start_branch = git(args.git_root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    checked_out = False

    for r in rs:
        br = branch_for(args.peer_template, r)
        log(f"========== r={r} {br} ==========")
        cp = git(args.git_root, "checkout", br)
        if cp.returncode != 0:
            log(f"checkout fail: {cp.stderr.strip()}")
            results.append((r, "CHECKOUT_FAIL", -1))
            continue
        checked_out = True

        stashed = stash_core_if_dirty(args.git_root)
        if stashed:
            log("  Core 有未提交改动 → 已 stash（recheck-temp），复检后 pop 还原")

        clear_scan_context_cache()
        snapshot_core_baseline(layout, False, from_git_ref=args.base_branch)
        h_cfg = dataclass_replace(
            layout.cfg.horizontal_diversity,
            branch_template=args.peer_template,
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

        by_file = collect_script_hard_violations(layout, all_files, parallel=4)
        total = sum(len(v) for v in by_file.values())
        if not by_file:
            log(f"RESULT r={r} PASS (0 violations)")
            results.append((r, "PASS", 0))
            ref = git(
                args.git_root,
                "log",
                br,
                "--grep=feat(ios): ai-refactor ko_ batch rewrite",
                "-1",
                "--format=%H",
            ).stdout.strip()
            fix = git(
                args.git_root,
                "log",
                br,
                "--grep=fix(ios): ai-refactor compile fixes",
                "-1",
                "--format=%H",
            ).stdout.strip()
            head = git(args.git_root, "log", "-1", "--oneline", br).stdout.strip()
            (args.state_dir / f"done_r{r}").write_text(
                "\n".join(
                    [
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        f"branch={br}",
                        f"refactor_commit={ref}",
                        f"compile_fix_commit={fix}",
                        "recheck=pass",
                        head,
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            for name in (f"fail_r{r}", f"fail_r{r}.reason", f"fail_r{r}.failures.tsv"):
                pth = args.state_dir / name
                if pth.exists():
                    pth.unlink()
        else:
            log(f"RESULT r={r} FAIL ({total} hard violations, {len(by_file)} files)")
            results.append((r, "FAIL", total))
            for name, hits in sorted(by_file.items()):
                log(format_skill_report(hits, name).rstrip())
            (args.state_dir / f"fail_r{r}").write_text(
                datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "\n", encoding="utf-8"
            )
            (args.state_dir / f"fail_r{r}.reason").write_text(
                f"recheck: {total} hard violations in {len(by_file)} files\n",
                encoding="utf-8",
            )

        remove_core_temp_snapshots(layout, dry_run=False)
        set_active_peer_context(None)
        clear_scan_context_cache()
        if stashed:
            pop_recheck_stash(args.git_root)
        log("")

    if checked_out and start_branch:
        git(args.git_root, "checkout", start_branch)
    else:
        log(f"保持当前分支（未切换版本分支；原分支 {start_branch or '?'}）")

    summary = ["r\tbranch\tstatus\ttime\tnote"]
    max_r = max(rs) if rs else args.end
    for r in range(1, max_r + 1):
        br = branch_for(args.peer_template, r)
        done = args.state_dir / f"done_r{r}"
        fail = args.state_dir / f"fail_r{r}"
        if done.exists():
            summary.append(
                f"{r}\t{br}\tOK\t{done.read_text(encoding='utf-8').splitlines()[0]}\trecheck"
            )
        elif fail.exists():
            reason_p = args.state_dir / f"fail_r{r}.reason"
            reason = reason_p.read_text(encoding="utf-8").strip() if reason_p.exists() else ""
            summary.append(
                f"{r}\t{br}\tFAIL\t{fail.read_text(encoding='utf-8').strip()}\t{reason[:100]}"
            )
    (args.state_dir / "summary.tsv").write_text("\n".join(summary) + "\n", encoding="utf-8")

    log("=== SUMMARY ===")
    for r, status, n in results:
        extra = f" ({n} violations)" if status == "FAIL" else ""
        log(f"  r{r}: {status}{extra}")
    log(f"report: {report}")
    report.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
    if (args.state_dir / "summary.tsv").exists():
        print((args.state_dir / "summary.tsv").read_text(encoding="utf-8"))
    return 0 if all(s == "PASS" for _, s, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
