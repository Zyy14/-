#!/usr/bin/env python3
"""
KoAst 分阶段批量验证。

四个 stage 流程相同：跑完本批 seed → 失败则自动 koast-fix → 重跑至全绿 → 下一批。
各 stage seed **互不重复**：stage1=10, stage2=20, stage3=30, stage4=40（合计 100 个唯一 seed）。

用法:
  python3 batch/batch_validate.py -p /path/to/ios -v default --stage 1
  python3 batch/batch_validate.py -p /path/to/ios -v default --all
"""

from __future__ import annotations

import argparse
import fcntl
import os
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

STAGES: list[tuple[int, int]] = [
    (1, 10),
    (2, 20),
    (3, 30),
    (4, 40),
]


def total_seed_count() -> int:
    """全部 stage 所需唯一 seed 总数（10+20+30+40=100）。"""
    return sum(count for _, count in STAGES)


def seeds_for_stage(all_seeds: list[str], stage_no: int) -> list[str]:
    """按 stage 取互不重叠的 seed 切片；stage N 不含前面 stage 已用过的 seed。"""
    stage_map = dict(STAGES)
    if stage_no not in stage_map:
        raise KeyError(f"unknown stage: {stage_no}")
    offset = sum(count for no, count in STAGES if no < stage_no)
    count = stage_map[stage_no]
    end = offset + count
    if end > len(all_seeds):
        raise ValueError(
            f"stage {stage_no} needs {end} seeds but only {len(all_seeds)} generated"
        )
    return all_seeds[offset:end]


def assert_stages_disjoint(all_seeds: list[str]) -> None:
    """各 stage seed 集合两两不交。"""
    seen: set[str] = set()
    for stage_no, count in STAGES:
        chunk = seeds_for_stage(all_seeds, stage_no)
        if len(chunk) != count:
            raise ValueError(f"stage {stage_no}: expected {count} seeds, got {len(chunk)}")
        overlap = seen.intersection(chunk)
        if overlap:
            raise ValueError(
                f"stage {stage_no} overlaps prior stages: {sorted(overlap)[:5]}"
            )
        if len(set(chunk)) != len(chunk):
            raise ValueError(f"stage {stage_no} contains duplicate seeds")
        seen.update(chunk)

VERSION_TO_PROFILE = {
    "1.0": "swift10",
    "1.1": "swift11",
    "default": "default",
    "1.3": "default",
    "10": "swift10",
    "11": "swift11",
    "13": "default",
    "swift10": "swift10",
    "swift11": "swift11",
    "swift13": "default",
}


def script_dir() -> Path:
    return Path(__file__).resolve().parent


def micro_root() -> Path:
    return script_dir().parent


def normalize_version(raw: str) -> str:
    key = raw.strip().lower()
    if key in VERSION_TO_PROFILE:
        return VERSION_TO_PROFILE[key]
    raise SystemExit(f"unsupported version: {raw!r} (use 1.0, 1.1, default)")


def resolve_ios_and_repo(project_arg: Path) -> tuple[Path, Path]:
    p = project_arg.expanduser().resolve()
    if (p / "Runner").is_dir():
        ios = p
        repo = p.parent
    elif (p / "ios" / "Runner").is_dir():
        ios = p / "ios"
        repo = p
    else:
        raise SystemExit(
            f"-p must be iOS root (Runner/) or git root (ios/Runner/): {p}"
        )
    if not (ios / "Runner").is_dir():
        raise SystemExit(f"missing Runner under {ios}")
    return ios, repo


def profile_batch_dir_name(profile: str) -> str:
    allowed = ("swift10", "swift11", "default")
    if profile not in allowed:
        raise SystemExit(f"unknown profile: {profile}")
    return profile


def generate_seeds(count: int, start: datetime | None = None) -> list[str]:
    t = start or datetime.now().replace(second=0, microsecond=0)
    out: list[str] = []
    for i in range(count):
        cur = t + timedelta(minutes=i)
        out.append(cur.strftime("%Y-%m-%d-%H-%M"))
    return out


def write_seed_file(path: Path, seeds: list[str], header: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {header}", *seeds, ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def run_bash(
    micro: Path,
    script_rel: str,
    args: list[str],
    env: dict[str, str] | None = None,
) -> int:
    script = micro / script_rel
    if not script.is_file():
        raise SystemExit(f"missing script: {script}")
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.call(["bash", str(script), *args], env=merged, cwd=str(micro))


