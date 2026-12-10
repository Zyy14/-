#!/usr/bin/env python3
"""
KoAst 流水线：split → call-chain → void-merge → return-wrap → params → regroup(restructure) → func-wrapper → control-flow

params 分四步：wrap → rename → augment → shuffle（与 ko-ast-full-validate.sh 一致）。
regroup 使用 --phase restructure（L1+L2 搬方法）；func-wrapper 独立跑 ko_xNew 包装。
在 packages/KoAst 下执行 release 版 `ko-ast transform <step>`（见 `ko-ast-lib.sh`）。
build 成功后会写入 `.build/release/ko-ast.build-id`（KoAst 的 git HEAD + diff/未跟踪文件摘要）；
run 时 fingerprint 与 stamp 不一致、二进制缺失或 `KO_AST_FORCE_BUILD=1` 时才会 rebuild。
batch validate 在批首 build 一次后会对 worker 设 `KO_AST_SKIP_RELEASE_BUILD=1`，禁止并发 rebuild。
非 git 仓库时回退为 Sources/Package.swift mtime 对比。

示例:
  python3 run.py -p /path/to/ios/
  python3 run.py -p /path/to/ios/ --seed 42
  python3 run.py -p /path/to/ios/ --only func-wrapper --seed 7
  python3 run.py -p /path/to/ios/ --skip-ko-ast-rebuild
  python3 run.py -p /path/to/ios/ --layers 2 --classes-min 8 --classes-max 20
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

PARAM_PHASES = ("wrap", "rename", "augment", "shuffle")


@dataclass(frozen=True)
class StepSpec:
    name: str
    label: str
    extra: tuple[str, ...] = ()
    param_phases: tuple[str, ...] = ()


STEPS: list[StepSpec] = [
    StepSpec("split", "方法内部块拆分"),
    StepSpec("call-chain", "连续无参 ko_* 调用封装"),
    StepSpec("void-merge", "无参 void 方法条件合并"),
    StepSpec("return-wrap", "方法返回值包装/空返回填充"),
    StepSpec(
        "params",
        "方法参数调整（wrap → rename → augment → shuffle）",
        param_phases=PARAM_PHASES,
    ),
    StepSpec("regroup", "方法重组 restructure", extra=("--phase", "restructure")),
    StepSpec("func-wrapper", "ko_xNew 增参包装"),
    StepSpec("instance-static", "KoR 无状态方法改 static"),
    StepSpec("control-flow", "if 间接 dispatch（Flag+Switch）"),
]

ALL_STEP_NAMES = [step.name for step in STEPS]

META_PREFIX = "// ko-ast:meta "
TYPE_DECL_MODIFIERS = (
    r"(?:@\w+\s+)*(?:public\s+|private\s+|internal\s+|fileprivate\s+|open\s+|final\s+)*"
)
CLASS_DECL_RE = re.compile(
    rf"^\s*{TYPE_DECL_MODIFIERS}class\s+(?!func\b)[A-Za-z_]\w*",
    re.MULTILINE,
)
STRUCT_DECL_RE = re.compile(
    rf"^\s*{TYPE_DECL_MODIFIERS}struct\s+[A-Za-z_]\w*",
    re.MULTILINE,
)
ENUM_DECL_RE = re.compile(
    rf"^\s*{TYPE_DECL_MODIFIERS}enum\s+[A-Za-z_]\w*",
    re.MULTILINE,
)
METHOD_DECL_RE = re.compile(
    r"^\s*(?:@\w+\s+)*(?:public\s+|private\s+|internal\s+|fileprivate\s+|open\s+|"
    r"static\s+|class\s+|mutating\s+|nonmutating\s+|override\s+|final\s+)*"
    r"func\s+[A-Za-z_]\w*",
    re.MULTILINE,
)


def minute_seed_text(when: datetime | None = None) -> str:
    """与 KoAst `KoSeedParser.currentDateTimeSeedText` 一致，如 2026-06-03-14-53。"""
    t = when or datetime.now()
    return t.strftime("%Y-%m-%d-%H-%M")


def resolve_seed(cli_seed: str | None, env: dict[str, str]) -> str:
    """默认当前本地时间（到分钟）；各步在脚本启动时解析一次，避免跨分钟不一致。"""
    raw = (cli_seed or env.get("KO_AST_SEED") or "").strip()
    if not raw:
        return minute_seed_text()
    if raw.lower() in ("time", "now"):
        return minute_seed_text()
    return raw


def micro_refactor_root() -> Path:
    return Path(__file__).resolve().parent.parent


def resolve_project_root(cli_value: str | None, env: dict[str, str]) -> Path:
    if cli_value:
        return Path(cli_value).expanduser().resolve()
    raw = (env.get("KO_AST_PROJECT_ROOT") or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return micro_refactor_root().parent.resolve()


def repo_paths(project_root: Path) -> tuple[Path, Path]:
    ko_ast_dir = micro_refactor_root() / "packages" / "KoAst"
    if not ko_ast_dir.is_dir():
        raise SystemExit(f"KoAst 目录不存在: {ko_ast_dir}")
    return project_root, ko_ast_dir



def build_common_args(args: argparse.Namespace) -> list[str]:
    out: list[str] = ["--seed", args.seed]
    if args.dry_run:
        out.append("--dry-run")
    out.extend(args.paths)
    return out


def build_regroup_extra(args: argparse.Namespace) -> list[str]:
    out: list[str] = []
    if args.layers is not None:
        out.extend(["--layers", str(args.layers)])
    if args.classes_min is not None:
        out.extend(["--classes-min", str(args.classes_min)])
    if args.classes_max is not None:
        out.extend(["--classes-max", str(args.classes_max)])
    if args.layer2_min is not None:
        out.extend(["--layer2-min", str(args.layer2_min)])
    if args.layer2_max is not None:
        out.extend(["--layer2-max", str(args.layer2_max)])
    return out


def ko_ast_release_binary_path(ko_ast_dir: Path) -> Path:
    return ko_ast_dir / ".build" / "release" / "ko-ast"


def ko_ast_build_stamp_path(ko_ast_dir: Path) -> Path:
    return ko_ast_dir / ".build" / "release" / "ko-ast.build-id"


def _ko_ast_lib_bash(ko_ast_dir: Path, function: str) -> str | None:
    lib = micro_refactor_root() / "lib" / "ko-ast-lib.sh"
    proc = subprocess.run(
        ["bash", "-c", f'source "{lib}"; {function} "{ko_ast_dir}"'],
        capture_output=True,
        text=True,
    )
    out = proc.stdout.strip()
    return out if proc.returncode == 0 and out else None


def ko_ast_build_fingerprint(ko_ast_dir: Path) -> str | None:
    return _ko_ast_lib_bash(ko_ast_dir, "ko_ast_build_fingerprint")


def ko_ast_write_build_stamp(ko_ast_dir: Path) -> None:
    subprocess.run(
        [
            "bash",
            "-c",
            f'source "{micro_refactor_root() / "lib" / "ko-ast-lib.sh"}"; '
            f'ko_ast_write_build_stamp "{ko_ast_dir}"',
        ],
        check=False,
    )


def ko_ast_sources_newer_than_binary(ko_ast_dir: Path, bin_path: Path) -> bool:
    """非 git 仓库时的回退：KoAst 输入比 release 二进制新时需要 rebuild。"""
    try:
        bin_mtime = bin_path.stat().st_mtime
    except OSError:
        return True

    watch_files = [ko_ast_dir / "Package.swift"]
    resolved = ko_ast_dir / "Package.resolved"
    if resolved.is_file():
        watch_files.append(resolved)

    for path in watch_files:
        try:
            if path.stat().st_mtime > bin_mtime:
                return True
        except OSError:
            continue

    sources = ko_ast_dir / "Sources"
    if not sources.is_dir():
        return False

    for path in sources.rglob("*"):
        if not path.is_file():
            continue
        try:
            if path.stat().st_mtime > bin_mtime:
                return True
        except OSError:
            continue
    return False


def ko_ast_release_build_reason(ko_ast_dir: Path, bin_path: Path) -> str | None:
    """若需 rebuild 返回原因（可多行）；否则返回 None。"""
    force = os.environ.get("KO_AST_FORCE_BUILD", "") == "1"
    if force:
        return "KO_AST_FORCE_BUILD=1"
    if not bin_path.is_file():
        return "binary missing"

    current = ko_ast_build_fingerprint(ko_ast_dir)
    if current is not None:
        stamp_path = ko_ast_build_stamp_path(ko_ast_dir)
        try:
            recorded = stamp_path.read_text(encoding="utf-8").strip()
        except OSError:
            return f"build stamp missing (current fingerprint {current})"
        if current != recorded:
            return f"git fingerprint changed\nwas: {recorded}\nnow: {current}"
        return None

    if ko_ast_sources_newer_than_binary(ko_ast_dir, bin_path):
        return "sources changed (non-git fallback)"
    return None


def ko_ast_needs_rebuild(ko_ast_dir: Path, bin_path: Path) -> bool:
    return ko_ast_release_build_reason(ko_ast_dir, bin_path) is not None


def ko_ast_binary(ko_ast_dir: Path) -> Path:
    bin_path = ko_ast_release_binary_path(ko_ast_dir)
    if (
        os.environ.get("KO_AST_FORCE_BUILD", "") != "1"
        and os.environ.get("KO_AST_SKIP_RELEASE_BUILD", "") == "1"
    ):
        if not bin_path.is_file():
            raise SystemExit(
                f"ko-ast release binary missing: {bin_path}\n"
                "batch 应在 worker 启动前统一 build 一次"
            )
        print("▶ ko-ast release: skip rebuild (batch worker mode)")
        print(f"  binary: {bin_path}")
        return bin_path

    reason = ko_ast_release_build_reason(ko_ast_dir, bin_path)
    if reason is None:
        fp = ko_ast_build_fingerprint(ko_ast_dir) or "mtime-stable"
        print("▶ ko-ast release: up to date, skip rebuild")
        print(f"  binary: {bin_path}")
        print(f"  fingerprint: {fp}")
        return bin_path

    print("▶ ko-ast release: rebuild required")
    for line in reason.splitlines():
        print(f"  {line}")
    print(f"  binary: {bin_path}")
    subprocess.run(
        ["swift", "build", "-c", "release", "-q"],
        cwd=ko_ast_dir,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    ko_ast_write_build_stamp(ko_ast_dir)
    fp = ko_ast_build_fingerprint(ko_ast_dir)
    print("▶ ko-ast release: build ok")
    if fp:
        print(f"  fingerprint: {fp}")
    return bin_path


def run_step(ko_ast: Path, ko_ast_dir: Path, step: str, extra: list[str], env: dict[str, str]) -> int:
    cmd = [str(ko_ast), "transform", step, *extra]
    print()
    print("=" * 60)
    print(f"▶ transform {step}")
    print("=" * 60)
    print(" ", " ".join(cmd))
    print()
    proc = subprocess.run(cmd, cwd=ko_ast_dir, env=env)
    return proc.returncode


def run_params_phases(
    ko_ast: Path,
    ko_ast_dir: Path,
    common: list[str],
    phases: tuple[str, ...],
    env: dict[str, str],
) -> int:
    print()
    print("=" * 60)
    print("▶ transform params (wrap → rename → augment → shuffle)")
    print("=" * 60)
    for phase in phases:
        cmd = [str(ko_ast), "transform", "params", *common, "--phase", phase]
        print()
        print(f"  params --phase {phase}")
        print(" ", " ".join(cmd))
        proc = subprocess.run(cmd, cwd=ko_ast_dir, env=env)
        if proc.returncode != 0:
            return proc.returncode
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="KoAst 流水线: split → params → regroup(restructure) → func-wrapper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--project-root",
        metavar="DIR",
        help="iOS 工程根目录（含 Runner/），默认 KO_AST_PROJECT_ROOT 或 run 上级目录",
    )
    parser.add_argument(
        "--seed",
        metavar="VALUE",
        help="覆盖默认 seed（默认当前本地时间到分钟，如 2026-06-03-14-53）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅报告，不写回源码（split/regroup 为 dry-run；validate 始终只读）",
    )
    parser.add_argument(
        "--skip-ko-ast-rebuild",
        action="store_true",
        help="跳过 KoAst release rebuild（batch worker 用；默认按 fingerprint 自动 rebuild）",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="流水线结束后运行 ko-ast transform validate（非零退出表示存在违规）",
    )
    parser.add_argument(
        "--only",
        metavar="STEP",
        choices=ALL_STEP_NAMES,
        help="只运行指定步骤（split / params / regroup / func-wrapper），不跑其余步骤与 validate",
    )
    parser.add_argument(
        "--output-dir",
        metavar="DIR",
        help="regroup/func-wrapper 最终输出目录（默认 Runner/src/Core）",
    )
    parser.add_argument(
        "--project-path",
        metavar="FILE",
        help="regroup 更新的 project.pbxproj 路径（默认同级 Runner.xcodeproj/project.pbxproj）",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="源码路径，默认 KoAst default_paths（Runner/src + AppDelegate）",
    )
    regroup = parser.add_argument_group("regroup 专用（restructure 步生效）")
    regroup.add_argument("--layers", type=int, help="regroup 层数")
    regroup.add_argument("--classes-min", type=int, help="regroup 类数量下限")
    regroup.add_argument("--classes-max", type=int, help="regroup 类数量上限")
    regroup.add_argument("--layer2-min", type=int, help="regroup 第二层类数量下限")
    regroup.add_argument("--layer2-max", type=int, help="regroup 第二层类数量上限")
    return parser.parse_args(argv)


def format_elapsed(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    remainder = seconds - minutes * 60
    return f"{minutes}m {remainder:.1f}s"


def discover_runner_core(ios_dir: Path) -> Path:
    """在 -p 根下找含 Ko*.swift 最多的 **/Core；不限 Runner/。"""
    ios_dir = ios_dir.resolve()
    best: Path | None = None
    best_count = 0
    skip_parts = {"Pods", "DerivedData", ".build", "Flutter", "build", "Carthage"}
    for core in ios_dir.rglob("Core"):
        if not core.is_dir():
            continue
        if any(part in skip_parts for part in core.parts):
            continue
        if any(part.startswith("ref_") for part in core.parts):
            continue
        try:
            ko_count = sum(
                1
                for p in core.iterdir()
                if p.is_file() and p.suffix == ".swift" and p.name.startswith("Ko")
            )
        except OSError:
            continue
        if ko_count > best_count:
            best = core
            best_count = ko_count
    if best is not None:
        return best.resolve()
    for fallback in (ios_dir / "Runner" / "src" / "Core", ios_dir / "src" / "Core"):
        if fallback.is_dir():
            return fallback.resolve()
    return ios_dir.resolve()


def discover_login_root_caller_files(ios_dir: Path) -> list[Path]:
    """Core 外含 ko_loginRootViewController( 的壳文件（不依赖 AppDelegate 路径）。"""
    ios_dir = ios_dir.resolve()
    core = discover_runner_core(ios_dir).resolve()
    skip_parts = {"Pods", "DerivedData", ".build", "Flutter", "build", "Carthage"}
    found: list[Path] = []
    for path in ios_dir.rglob("*.swift"):
        if not path.is_file():
            continue
        resolved = path.resolve()
        try:
            resolved.relative_to(core)
            continue  # inside Core
        except ValueError:
            pass
        if any(part in skip_parts for part in resolved.parts):
            continue
        if any(part.startswith("ref_") for part in resolved.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if "ko_loginRootViewController(" not in text:
            continue
        if "func ko_loginRootViewController" in text:
            continue
        found.append(resolved)
    # stable unique
    seen: set[Path] = set()
    out: list[Path] = []
    for path in found:
        if path in seen:
            continue
        seen.add(path)
        out.append(path)
    return out


def resolve_source_roots(ios_dir: Path, paths: list[str]) -> list[Path]:
    if paths:
        return sorted(Path(p).expanduser().resolve() for p in paths)
    roots = [discover_runner_core(ios_dir).parent.resolve()]
    roots.extend(discover_login_root_caller_files(ios_dir))
    return sorted({p.resolve() for p in roots if p.exists()})


def collect_swift_files(roots: list[Path]) -> list[Path]:
    files: list[Path] = []
    for root in roots:
        if root.is_file() and root.suffix == ".swift":
            files.append(root)
            continue
        if not root.is_dir():
            continue
        for path in root.rglob("*.swift"):
            if path.is_file():
                files.append(path.resolve())
    return sorted(set(files))


def resolve_meta_target(ios_dir: Path, output_dir: str | None = None) -> Path | None:
    """meta 写入 Core 目录下按路径排序的第一个 Swift 文件。"""
    if output_dir:
        core_dir = Path(output_dir).resolve()
    else:
        core_dir = discover_runner_core(ios_dir)
    if not core_dir.is_dir():
        return None
    files = collect_swift_files([core_dir])
    return files[0] if files else None


def compute_swift_stats(files: list[Path]) -> tuple[int, int, int, int, int]:
    line_count = 0
    class_count = 0
    struct_count = 0
    enum_count = 0
    method_count = 0
    for path in files:
        text = path.read_text(encoding="utf-8")
        line_count += text.count("\n")
        if text and not text.endswith("\n"):
            line_count += 1
        class_count += len(CLASS_DECL_RE.findall(text))
        struct_count += len(STRUCT_DECL_RE.findall(text))
        enum_count += len(ENUM_DECL_RE.findall(text))
        method_count += len(METHOD_DECL_RE.findall(text))
    return line_count, class_count, struct_count, enum_count, method_count


def strip_existing_meta(text: str) -> str:
    kept: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith(META_PREFIX):
            continue
        kept.append(line)
    return "".join(kept).lstrip("\n")


def resolve_micro_refactor_git_hash() -> str:
    """script-micro-refactor 所在 git 仓库当前 HEAD（短 hash）。"""
    root = micro_refactor_root()
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        value = proc.stdout.strip()
        return value or "unknown"
    except (subprocess.CalledProcessError, OSError):
        return "unknown"


def resolve_tool_version() -> str:
    """读取 run.py 同级 version.txt 中的工具版本号。"""
    path = micro_refactor_root() / "version.txt"
    if not path.is_file():
        return "unknown"
    text = path.read_text(encoding="utf-8").strip()
    return text or "unknown"


@dataclass(frozen=True)
class MetaInfo:
    seed: str
    lines: int
    classes: int
    structs: int
    enums: int
    methods: int
    micro_hash: str
    version: str
    target: Path | None
    rel: Path | None


def gather_meta_info(ios_dir: Path, paths: list[str], seed: str,
                     output_dir: str | None = None) -> MetaInfo | None:
    roots = resolve_source_roots(ios_dir, paths)
    swift_files = collect_swift_files(roots)
    if not swift_files:
        print("  meta: 未找到 Swift 文件，跳过", file=sys.stderr)
        return None

    lines, classes, structs, enums, methods = compute_swift_stats(swift_files)
    target = resolve_meta_target(ios_dir, output_dir)
    rel = None
    if target is not None:
        rel = target.relative_to(ios_dir.parent) if target.is_relative_to(ios_dir.parent) else target
    else:
        print("  meta: 未找到 Runner/src/Core 下 Swift 文件，跳过写入", file=sys.stderr)
    return MetaInfo(
        seed=seed,
        lines=lines,
        classes=classes,
        structs=structs,
        enums=enums,
        methods=methods,
        micro_hash=resolve_micro_refactor_git_hash(),
        version=resolve_tool_version(),
        target=target,
        rel=rel,
    )


def meta_comment_line(info: MetaInfo) -> str:
    return (
        f"{META_PREFIX}version={info.version} seed={info.seed} lines={info.lines} "
        f"classes={info.classes} structs={info.structs} enums={info.enums} "
        f"methods={info.methods} micro={info.micro_hash}"
    )


def print_meta_summary(info: MetaInfo, dry_run: bool) -> None:
    print(f"  seed: {info.seed}")
    print(f"  lines: {info.lines}")
    print(f"  classes: {info.classes}")
    print(f"  structs: {info.structs}")
    print(f"  enums: {info.enums}")
    print(f"  methods: {info.methods}")
    print(f"  micro: {info.micro_hash}")
    print(f"  version: {info.version}")
    if info.target is None:
        return
    tag = "meta (dry-run)" if dry_run else "meta"
    print(f"  {tag} → {info.rel}")
    print(f"    {meta_comment_line(info)}")


def write_meta_to_first_swift(info: MetaInfo, dry_run: bool) -> None:
    if dry_run or info.target is None:
        return

    meta_line = meta_comment_line(info) + "\n"
    original = info.target.read_text(encoding="utf-8")
    updated = meta_line + strip_existing_meta(original)
    if updated != original:
        info.target.write_text(updated, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    started = time.monotonic()
    args = parse_args(argv)
    project_root = resolve_project_root(getattr(args, "project_root", None), os.environ)
    ios_dir, ko_ast_dir = repo_paths(project_root)

    env = os.environ.copy()
    args.seed = resolve_seed(args.seed, env)
    env["KO_AST_SEED"] = args.seed
    env["KO_AST_PROJECT_ROOT"] = str(ios_dir)
    if args.skip_ko_ast_rebuild:
        env["KO_AST_SKIP_RELEASE_BUILD"] = "1"

    common = build_common_args(args)
    regroup_extra = build_regroup_extra(args)

    output_dir_args: list[str] = []
    if args.output_dir:
        output_dir_args = ["--output-dir", args.output_dir]
    project_path_args: list[str] = []
    if args.project_path:
        project_path_args = ["--project-path", args.project_path]

    print("KoAst transform-all")
    print(f"  project: {ios_dir}")
    print(f"  ko-ast: {ko_ast_dir}")
    if args.output_dir:
        print(f"  输出目录: {args.output_dir}")
    if args.project_path:
        print(f"  pbxproj: {args.project_path}")
    steps_to_run = STEPS
    if args.only:
        steps_to_run = [step for step in STEPS if step.name == args.only]

    order_text = " → ".join(step.name for step in steps_to_run)
    if args.validate and not args.only:
        order_text += " → validate"
    print(f"  顺序: {order_text}")
    if args.dry_run:
        print("  模式: dry-run")
    print(f"  seed: {args.seed}")

    ko_ast = ko_ast_binary(ko_ast_dir)
    print(f"  ko-ast: {ko_ast}")

    for step in steps_to_run:
        if step.param_phases:
            code = run_params_phases(ko_ast, ko_ast_dir, common, step.param_phases, env)
            if code != 0:
                print(f"\n✗ 失败: transform params ({step.label}), exit={code}", file=sys.stderr)
                return code
            print(f"\n✓ 完成: transform params ({step.label})")
            continue

        extra = list(common)
        extra.extend(step.extra)
        if step.name == "regroup":
            extra.extend(regroup_extra)
            extra.extend(output_dir_args)
            extra.extend(project_path_args)
        elif step.name == "func-wrapper":
            extra.extend(output_dir_args)
        elif step.name == "instance-static":
            extra.extend(output_dir_args)
        code = run_step(ko_ast, ko_ast_dir, step.name, extra, env)
        if code != 0:
            print(f"\n✗ 失败: transform {step.name} ({step.label}), exit={code}", file=sys.stderr)
            return code
        print(f"\n✓ 完成: transform {step.name} ({step.label})")

    if args.validate and not args.only:
        validate_paths = list(args.paths) if args.paths else []
        code = run_step(ko_ast, ko_ast_dir, "validate", validate_paths, env)
        if code != 0:
            print("\n✗ 失败: transform validate", file=sys.stderr)
            return code
        print("\n✓ 完成: transform validate")

    elapsed = time.monotonic() - started
    print()
    print("=" * 60)
    if args.only:
        done = args.only
    else:
        done = " → ".join(ALL_STEP_NAMES)
        if args.validate:
            done += " → validate"
    print(f"全部完成: {done}")
    print(f"总耗时: {format_elapsed(elapsed)}")
    meta = gather_meta_info(ios_dir, args.paths, args.seed, args.output_dir)
    if meta:
        print_meta_summary(meta, args.dry_run)
        write_meta_to_first_swift(meta, args.dry_run)
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
