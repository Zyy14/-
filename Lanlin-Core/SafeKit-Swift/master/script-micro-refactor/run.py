#!/usr/bin/env python3
"""
KoAst 微重构入口：默认跑完整流水线（scripts/transform-all.py）。
KoAst build 会写入 git fingerprint stamp；run 时 fingerprint 变化才 rebuild。

示例:
  python3 run.py -p /path/to/ios/
  python3 run.py -p ./ --seed 88
  python3 run.py -p /path/to/ios/ --dry-run
  python3 run.py -p /path/to/ios/ --skip-ko-ast-rebuild   # batch worker：跳过 rebuild
  python3 run.py validate seed 42
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

SUBCOMMANDS = frozenset({"format", "validate", "batch", "regroup", "agent", "cursor-fix", "koast-fix"})

VALIDATE_SCRIPTS = {
    "seed": "validate/seed-validate.sh",
    "step": "validate/step-validate.sh",
    "full": "validate/full-validate.sh",
    "func-wrapper": "validate/func-wrapper-validate.sh",
}

BATCH_SCRIPTS = {
    "seed-batch": "batch/seed-batch.sh",
    "split": "batch/split-seeds.sh",
    "void-merge": "batch/void-merge-seeds.sh",
    "return-wrap": "batch/return-wrap-seeds.sh",
    "func-wrapper": "batch/func-wrapper-seeds.sh",
    "cf": "batch/cf-seeds.sh",
    "swift10": "batch/run-swift10.sh",
    "swift11": "batch/run-swift11.sh",
    "default": "batch/run-default.sh",
}

REGROUP_SCRIPTS = {
    "seed-test": "regroup/seed-test.sh",
    "auto-fix": "regroup/auto-fix.sh",
}


def package_root() -> Path:
    return Path(__file__).resolve().parent


def looks_like_project_root(path: Path) -> bool:
    """-p 工程根：目录即可，不要求存在 Runner/（原生工程如 Keeper 无 Runner）。"""
    return path.is_dir()


def default_project_root() -> Path:
    raw = os.environ.get("KO_AST_PROJECT_ROOT", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return package_root().parent.resolve()


def env_with_project(project_root: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["KO_AST_PROJECT_ROOT"] = str(project_root)
    return env


def script_path(relative: str) -> Path:
    root = package_root()
    if relative.startswith("batch/") and (root / relative).is_file():
        return root / relative
    return root / "scripts" / relative


def run_bash(relative: str, args: list[str], env: dict[str, str]) -> int:
    path = script_path(relative)
    if not path.is_file():
        raise SystemExit(f"脚本不存在: {path}")
    return subprocess.call(["bash", str(path), *args], env=env)


def dispatch_subcommand(cmd: str, args: list[str], env: dict[str, str]) -> int:
    if cmd == "format":
        # format 子命令：若未显式传路径，用 -p / KO_AST_PROJECT_ROOT
        fmt_args = list(args)
        if not fmt_args or fmt_args[0].startswith("-"):
            fmt_args = [env["KO_AST_PROJECT_ROOT"], *fmt_args]
        return run_bash("format-runner.sh", fmt_args, env)
    if cmd == "cursor-fix":
        return run_bash("agent/cursor-fix.sh", args, env)
    if cmd in ("agent", "koast-fix"):
        return run_bash("agent/koast-fix.sh", args, env)
    if cmd == "validate":
        if not args:
            raise SystemExit("usage: run.py validate {seed|step|full|func-wrapper} ...")
        sub, rest = args[0], args[1:]
        rel = VALIDATE_SCRIPTS.get(sub)
        if not rel:
            raise SystemExit(f"unknown validate subcommand: {sub}")
        return run_bash(rel, rest, env)
    if cmd == "batch":
        if not args:
            raise SystemExit(
                "usage: run.py batch {seed-batch|split|void-merge|return-wrap|func-wrapper|cf} ..."
            )
        sub, rest = args[0], args[1:]
        rel = BATCH_SCRIPTS.get(sub)
        if not rel:
            raise SystemExit(f"unknown batch subcommand: {sub}")
        return run_bash(rel, rest, env)
    if cmd == "regroup":
        if not args:
            raise SystemExit("usage: run.py regroup {seed-test|auto-fix} ...")
        sub, rest = args[0], args[1:]
        rel = REGROUP_SCRIPTS.get(sub)
        if not rel:
            raise SystemExit(f"unknown regroup subcommand: {sub}")
        return run_bash(rel, rest, env)
    raise SystemExit(f"unknown command: {cmd}")


def run_transform_all(args: list[str], env: dict[str, str]) -> int:
    transform = package_root() / "scripts" / "transform-all.py"
    if not transform.is_file():
        raise SystemExit(f"流水线脚本不存在: {transform}")
    return subprocess.call([sys.executable, str(transform), *args], env=env)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="KoAst 微重构入口（默认执行完整 transform 流水线）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "-p",
        "--project-root",
        metavar="DIR",
        help="iOS 工程根目录（-p）；Flutter 多为 …/ios，原生可为工程根（不要求 Runner/）",
    )
    parser.add_argument(
        "--skip-format",
        action="store_true",
        help="流水线结束后跳过 swift-format（默认用 Xcode 自带 xcrun swift-format）",
    )
    parser.add_argument(
        "--skip-ko-ast-rebuild",
        action="store_true",
        help="跳过 KoAst release rebuild（batch worker 用；单独 run 时默认按 fingerprint 自动 rebuild）",
    )
    return parser


def hint_missing_project_flag(path: str) -> None:
    candidate = Path(path).expanduser()
    if looks_like_project_root(candidate.resolve()):
        raise SystemExit(
            f"请用 -p 指定工程根目录，例如:\n"
            f"  python3 run.py -p {path} ..."
        )


def resolve_cli_project_root(explicit: str | None, rest: list[str]) -> tuple[Path, list[str]]:
    if explicit:
        return Path(explicit).expanduser().resolve(), rest
    if rest and not rest[0].startswith("-") and looks_like_project_root(Path(rest[0]).expanduser()):
        hint_missing_project_flag(rest[0])
    return default_project_root(), rest


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args, rest = parser.parse_known_args(argv)

    project_root, transform_args = resolve_cli_project_root(args.project_root, rest)
    env = env_with_project(project_root)
    if args.skip_ko_ast_rebuild:
        env["KO_AST_SKIP_RELEASE_BUILD"] = "1"
        transform_args = ["--skip-ko-ast-rebuild", *transform_args]

    if transform_args and transform_args[0] in SUBCOMMANDS:
        return dispatch_subcommand(transform_args[0], transform_args[1:], env)
    transform_args = ["--project-root", str(project_root), *transform_args]
    code = run_transform_all(transform_args, env)
    if code != 0:
        return code
    if args.skip_format:
        return 0
    print()
    print("=" * 60)
    print("▶ format (xcrun swift-format)")
    print("=" * 60)
    return run_bash("format-runner.sh", [str(project_root)], env)


if __name__ == "__main__":
    sys.exit(main())