def workers_ready(micro: Path, profile: str) -> bool:
    batch_name = profile_batch_dir_name(profile)
    batch_dir = micro / "batch" / "project" / batch_name
    workers_env = {
        "swift10": "SEED_PROFILE_SWIFT10_WORKERS",
        "swift11": "SEED_PROFILE_SWIFT11_WORKERS",
        "default": "SEED_PROFILE_DEFAULT_WORKERS",
    }
    default_workers = {"swift10": 6, "swift11": 4, "default": 8}
    env_key = workers_env[profile]
    workers = int(os.environ.get(env_key, default_workers[profile]))
    for w in range(workers):
        if not (batch_dir / f"worker-{w}" / ".git").is_dir():
            return False
    return True


def repo_env_for_profile(profile: str, repo: Path) -> dict[str, str]:
    keys = {
        "swift10": "SEED_PROFILE_SWIFT10_REPO",
        "swift11": "SEED_PROFILE_SWIFT11_REPO",
        "default": "SEED_PROFILE_DEFAULT_REPO",
    }
    return {keys[profile]: str(repo)}


def staged_dir(micro: Path, profile: str) -> Path:
    name = profile_batch_dir_name(profile)
    return micro / "batch" / "project" / name / "staged"


def prepare_seeds(micro: Path, profile: str) -> Path:
    sd = staged_dir(micro, profile)
    sd.mkdir(parents=True, exist_ok=True)
    need = total_seed_count()
    all_seeds = generate_seeds(need)
    anchor_file = sd / "anchor.txt"
    if anchor_file.is_file():
        anchor = anchor_file.read_text(encoding="utf-8").strip()
        try:
            start = datetime.strptime(anchor, "%Y-%m-%d-%H-%M")
            all_seeds = generate_seeds(need, start=start)
        except ValueError:
            pass
    else:
        anchor_file.write_text(all_seeds[0] + "\n", encoding="utf-8")

    assert_stages_disjoint(all_seeds)

    for stage_no, count in STAGES:
        chunk = seeds_for_stage(all_seeds, stage_no)
        path = sd / f"stage_{stage_no}.txt"
        write_seed_file(
            path,
            chunk,
            (
                f"Swift {profile} staged validation stage {stage_no} "
                f"({count} seeds, disjoint from other stages)"
            ),
        )
    return sd / "stage_1.txt"


def init_workers(micro: Path, profile: str, repo: Path, force: bool) -> None:
    env = repo_env_for_profile(profile, repo)
    args = [profile]
    if force:
        args.append("--force")
    args.extend(["--repo", str(repo)])
    code = run_bash(micro, "batch/init-workers.sh", args, env=env)
    if code != 0:
        raise SystemExit(code)


def run_validate(micro: Path, profile: str, seed_file: Path, skip_build: bool) -> int:
    args = ["--profile", profile, "--seed-file", str(seed_file)]
    if skip_build:
        args.append("--skip-build")
    return run_bash(micro, "batch/validate.sh", args)


def rebuild_koast(micro: Path) -> int:
    ko_ast = micro / "packages" / "KoAst"
    cmd = (
        f'source "{micro / "lib" / "ko-ast-lib.sh"}" && '
        f'KO_AST_SKIP_RELEASE_BUILD=0 KO_AST_FORCE_BUILD=1 ko_ast_ensure_release "{ko_ast}"'
    )
    return subprocess.call(["bash", "-c", cmd], cwd=str(micro))


def invoke_koast_fix(
    micro: Path,
    ios: Path,
    profile: str,
    stage_no: int,
    fix_round: int,
    fix_dry_run: bool,
) -> int:
    batch_dir = stage_batch_dir(micro, profile)
    issues = batch_dir / "issues"
    if not issues.is_dir() or not list(issues.glob("*.txt")):
        print("error: 无 issues/ 可汇总，跳过 koast-fix", file=sys.stderr)
        return 1
    args = [
        "--batch-dir",
        str(batch_dir),
        "--project",
        str(ios),
        "--stage",
        str(stage_no),
        "--round",
        str(fix_round),
        "--profile",
        profile,
    ]
    if fix_dry_run:
        args.append("--dry-run")
    return run_bash(micro, "batch/koast_fix_batch.sh", args)


def stage_batch_dir(micro: Path, profile: str) -> Path:
    name = profile_batch_dir_name(profile)
    return micro / "batch" / "project" / name


@contextmanager
def batch_run_lock(micro: Path, profile: str):
    """Prevent concurrent batch_validate runs from resetting the same workers."""
    batch_dir = stage_batch_dir(micro, profile)
    batch_dir.mkdir(parents=True, exist_ok=True)
    lock_path = batch_dir / ".batch_validate.lock"
    handle = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        holder = ""
        try:
            holder = lock_path.read_text(encoding="utf-8").strip()
        except OSError:
            pass
        msg = f"error: 已有 batch_validate 在跑（lock: {lock_path}"
        if holder:
            msg += f", pid={holder}"
        msg += "），请勿重复启动"
        print(msg, file=sys.stderr)
        raise SystemExit(2)
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    try:
        yield
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass


def read_stage_summary(micro: Path, profile: str, seed_count: int) -> dict[str, int | list[str]]:
    batch_dir = stage_batch_dir(micro, profile)
    fail_file = batch_dir / "failures.txt"
    failed_lines: list[str] = []
    if fail_file.is_file():
        failed_lines = [
            ln.strip()
            for ln in fail_file.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
    fail_count = len(failed_lines)
    return {
        "total": seed_count,
        "ok": max(seed_count - fail_count, 0),
        "fail": fail_count,
        "failed_lines": failed_lines,
    }


def print_failure_hint(
    micro: Path,
    profile: str,
    stage_no: int,
    summary: dict[str, int | list[str]],
    *,
    auto_fix_exhausted: bool = False,
) -> None:
    batch_dir = stage_batch_dir(micro, profile)
    fail = batch_dir / "failures.txt"
    issues = batch_dir / "issues"
    log = batch_dir / "batch.log"
    total = int(summary["total"])
    fail_count = int(summary["fail"])
    print("\n=== 本批已全部跑完，存在失败 seed ===", file=sys.stderr)
    print(
        f"  Stage {stage_no}: {total} 个 seed 已跑完，"
        f"成功 {summary['ok']}，失败 {fail_count}",
        file=sys.stderr,
    )
    print("  策略: 本 stage 全部 seed 跑完后统一修复；全绿后再进下一 stage", file=sys.stderr)
    print(f"  log:      {log}", file=sys.stderr)
    if fail.is_file():
        print(f"  failures: {fail}", file=sys.stderr)
        for line in summary["failed_lines"][:15]:
            print(f"    {line}", file=sys.stderr)
        if fail_count > 15:
            print(f"    ... 共 {fail_count} 条", file=sys.stderr)
    if issues.is_dir():
        for f in sorted(issues.glob("*.txt"))[:8]:
            print(f"  issue:    {f}", file=sys.stderr)
    if auto_fix_exhausted:
        print("\n  自动 koast-fix 已达上限，请人工介入:", file=sys.stderr)
    else:
        print("\n  koast-fix 失败（如 agent login / CURSOR_API_KEY），或已用 --no-fix:", file=sys.stderr)
    print(
        f"  1. 查看 issues/ 或: bash batch/koast_fix_batch.sh --dry-run ...",
        file=sys.stderr,
    )
    print(
        "  2. 改 packages/KoAst/Sources → cd packages/KoAst && swift test",
        file=sys.stderr,
    )
    print(
        f"  3. 再跑: python3 batch/batch_validate.py ... -v ... --stage {stage_no}",
        file=sys.stderr,
    )
    print("  本 stage 全部通过后再进下一批 (--stage N+1 或 --all)\n", file=sys.stderr)


def run_stage(
    micro: Path,
    profile: str,
    stage_no: int,
    skip_build: bool,
    ios: Path,
    *,
    auto_fix: bool = True,
    max_fix_rounds: int = 5,
    fix_dry_run: bool = False,
) -> int:
    count = dict(STAGES)[stage_no]
    seed_file = staged_dir(micro, profile) / f"stage_{stage_no}.txt"
    if not seed_file.is_file():
        prepare_seeds(micro, profile)
    if not seed_file.is_file():
        raise SystemExit(f"missing seed file: {seed_file}")

    label = f"Stage {stage_no} ({count} seeds)"
    fix_round = 0

    while True:
        print(f"\n{'=' * 60}")
        print(f"▶ {label}" + (f" (fix round {fix_round})" if fix_round else ""))
        print(f"  profile:   {profile}")
        print(f"  seed file: {seed_file}")
        print("  policy:    单 seed 失败不中断，本批跑完后汇总 → koast-fix → 重跑")
        if auto_fix:
            print(f"  auto-fix:  on (max {max_fix_rounds} rounds)")
        else:
            print("  auto-fix:  off (--no-fix)")
        print(f"{'=' * 60}\n")

        code = run_validate(micro, profile, seed_file, skip_build)
        summary = read_stage_summary(micro, profile, count)
        if code == 0:
            print(f"\n✓ {label} 全部通过 ({count}/{count})\n")
            return 0

        if not auto_fix:
            print_failure_hint(micro, profile, stage_no, summary, auto_fix_exhausted=False)
            return code

        if fix_round >= max_fix_rounds:
            print(
                f"\nerror: Stage {stage_no} 仍失败，已达 max-fix-rounds={max_fix_rounds}",
                file=sys.stderr,
            )
            print_failure_hint(
                micro, profile, stage_no, summary, auto_fix_exhausted=True
            )
            return code

        fix_round += 1
        print(f"\n▶ 启动 koast-fix (round {fix_round}/{max_fix_rounds})…")
        fix_code = invoke_koast_fix(
            micro, ios, profile, stage_no, fix_round, fix_dry_run
        )
        if fix_code != 0:
            print(f"error: koast-fix exit={fix_code}", file=sys.stderr)
            print_failure_hint(
                micro,
                profile,
                stage_no,
                summary,
                auto_fix_exhausted=(fix_round >= max_fix_rounds),
            )
            return fix_code

        if fix_dry_run:
            print("  --fix-dry-run: 仅打印 prompt，不重跑 stage")
            return code

        print("\n▶ 重建 ko-ast …")
        if rebuild_koast(micro) != 0:
            print("error: ko-ast rebuild failed", file=sys.stderr)
            return 1
        print("▶ koast-fix 完成，重跑本 stage …\n")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=(
            "KoAst 分阶段批量验证：每 stage 流程相同（跑完→修 bug→全绿→下一批），"
            "各 stage seed 互不重复（10/20/30/40，共 100 个唯一 seed）"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument(
        "-p",
        "--project",
        required=True,
        metavar="DIR",
        help="iOS 工程根 (含 Runner/) 或 git 根 (含 ios/Runner/)",
    )
    p.add_argument(
        "-v",
        "--version",
        required=True,
        metavar="VER",
        help="Batch profile: 1.0 | 1.1 | default (aliases: 1.3, swift13)",
    )
    p.add_argument(
        "--stage",
        type=int,
        choices=[1, 2, 3, 4],
        help="只跑指定阶段 (1=10, 2=20, 3=30, 4=40 seeds；各 stage 互不重复)",
    )
    p.add_argument(
        "--all",
        action="store_true",
        help="连续跑阶段 1→4，任一失败即停止",
    )
    p.add_argument(
        "--prepare-only",
        action="store_true",
        help="只 init worker + 生成 seed 文件，不跑 validate",
    )
    p.add_argument(
        "--force-init",
        action="store_true",
        help="强制重新拷贝 worker",
    )
    p.add_argument(
        "--skip-build",
        action="store_true",
        help="validate 时跳过 xcodebuild",
    )
    p.add_argument(
        "--no-fix",
        action="store_true",
        help="失败后不自动启动 koast-fix（默认会自动修 KoAst 并重跑本 stage）",
    )
    p.add_argument(
        "--max-fix-rounds",
        type=int,
        default=5,
        metavar="N",
        help="每 stage 最多自动 koast-fix 轮数（默认 5）",
    )
    p.add_argument(
        "--fix-dry-run",
        action="store_true",
        help="koast-fix 只打印 prompt，不调用 agent、不重跑",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    profile = normalize_version(args.version)
    micro = micro_root()
    ios, repo = resolve_ios_and_repo(Path(args.project))

    print(f"micro-root: {micro}")
    print(f"ios:        {ios}")
    print(f"git repo:   {repo}")
    print(f"profile:    {profile} ({args.version})")

    if not workers_ready(micro, profile) or args.force_init:
        print("\n▶ init workers")
        init_workers(micro, profile, repo, force=args.force_init)
    else:
        print("\n▶ workers already present (skip init; use --force-init to recopy)")

    print("\n▶ generate staged seed files (disjoint per stage)")
    prepare_seeds(micro, profile)
    print(f"  staged dir: {staged_dir(micro, profile)}")
    print(f"  unique seeds: {total_seed_count()} total across 4 stages")

    if args.prepare_only:
        print("\n✓ prepare-only done")
        return 0

    with batch_run_lock(micro, profile):
        return _run_stages(args, micro, profile, ios)


def _run_stages(args, micro: Path, profile: str, ios: Path) -> int:
    stage_kw = {
        "auto_fix": not args.no_fix,
        "max_fix_rounds": args.max_fix_rounds,
        "fix_dry_run": args.fix_dry_run,
    }

    if args.all:
        for stage_no, stage_count in STAGES:
            code = run_stage(
                micro, profile, stage_no, args.skip_build, ios, **stage_kw
            )
            if code != 0:
                remaining = [n for n, _ in STAGES if n > stage_no]
                if remaining:
                    print(
                        f"\n--all 暂停: Stage {stage_no} 未全绿，"
                        f"未执行 Stage {'/'.join(str(n) for n in remaining)}",
                        file=sys.stderr,
                    )
                return code
            if stage_no < STAGES[-1][0]:
                print(f"▶ Stage {stage_no} 已全部通过，进入 Stage {stage_no + 1}…")
        print("\n✓ all 4 stages passed (100 unique seeds: 10+20+30+40 per stage)\n")
        return 0

    stage_no = args.stage if args.stage is not None else 1
    return run_stage(
        micro, profile, stage_no, args.skip_build, ios, **stage_kw
    )


if __name__ == "__main__":
    sys.exit(main())
