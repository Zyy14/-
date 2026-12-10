#!/usr/bin/env python3
"""重构后行为回归测试 — 独立步骤（不接入 run.py 默认流水线）。

在 AI 重构 + xcodebuild 通过后执行。
- **RunnerTests 编译失败** → 按当前 Core 最新 `ko_*` 修 RunnerTests，直到能编过
- **RunnerTests 跑完有用例未 pass** → 参考 Core_test_temp（base 分支）修 Core

用法:
  python3 post_refactor_tests.py -p /path/to/ios

  python3 post_refactor_tests.py -p /path/to/ios --phase plan
  python3 post_refactor_tests.py -p /path/to/ios --phase scaffold --only-file KoData.swift
  python3 post_refactor_tests.py -p /path/to/ios --base-branch A_Stage/1.0
  python3 post_refactor_tests.py -p /path/to/ios --phase run
  python3 post_refactor_tests.py -p /path/to/ios --phase fix    # 仅根据上次失败日志 AI 修复
  python3 post_refactor_tests.py -p /path/to/ios --skip-agent --skip-fix  # 只跑测试

环境变量（与 batch / run.py 一致，均可选）:
  CURSOR_API_KEY    单把 API key（与 --api-key 等价）
  API_KEYS          多把 key，逗号/空格分隔（鉴权失败时自动切下一把）
  API_KEYS_FILE     每行一把（# 起为注释）
  AGENT_MODEL       默认 auto
  均未设置时沿用 agent login 登录态（agent models 实测）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

AGENT_BIN = "agent"
AGENT_STATUS_TIMEOUT_SECS = 30
_AGENT_AUTH_MARKERS = (
    "Authentication required",
    "Please run 'agent login' first",
    "Run 'agent login'",
    "invalid api key",
    "CURSOR_API_KEY",
)
KO_FUNC = re.compile(r"\bfunc\s+(ko_\w+)\s*\(")
KO_CALL_IN_TESTS = re.compile(r"\.(ko_\w+)\s*\(")
TEST_CASE_RE_LEGACY = re.compile(
    r"Test Case '-\[RunnerTests\.(\w+) (\w+)]' (passed|failed)(?: \(([^)]+)\))?"
)
TEST_CASE_RE = re.compile(
    r"Test case '(\w+)\.(\w+)\(\)' (passed|failed)"
    r"(?: on '[^']+')?(?: \(([^)]+)\))?",
    re.IGNORECASE,
)
TEST_SUITE_RE = re.compile(
    r"Test suite '(\w+)' (?:started|passed|failed)",
    re.IGNORECASE,
)
TEST_OUTCOME_RE = re.compile(r"\*\* TEST (SUCCEEDED|FAILED) \*\*")
CONCLUSION_BLOCK_RE = re.compile(
    r"\[Ko\w+Tests\] ===== 结论 =====\n(.*?)\n\[Ko\w+Tests\] =+",
    re.DOTALL,
)
APP_BUNDLE_ID = "test.duckegg.ios"
DEFAULT_SIMULATOR_NAME = "iPhone 15 Pro"

TOOL_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = TOOL_DIR / "templates"
SKILL_PATH = TOOL_DIR / "skill" / "post-refactor-tests.md"
DEFAULT_LOG_DIR = TOOL_DIR / "logs" / "post-refactor-tests"
FIX_LOOP_TIMEOUT_SECS = 30 * 60
FIX_AGENT_ROUND_TIMEOUT_SECS = 25 * 60
NOTES_FILE = "PostRefactorTestNotes.swift"
UNIT_TEST_MARKER = "KoPostTests.swift"
CORE_TEST_TEMP_DIR_NAME = "Core_test_temp"

# Core 文件 → 测试套件映射
SUITE_CATALOG: list[dict[str, object]] = [
    {
        "id": "crypto",
        "priority": "P0",
        "template": "KoCryptoTests.swift.tpl",
        "out": "KoCryptoTests.swift",
        "core_files": ["KoData.swift"],
        "method_prefixes": ["ko_crypto"],
        "topics": ["加解密 round-trip", "golden 向量"],
    },
    {
        "id": "post",
        "priority": "P0",
        "template": "KoPostTests.swift.tpl",
        "out": "KoPostTests.swift",
        "core_files": ["KoBusiness.swift"],
        "method_prefixes": ["ko_post", "ko_baseHeaders"],
        "topics": ["真实 config + 登录", "code == 0"],
    },
    {
        "id": "request_params",
        "priority": "P0",
        "template": "KoRequestParamsTests.swift.tpl",
        "out": "KoRequestParamsTests.swift",
        "core_files": ["KoBusiness.swift", "KoData.swift"],
        "method_prefixes": [
            "ko_baseHeaders",
            "ko_modelIdentifier",
            "ko_buildRiskParameters",
            "ko_manualLoginParameters",
            "ko_postPrepareParams",
        ],
        "topics": ["请求头/参数字段格式", "无尾部脏字符", "不含 Authorization/user_id 校验"],
    },
    {
        "id": "login",
        "priority": "P1",
        "template": "KoLoginFlowTests.swift.tpl",
        "out": "KoLoginFlowTests.swift",
        "core_files": ["KoLoginSetup.swift"],
        "method_prefixes": ["ko_login"],
        "topics": ["Start → 登录 → 进度条 → Web", "末行打印结论"],
    },
]

SUPPORT_TEMPLATES: list[tuple[str, str]] = []

# 编译修 RunnerTests 时：只动 ko_* 调用，不动测试辅助校验规则
RUNNERTESTS_COMPILE_FIX_NOTE = """
**不要改** `RunnerTests/Support/KoRequestParamChecks.swift` 里的 `FieldSpec`（如 `loginSpecs.oauthType`）：
这类字段格式规则与编译无关；`oauthType` 等只校验长度/通用格式，**不绑定**具体业务枚举值（0、4 等）。
"""

# 失败用例 → 症状提示
FAILURE_ANALYSIS_HINTS: dict[tuple[str, str], str] = {
    (
        "KoLoginFlowTests",
        "testLaunchStartLoginProgressThenWeb",
    ): "点击 Start 后长时间未进 Web 页 — 到 Core_test_temp 查登录→进 Web 的基线逻辑，修当前 Core 中对应实现。",
    (
        "KoPostTests",
        "testConfigThenLoginSuccess",
    ): "config 或 login 失败 — 到 Core_test_temp 查请求/解析/登录链路基线，修当前 Core。",
    (
        "KoRequestParamsTests",
        "testManualLoginParametersFieldFormats",
    ): (
        "登录参数字段校验失败：先确认 Core 的 `ko_manualLoginParameters()` 产出是否与 Core_test_temp 一致；"
        "若 Core 已对、仅 `KoRequestParamChecks` 的 FieldSpec 写错（如 oauthType 被绑成 ^0$），"
        "只修 RunnerTests/Support/KoRequestParamChecks.swift（oauthType 只校验长度 1，不校验具体值）。"
    ),
}


@dataclass
class MethodInfo:
    name: str
    file: str
    line: int


@dataclass
class TestCaseResult:
    suite: str
    method: str
    status: str
    duration: str | None = None


@dataclass
class BuildReport:
    timestamp: str
    exit_code: int
    succeeded: bool
    errors: list[str] = field(default_factory=list)
    log_path: str = ""

    def summary_line(self) -> str:
        if self.succeeded:
            return "BUILD: PASS"
        preview = "; ".join(self.errors[:3])
        extra = f" +{len(self.errors) - 3}" if len(self.errors) > 3 else ""
        return f"BUILD: FAIL — {preview}{extra}"


@dataclass
class TestRunReport:
    timestamp: str
    exit_code: int
    succeeded: bool
    cases: list[TestCaseResult] = field(default_factory=list)
    conclusions: list[str] = field(default_factory=list)
    failure_excerpt: str = ""
    log_path: str = ""

    @property
    def failed_cases(self) -> list[TestCaseResult]:
        return [c for c in self.cases if c.status == "failed"]

    def summary_line(self) -> str:
        passed = sum(1 for c in self.cases if c.status == "passed")
        total = len(self.cases)
        if self.succeeded:
            if total > 0:
                return f"TESTS: PASS（全部成功 {passed}/{total}）"
            return "TESTS: PASS"
        failed = len(self.failed_cases)
        names = ", ".join(f"{c.suite}.{c.method}" for c in self.failed_cases[:5])
        extra = f" +{failed - 5}" if failed > 5 else ""
        if total > 0:
            return f"TESTS: FAIL（{failed}/{total} 未通过）— {names}{extra}"
        return f"TESTS: FAIL — {names}{extra}"


@dataclass
class TestPlan:
    generated_at: str
    project_root: str
    baseline_branch: str | None
    only_files: list[str]
    changed_methods: list[MethodInfo] = field(default_factory=list)
    suites: list[dict[str, object]] = field(default_factory=list)
    runner_tests_target_exists: bool = False
    unit_tests_supported: bool = False


def _git_root(ios_dir: Path) -> Path:
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=ios_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        return Path(proc.stdout.strip())
    return ios_dir.parent


def core_dir(ios_dir: Path) -> Path:
    return ios_dir / "Runner" / "src" / "Core"


def core_temp_dir(ios_dir: Path) -> Path:
    return core_dir(ios_dir).parent / CORE_TEST_TEMP_DIR_NAME


def effective_base_branch(args: argparse.Namespace) -> str | None:
    """--base-branch 优先；未指定时回退 --baseline-branch。"""
    for raw in (getattr(args, "base_branch", None), getattr(args, "baseline_branch", None)):
        if raw and str(raw).strip():
            return str(raw).strip()
    return None


def _verify_git_ref(git_root: Path, ref: str) -> None:
    proc = subprocess.run(
        ["git", "rev-parse", "--verify", ref],
        cwd=git_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise SystemExit(f"base 分支无效: {ref}" + (f" ({err})" if err else ""))


def snapshot_core_temp_from_branch(
    git_root: Path,
    ios_dir: Path,
    base_branch: str,
    *,
    dry_run: bool = False,
) -> int:
    """从 base 分支检出 Core → Runner/src/Core_test_temp（只读对照，不编译进 target）。"""
    core = core_dir(ios_dir)
    dest = core_temp_dir(ios_dir)
    _verify_git_ref(git_root, base_branch)
    print(f"\n==> 快照 base 分支 Core → {dest.relative_to(ios_dir)}")
    print(f"    ref: {base_branch}")
    if dry_run:
        print("    [dry-run] 跳过 Core_test_temp")
        return 0
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    count = 0
    for swift in sorted(core.glob("Ko*.swift")):
        rel = swift.relative_to(git_root).as_posix()
        proc = subprocess.run(
            ["git", "show", f"{base_branch}:{rel}"],
            cwd=git_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            continue
        (dest / swift.name).write_text(proc.stdout, encoding="utf-8")
        count += 1
    if count == 0:
        shutil.rmtree(dest, ignore_errors=True)
        raise SystemExit(f"base 分支 {base_branch} 未找到 Core Ko*.swift（路径 {core.relative_to(git_root)}）")
    print(f"    ✓ 已写入 {count} 个 Ko*.swift")
    return count


def remove_core_temp(ios_dir: Path, *, dry_run: bool = False) -> None:
    dest = core_temp_dir(ios_dir)
    if not dest.exists():
        return
    print(f"\n==> 删除 {dest.relative_to(ios_dir)}")
    if dry_run:
        print("    [dry-run] 跳过删除")
        return
    shutil.rmtree(dest, ignore_errors=True)


def core_temp_prompt_block(ios_dir: Path, *, base_branch: str | None = None) -> str:
    dest = core_temp_dir(ios_dir)
    if not dest.is_dir():
        return ""
    branch_note = f"（来自 `--base-branch {base_branch}`）" if base_branch else ""
    return f"""
## base 分支参考代码（Core_test_temp{branch_note}）
- 路径: `{dest}`（重构前的 Core 快照，只读）
- 当前被测 Core: `{core_dir(ios_dir)}`

测试失败时：RunnerTests 是回归探针，**不要为通过测试而改弱断言**。
根据失败现象，**自行到 Core_test_temp 找 base 分支的相应逻辑**，参考该逻辑**修复当前 Core**。
写法可以不同，行为须与基线一致。禁止修改 Core_test_temp。
"""


def _extract_testing_log_section(text: str, *, max_chars: int = 12000) -> str:
    """从 xcodebuild 日志截取 Testing started 之后的测试段。"""
    marker = "Testing started"
    idx = text.rfind(marker)
    section = text[idx:] if idx >= 0 else text
    # 优先保留测试用例行与 RunnerTests 打印
    picked: list[str] = []
    for line in section.splitlines():
        s = line.strip()
        if not s:
            continue
        if (
            "Test case '" in s
            or "Test suite '" in s
            or "TEST SUCCEEDED" in s
            or "TEST FAILED" in s
            or s.startswith("[Ko")
            or "XCTAssert" in s
            or "XCTFail" in s
            or "failed (" in s
            or "error:" in s
            or "验证不通过" in s
            or "结论" in s
        ):
            picked.append(s)
    if picked:
        body = "\n".join(picked)
        if len(body) > max_chars:
            return body[-max_chars:]
        return body
    if len(section) > max_chars:
        return section[-max_chars:]
    return section


def build_failure_analysis_block(
    ios_dir: Path,
    test_report: TestRunReport,
    *,
    base_branch: str | None = None,
) -> str:
    failed = test_report.failed_cases
    if not failed:
        return ""

    has_base = core_temp_dir(ios_dir).is_dir()
    lines = [
        "## 失败用例",
        "",
    ]
    for case in failed:
        key = (case.suite, case.method)
        hint = FAILURE_ANALYSIS_HINTS.get(
            key,
            "根据失败现象，到 Core_test_temp 找 base 分支相应逻辑，修当前 Core。",
        )
        dur = f"（{case.duration}）" if case.duration else ""
        lines.append(f"- **{case.suite}.{case.method}**{dur} — {hint}")
        test_file = ios_dir / "RunnerTests" / f"{case.suite}.swift"
        if test_file.is_file():
            lines.append(f"  - 测试: `{test_file}`")
        lines.append("")

    if has_base:
        lines.extend(
            [
                "## 怎么修",
                "",
                "1. 看失败现象 + 测试代码，判断 Core 哪段逻辑有问题",
                "2. 到 `Core_test_temp` 找 base 分支的**对应业务逻辑**（自行阅读，不要 diff）",
                "3. **只改** `Runner/src/Core/`（或 FieldSpec 写错时只修 `KoRequestParamChecks`）",
                "4. 编译修 RunnerTests 阶段**不要动** `KoRequestParamChecks` 的 FieldSpec",
                "",
            ]
        )
        if base_branch:
            lines.append(f"base 分支: `{base_branch}`")
            lines.append("")

    log_excerpt = test_report.failure_excerpt.strip()
    if log_excerpt:
        lines.extend(["## 日志摘录", "", "```", log_excerpt, "```", ""])

    return "\n".join(lines)


def scan_ko_methods(core_dir_path: Path) -> list[MethodInfo]:
    out: list[MethodInfo] = []
    for path in sorted(core_dir_path.glob("*.swift")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in KO_FUNC.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            out.append(MethodInfo(name=m.group(1), file=path.name, line=line))
    return out


def scan_test_ko_calls(tests_dir: Path) -> dict[str, list[str]]:
    """RunnerTests 里出现的 kernel.ko_* 调用 → 出现位置。"""
    refs: dict[str, list[str]] = {}
    if not tests_dir.is_dir():
        return refs
    for path in sorted(tests_dir.rglob("*.swift")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in KO_CALL_IN_TESTS.finditer(text):
            name = m.group(1)
            loc = f"{path.name}:{text.count(chr(10), 0, m.start()) + 1}"
            refs.setdefault(name, []).append(loc)
    return refs


def verify_test_api_refs(ios_dir: Path) -> list[str]:
    """检查测试里调用的 ko_* 是否在 Core 存在（静态，不调 agent）。"""
    core_dir = ios_dir / "Runner" / "src" / "Core"
    core_methods = {m.name for m in scan_ko_methods(core_dir)}
    test_calls = scan_test_ko_calls(ios_dir / "RunnerTests")
    issues: list[str] = []
    for method in sorted(test_calls):
        if method not in core_methods:
            locs = ", ".join(test_calls[method][:3])
            issues.append(f"RunnerTests 调用 Core 不存在的 `{method}`（{locs}）")
    return issues


def print_api_ref_check(ios_dir: Path) -> list[str]:
    issues = verify_test_api_refs(ios_dir)
    print("\n==> 校验测试 API 引用（RunnerTests → Core ko_*）")
    if not issues:
        print("    OK: 测试中的 ko_* 调用均在 Core 存在")
    else:
        for item in issues:
            print(f"    ⚠ {item}")
    return issues


def git_changed_core_files(git_root: Path, baseline: str | None, core_rel: str) -> set[str]:
    if not baseline:
        return set()
    proc = subprocess.run(
        ["git", "diff", "--name-only", baseline, "HEAD", "--", core_rel],
        cwd=git_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return set()
    names: set[str] = set()
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.endswith(".swift"):
            names.add(Path(line).name)
    return names


def methods_in_files(methods: list[MethodInfo], files: set[str]) -> list[MethodInfo]:
    if not files:
        return methods
    return [m for m in methods if m.file in files]


def suites_for_scope(scope_files: set[str]) -> list[dict[str, object]]:
    if not scope_files:
        return list(SUITE_CATALOG)
    selected: list[dict[str, object]] = []
    for suite in SUITE_CATALOG:
        core_files = set(suite["core_files"])  # type: ignore[arg-type]
        if core_files & scope_files:
            selected.append(suite)
    if not selected:
        selected = [s for s in SUITE_CATALOG if s["priority"] == "P0"]
    return selected


def runner_tests_target_exists(ios_dir: Path) -> bool:
    pbx = ios_dir / "Runner.xcodeproj" / "project.pbxproj"
    if not pbx.is_file():
        return False
    text = pbx.read_text(encoding="utf-8", errors="replace")
    return "RunnerTests" in text and "PBXNativeTarget" in text


@dataclass
class UnitTestSupport:
    supported: bool
    reason: str
    tests_dir: Path | None = None
    marker_file: Path | None = None


def check_unit_test_support(ios_dir: Path) -> UnitTestSupport:
    """简单判定：RunnerTests/ 存在且含 KoPostTests.swift 即视为支持单元测试。"""
    tests_dir = ios_dir / "RunnerTests"
    marker = tests_dir / UNIT_TEST_MARKER
    if not tests_dir.is_dir():
        return UnitTestSupport(
            supported=False,
            reason="RunnerTests/ 目录不存在",
        )
    if not marker.is_file():
        return UnitTestSupport(
            supported=False,
            reason=f"RunnerTests/{UNIT_TEST_MARKER} 不存在",
            tests_dir=tests_dir,
        )
    return UnitTestSupport(
        supported=True,
        reason="ok",
        tests_dir=tests_dir,
        marker_file=marker,
    )


def ensure_unit_test_support(ios_dir: Path) -> UnitTestSupport | None:
    """不支持时打印 SKIP 并返回 None；支持时返回检查结果。"""
    support = check_unit_test_support(ios_dir)
    if support.supported:
        print(f"==> 单元测试: 已支持（RunnerTests/{UNIT_TEST_MARKER}）")
        return support
    print("SKIP: 工程未配置单元测试，跳过后续步骤")
    print(f"      原因: {support.reason}")
    print(f"      要求: {ios_dir}/RunnerTests/ 且含 {UNIT_TEST_MARKER}")
    return None


def write_plan(plan: TestPlan, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "TEST_PLAN.md"
    json_path = out_dir / "test-plan.json"

    lines = [
        "# Post-Refactor Test Plan",
        "",
        f"- generated: {plan.generated_at}",
        f"- project: `{plan.project_root}`",
        f"- baseline: `{plan.baseline_branch or '(none)'}`",
        f"- RunnerTests target: {'yes' if plan.runner_tests_target_exists else 'no'}",
        f"- unit tests supported: {'yes' if plan.unit_tests_supported else '**no — 跳过 post-refactor-tests**'}",
        "",
        "## Changed ko_ methods",
        "",
    ]
    if plan.changed_methods:
        lines.append("| method | file | line |")
        lines.append("|--------|------|------|")
        for m in plan.changed_methods:
            lines.append(f"| `{m.name}` | {m.file} | {m.line} |")
    else:
        lines.append("_(no git diff or full scan)_")
    lines.extend(["", "## Suites to generate / adjust", ""])
    for s in plan.suites:
        lines.append(f"### {s['id']} ({s['priority']})")
        lines.append(f"- output: `RunnerTests/{s['out']}`")
        lines.append(f"- core: {', '.join(s['core_files'])}")  # type: ignore[arg-type]
        lines.append(f"- topics: {', '.join(s['topics'])}")  # type: ignore[arg-type]
        lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    json_path.write_text(
        json.dumps(
            {
                **asdict(plan),
                "changed_methods": [asdict(m) for m in plan.changed_methods],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return md_path


def scaffold_tests(
    ios_dir: Path,
    suites: list[dict[str, object]],
    *,
    force: bool = False,
) -> list[Path]:
    tests_dir = ios_dir / "RunnerTests"
    support_dir = tests_dir / "Support"
    support_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for suite in suites:
        tpl = TEMPLATES_DIR / str(suite["template"])
        dest = tests_dir / str(suite["out"])
        if dest.exists() and not force:
            print(f"  skip (exists): {dest.relative_to(ios_dir)}")
            continue
        if not tpl.is_file():
            print(f"  warn: missing template {tpl}")
            continue
        dest.write_text(tpl.read_text(encoding="utf-8"), encoding="utf-8")
        written.append(dest)
        print(f"  wrote: {dest.relative_to(ios_dir)}")

    for tpl_name, rel_out in SUPPORT_TEMPLATES:
        tpl = TEMPLATES_DIR / tpl_name
        dest = tests_dir / rel_out
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and not force:
            continue
        if tpl.is_file():
            dest.write_text(tpl.read_text(encoding="utf-8"), encoding="utf-8")
            written.append(dest)
            print(f"  wrote: {dest.relative_to(ios_dir)}")

    return written


def _read_skill() -> str:
    if SKILL_PATH.is_file():
        return SKILL_PATH.read_text(encoding="utf-8")
    return ""


def _xcode_workspace_args(ios_dir: Path) -> tuple[str, str] | None:
    workspace = ios_dir / "Runner.xcworkspace"
    project = ios_dir / "Runner.xcodeproj"
    if workspace.is_dir():
        return "-workspace", str(workspace)
    if project.is_dir():
        return "-project", str(project)
    return None


def parse_build_errors(text: str) -> list[str]:
    errors: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if " error:" in s or s.startswith("error:"):
            errors.append(s)
    return errors


def run_xcodebuild_build_for_testing(
    ios_dir: Path,
    log_path: Path,
    *,
    dry_run: bool = False,
    simulator_name: str = DEFAULT_SIMULATOR_NAME,
) -> BuildReport:
    ws = _xcode_workspace_args(ios_dir)
    if ws is None:
        return BuildReport(
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            exit_code=1,
            succeeded=False,
            errors=["未找到 Runner.xcworkspace / Runner.xcodeproj"],
            log_path=str(log_path),
        )
    flag, name = ws
    if not runner_tests_target_exists(ios_dir):
        return BuildReport(
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            exit_code=2,
            succeeded=False,
            errors=["RunnerTests target 不存在于 project.pbxproj"],
            log_path=str(log_path),
        )
    try:
        sim_udid = resolve_simulator_udid(simulator_name)
    except SystemExit as exc:
        return BuildReport(
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            exit_code=1,
            succeeded=False,
            errors=[str(exc)],
            log_path=str(log_path),
        )

    destination = simulator_destination(sim_udid)
    cmd = [
        "xcodebuild",
        "build-for-testing",
        flag,
        name,
        "-scheme",
        "Runner",
        "-destination",
        destination,
    ]
    print(f"\n==> xcodebuild build-for-testing → {log_path}")
    if dry_run:
        print(f"    [dry-run] {' '.join(cmd)}")
        return BuildReport(
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            exit_code=0,
            succeeded=True,
            log_path=str(log_path),
        )

    log_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, cwd=ios_dir, capture_output=True, text=True, check=False)
    out = (proc.stdout or "") + (proc.stderr or "")
    log_path.write_text(out, encoding="utf-8")
    errors = parse_build_errors(out)
    ok = proc.returncode == 0
    if ok:
        print("    PASS: build-for-testing")
    else:
        print(f"    FAIL: build-for-testing (exit {proc.returncode}), 见 {log_path}")
        for line in errors[-5:]:
            print(f"      {line}")
    return BuildReport(
        timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        exit_code=proc.returncode,
        succeeded=ok,
        errors=errors,
        log_path=str(log_path),
    )


def _core_ko_method_index(ios_dir: Path) -> str:
    core_dir = ios_dir / "Runner" / "src" / "Core"
    methods = scan_ko_methods(core_dir)
    lines = ["| method | file |", "|--------|------|"]
    for m in methods[:200]:
        lines.append(f"| `{m.name}` | {m.file} |")
    if len(methods) > 200:
        lines.append(f"| … | +{len(methods) - 200} more |")
    return "\n".join(lines)


def build_adjust_agent_prompt(
    ios_dir: Path,
    api_issues: list[str],
) -> str:
    """仅 --phase agent：修正测试里错误的 ko_* / 类型引用。"""
    issues_block = "\n".join(f"- {x}" for x in api_issues) if api_issues else "_(静态检查未发现，仍请抽查测试文件)_"
    return f"""post-refactor-tests — 修正 RunnerTests 中对 Core API 的引用

## 任务（简短）
1. 只读对照 `{ios_dir}/Runner/src/Core/` 里**实际存在**的 `func ko_*`
2. **只改** `{ios_dir}/RunnerTests/`（及必要时 project.pbxproj）
3. 修正测试中错误的 `ko_*` 调用、参数、类型；保证 **xcodebuild build-for-testing** 可通过
4. **禁止**改 `Runner/src/Core/`；**禁止**改 `KoRequestParamChecks` 的 FieldSpec 校验规则
5. 不要 git commit
6. 末行写 `BUILD: PASS` 或 `BUILD: FAIL`
{RUNNERTESTS_COMPILE_FIX_NOTE}

## 静态检查发现
{issues_block}

## Core ko_* 索引（节选）
{_core_ko_method_index(ios_dir)}
"""


def build_repair_agent_prompt(
    ios_dir: Path,
    *,
    kind: str,
    round_no: int,
    build_report: BuildReport | None = None,
    test_report: TestRunReport | None = None,
    api_issues: list[str] | None = None,
    fixed_so_far: list[str] | None = None,
    base_branch: str | None = None,
) -> str:
    """编译失败：修编译；测试失败：参考 Core_test_temp 修 Core。"""
    log_excerpt = ""
    failure_analysis = ""
    if kind == "compile" and build_report and build_report.log_path:
        p = Path(build_report.log_path)
        if p.is_file():
            raw = p.read_text(encoding="utf-8", errors="replace")
            log_excerpt = raw[-10000:]
    elif kind == "test" and test_report and test_report.log_path:
        p = Path(test_report.log_path)
        if p.is_file():
            raw = p.read_text(encoding="utf-8", errors="replace")
            log_excerpt = _extract_testing_log_section(raw)
        failure_analysis = build_failure_analysis_block(
            ios_dir, test_report, base_branch=base_branch
        )

    errors_block = ""
    if build_report and build_report.errors:
        errors_block = "\n".join(f"- {e}" for e in build_report.errors[-20:])

    api_block = ""
    if api_issues:
        api_block = "\n".join(f"- {x}" for x in api_issues)

    fixed_block = "\n".join(f"- {x}" for x in (fixed_so_far or [])) or "_(尚无)_"

    if kind == "compile":
        goal = (
            "RunnerTests 编译失败：对照当前 Core 里最新的 `ko_*` 签名与类型，"
            "修 RunnerTests 直到 `xcodebuild build-for-testing` 通过。"
        )
        detail = f"## 编译错误\n{errors_block}"
        done = "BUILD: PASS 或 BUILD: FAIL"
        constraints = f"""- **只改** `{ios_dir}/RunnerTests/`（及 pbxproj）
- 以 `{core_dir(ios_dir)}` 中**当前**的 `func ko_*` 为准，更新测试调用、参数、类型
- **禁止**改 Core、Core_test_temp、**KoRequestParamChecks 的 FieldSpec**
- 不要 git commit
{RUNNERTESTS_COMPILE_FIX_NOTE}"""
        title = f"post-refactor-tests — 修 RunnerTests 编译（第 {round_no} 轮）"
        log_section_title = "编译日志摘录"
        base_block = ""
    else:
        goal = (
            "有用例未 pass：RunnerTests 是回归标准，不要改测试。"
            "到 Core_test_temp 找 base 分支的相应逻辑，**修当前 Core** 使行为与基线一致。"
        )
        detail = ""
        done = "TESTS: PASS 或 TESTS: FAIL"
        constraints = f"""- **默认只改** `{core_dir(ios_dir)}`（参考 `{core_temp_dir(ios_dir)}` 的 base 逻辑）
- **例外**：Core 行为已与 base 一致，失败仅因 `KoRequestParamChecks` FieldSpec 写错 → 只修 `RunnerTests/Support/KoRequestParamChecks.swift`（oauthType 等只校验长度，不绑具体值）
- **禁止**改 Core_test_temp；不要 git commit"""
        title = f"post-refactor-tests — 修 Core（第 {round_no} 轮 · 用例失败）"
        log_section_title = "测试日志摘录"
        base_block = core_temp_prompt_block(ios_dir, base_branch=base_branch)

    analysis_section = f"\n{failure_analysis}\n" if failure_analysis else ""

    return f"""{title}

## 目标
{goal}

## 约束
{constraints}
- 末行写 `{done}`

{detail}{analysis_section}
## API 引用问题（若有）
{api_block or "_(无)_"}

## 已修复
{fixed_block}

## {log_section_title}
```
{log_excerpt or "_(无)_"}
```
{base_block}
"""


def _key_tail(key: str) -> str:
    return key[-4:] if len(key) >= 4 else key


def collect_api_keys(args: argparse.Namespace) -> list[str]:
    """从 --api-key / API_KEYS / API_KEYS_FILE / CURSOR_API_KEY 收集 key（去重保序）。"""
    keys: list[str] = []
    seen: set[str] = set()

    def add(raw: str) -> None:
        k = raw.strip()
        if k and k not in seen:
            seen.add(k)
            keys.append(k)

    if getattr(args, "api_key", None):
        add(args.api_key)

    env_keys = os.environ.get("API_KEYS", "").strip()
    if env_keys:
        for part in re.split(r"[,;\s]+", env_keys):
            add(part)

    keys_file = os.environ.get("API_KEYS_FILE", "").strip()
    if keys_file:
        path = Path(keys_file)
        if not path.is_file():
            raise SystemExit(f"API_KEYS_FILE 不存在: {keys_file}")
        for line in path.read_text(encoding="utf-8").splitlines():
            add(line.split("#", 1)[0])

    add(os.environ.get("CURSOR_API_KEY", ""))
    return keys


@dataclass
class ApiKeyPool:
    keys: list[str]
    index: int = 0

    @property
    def using_api_key(self) -> bool:
        return bool(self.keys)

    def active_key(self) -> str | None:
        if not self.keys:
            return None
        return self.keys[self.index]

    def apply_to_env(self) -> None:
        key = self.active_key()
        if key:
            os.environ["CURSOR_API_KEY"] = key
        else:
            os.environ.pop("CURSOR_API_KEY", None)

    def ensure_ready(self, *, dry_run: bool, skip_login: bool) -> None:
        print("\n==> 检查 Cursor Agent 鉴权")
        if self.keys:
            for i, key in enumerate(self.keys):
                if agent_models_ok(key):
                    self.index = i
                    self.apply_to_env()
                    print(
                        f"    使用 API key #{i + 1}/{len(self.keys)}"
                        f"（尾号 …{_key_tail(key)}）"
                    )
                    return
            raise SystemExit(
                "所有 API key agent models 鉴权失败；"
                "请检查 --api-key / API_KEYS / CURSOR_API_KEY"
            )

        if agent_models_ok(None):
            self.apply_to_env()
            status = agent_json_status()
            email = ""
            if status:
                email = (status.get("userInfo") or {}).get("email", "")
            hint = f" ({email})" if email else ""
            print(f"    agent 鉴权: OAuth 可用（agent models OK）{hint}")
            return

        if skip_login:
            raise SystemExit(
                "未登录且指定了 --skip-login。"
                "请设置 --api-key / API_KEYS / CURSOR_API_KEY，或去掉 --skip-login 后重试。"
            )

        if dry_run:
            print(f"    [dry-run] 将执行: {AGENT_BIN} login")
            return

        print("    未登录或 OAuth 不可用，启动 agent login …")
        proc = subprocess.run([AGENT_BIN, "login"], check=False)
        if proc.returncode != 0:
            raise SystemExit(
                "agent login 失败；请手动登录或设置 --api-key / CURSOR_API_KEY"
            )
        if not agent_models_ok(None):
            raise SystemExit(
                "login 后 agent models 仍不可用；"
                "无人值守建议设置 API_KEYS 或 CURSOR_API_KEY"
            )
        print("    登录成功。")

    def rotate_if_auth_failed(self, log_text: str) -> bool:
        if not self.keys or not any(m in log_text for m in _AGENT_AUTH_MARKERS):
            return False
        for i in range(self.index + 1, len(self.keys)):
            key = self.keys[i]
            if not agent_models_ok(key):
                continue
            self.index = i
            self.apply_to_env()
            print(
                f"    ↻ 切换 API key #{i + 1}/{len(self.keys)}"
                f"（尾号 …{_key_tail(key)}）"
            )
            return True
        return False


def agent_json_status() -> dict | None:
    try:
        proc = subprocess.run(
            [AGENT_BIN, "status", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=AGENT_STATUS_TIMEOUT_SECS,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def agent_models_ok(api_key: str | None) -> bool:
    args = [AGENT_BIN, "models"]
    if api_key:
        args.extend(["--api-key", api_key])
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=AGENT_STATUS_TIMEOUT_SECS,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    text = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0 and not any(m in text for m in _AGENT_AUTH_MARKERS)


def _append_agent_auth(args: list[str]) -> None:
    key = os.environ.get("CURSOR_API_KEY", "").strip()
    if key:
        args.extend(["--api-key", key])


def run_agent(
    git_root: Path,
    prompt: str,
    log_path: Path,
    label: str,
    *,
    dry_run: bool = False,
    model: str | None = None,
    timeout_secs: int | None = None,
    key_pool: ApiKeyPool | None = None,
) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n==> agent [{label}] → {log_path}")
    if dry_run:
        log_path.write_text(f"# {label}\n\n{prompt}\n", encoding="utf-8")
        print("    [dry-run] prompt 已写入 log")
        return 0

    header = f"# {label}\n\n{prompt}\n\n---\n\n"
    max_attempts = 2 if key_pool and key_pool.using_api_key else 1
    last_rc = 1

    for attempt in range(1, max_attempts + 1):
        if attempt > 1:
            print(f"    ↻ 使用下一把 API key 重试 [{label}]")
        log_path.write_text(header, encoding="utf-8")
        args = [
            AGENT_BIN,
            "--print",
            "--force",
            "--trust",
            "--workspace",
            str(git_root),
        ]
        _append_agent_auth(args)
        if model:
            args.extend(["--model", model])
        args.append(prompt)

        if timeout_secs:
            print(f"    agent 运行中（最长 {timeout_secs // 60}m{timeout_secs % 60}s，日志实时写入）")

        try:
            with log_path.open("a", encoding="utf-8") as logf:
                proc = subprocess.Popen(
                    args,
                    cwd=git_root,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )

                def _pump() -> None:
                    assert proc.stdout is not None
                    for line in proc.stdout:
                        logf.write(line)
                        logf.flush()

                pump = threading.Thread(target=_pump, daemon=True)
                pump.start()
                started = time.monotonic()
                last_hb = started
                while proc.poll() is None:
                    elapsed = int(time.monotonic() - started)
                    if timeout_secs and elapsed >= timeout_secs:
                        proc.kill()
                        proc.wait(timeout=5)
                        raise subprocess.TimeoutExpired(args, timeout_secs)
                    if time.monotonic() - last_hb >= 45:
                        print(f"    … agent [{label}] 进行中 ({elapsed}s)")
                        last_hb = time.monotonic()
                    time.sleep(1)
                pump.join(timeout=5)
                last_rc = proc.returncode or 0
        except subprocess.TimeoutExpired:
            print(f"    ⏰ agent [{label}] 超时 ({timeout_secs}s)")
            with log_path.open("a", encoding="utf-8") as logf:
                logf.write(f"\n\n--- AGENT TIMEOUT after {timeout_secs}s ---\n")
            return -1

        if last_rc == 0:
            print(f"    ✓ agent [{label}] 完成")
            return 0

        print(f"    ⚠ agent [{label}] exit {last_rc}")
        if attempt < max_attempts and key_pool:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-12000:]
            if key_pool.rotate_if_auth_failed(tail):
                continue
        break

    return last_rc


def _simctl_devices_available() -> list[dict[str, str]]:
    proc = subprocess.run(
        ["xcrun", "simctl", "list", "devices", "available", "-j"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return []
    rows: list[dict[str, str]] = []
    for runtime, devices in (payload.get("devices") or {}).items():
        if not isinstance(devices, list):
            continue
        for dev in devices:
            if not isinstance(dev, dict):
                continue
            name = dev.get("name")
            udid = dev.get("udid")
            state = dev.get("state")
            if isinstance(name, str) and isinstance(udid, str) and isinstance(state, str):
                rows.append({"name": name, "udid": udid, "state": state, "runtime": runtime})
    return rows


def resolve_simulator_udid(device_name: str = DEFAULT_SIMULATOR_NAME) -> str:
    matches = [d for d in _simctl_devices_available() if d["name"] == device_name]
    if not matches:
        raise SystemExit(
            f"FAIL: 未找到可用模拟器「{device_name}」。请在 Xcode → Devices and Simulators 中创建。"
        )

    booted = [d for d in matches if d["state"] == "Booted"]
    if booted:
        udid = booted[0]["udid"]
        print(f"    simulator: {device_name} ({udid[:8]}…) already booted")
        return udid

    target = matches[0]
    udid = target["udid"]
    print(f"    simulator: booting {device_name} ({udid[:8]}…)")
    proc = subprocess.run(
        ["xcrun", "simctl", "boot", udid],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise SystemExit(f"FAIL: 无法启动模拟器 {device_name} ({udid}): {err}")
    return udid


def simulator_destination(udid: str) -> str:
    return f"platform=iOS Simulator,id={udid}"


def reset_att_permission(udid: str, bundle_id: str) -> None:
    proc = subprocess.run(
        ["xcrun", "simctl", "privacy", udid, "reset", "advertising", bundle_id],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        print(f"    simctl privacy reset advertising {bundle_id} on {udid[:8]}…")
    else:
        err = (proc.stderr or proc.stdout or "").strip()
        print(f"    simctl privacy reset skipped ({err or 'failed'})")


def uninstall_app_from_simulator(udid: str, bundle_id: str) -> None:
    proc = subprocess.run(
        ["xcrun", "simctl", "uninstall", udid, bundle_id],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        print(f"    simctl uninstall {bundle_id} on {udid[:8]}…")
    else:
        err = (proc.stderr or proc.stdout or "").strip()
        print(f"    simctl uninstall skipped ({err or 'not installed'})")


def _append_test_case(
    cases: list[TestCaseResult],
    seen: set[tuple[str, str]],
    suite: str,
    method: str,
    status: str,
    duration: str | None,
) -> None:
    key = (suite, method)
    if key in seen:
        return
    seen.add(key)
    cases.append(TestCaseResult(suite=suite, method=method, status=status, duration=duration))


def parse_test_log(text: str, log_path: Path) -> TestRunReport:
    cases: list[TestCaseResult] = []
    seen: set[tuple[str, str]] = set()
    for line in text.splitlines():
        m = TEST_CASE_RE.search(line) or TEST_CASE_RE_LEGACY.search(line)
        if not m:
            continue
        _append_test_case(
            cases,
            seen,
            m.group(1),
            m.group(2),
            m.group(3).lower(),
            m.group(4),
        )

    outcome = TEST_OUTCOME_RE.search(text)
    succeeded = outcome is not None and outcome.group(1) == "SUCCEEDED"
    if outcome is None and cases:
        succeeded = all(c.status == "passed" for c in cases)

    conclusions: list[str] = []
    for block in CONCLUSION_BLOCK_RE.finditer(text):
        body = block.group(1).strip()
        if body:
            conclusions.append(body)

    failure_lines: list[str] = []
    in_test_section = False
    for line in text.splitlines():
        if "Testing started" in line:
            in_test_section = True
        if not in_test_section:
            continue
        s = line.strip()
        if not s:
            continue
        if any(
            k in s
            for k in (
                "XCTAssert",
                "XCTFail",
                "failed (",
                "Test case '",
                "TEST FAILED",
                "error:",
                "失败 —",
                "项未通过",
                "验证不通过",
            )
        ) or s.startswith("[Ko"):
            failure_lines.append(s)
    failure_excerpt = "\n".join(failure_lines[-50:])
    if not failure_excerpt:
        failure_excerpt = _extract_testing_log_section(text, max_chars=4000)

    return TestRunReport(
        timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        exit_code=0 if succeeded else 1,
        succeeded=succeeded,
        cases=cases,
        conclusions=conclusions,
        failure_excerpt=failure_excerpt,
        log_path=str(log_path),
    )


def write_test_report(report: TestRunReport, log_dir: Path, *, tag: str = "latest") -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        **asdict(report),
        "cases": [asdict(c) for c in report.cases],
        "summary": report.summary_line(),
    }
    path = log_dir / f"test-run-{tag}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    latest = log_dir / "test-run-latest.json"
    latest.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    return path


def print_test_report(report: TestRunReport) -> None:
    passed = sum(1 for c in report.cases if c.status == "passed")
    failed = sum(1 for c in report.cases if c.status == "failed")
    total = len(report.cases)
    print(f"\n==> 测试结果: {report.summary_line()}")
    if total == 0:
        print("    （未从 xcodebuild 日志解析到用例明细，请查看 xcodebuild-test.log）")
        return
    print(f"    用例: {passed} 通过, {failed} 失败, 共 {total}")
    current_suite = ""
    for c in report.cases:
        if c.suite != current_suite:
            current_suite = c.suite
            print(f"    [{current_suite}]")
        mark = "✓" if c.status == "passed" else "✗"
        dur = f" ({c.duration})" if c.duration else ""
        print(f"      {mark} {c.method}{dur}")
    for block in report.conclusions:
        print(f"    --- 结论 ---\n{block}")


def write_post_refactor_notes(
    ios_dir: Path,
    *,
    reports: list[TestRunReport],
    fixed_issues: list[str],
    unresolved_issues: list[str],
    fix_timed_out: bool,
) -> Path:
    tests_dir = ios_dir / "RunnerTests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    path = tests_dir / NOTES_FILE
    last = reports[-1] if reports else None
    status = "PASS" if last and last.succeeded else "FAIL"

    lines = [
        "// PostRefactorTestNotes.swift",
        "// 由 post_refactor_tests.py 自动生成，记录测试修复结果。请勿手动编辑。",
        f"// generated: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        "//",
        "/*",
        " POST-REFACTOR TEST REPORT",
        "",
        f" 整体状态: {status}",
        f" 测试轮次: {len(reports)}",
        "",
    ]

    if last:
        lines.append(f" 末次摘要: {last.summary_line()}")
        lines.append("")
        if last.conclusions:
            lines.append(" 末次结论块:")
            for block in last.conclusions:
                for ln in block.splitlines():
                    lines.append(f"   {ln}")
            lines.append("")

    lines.append(" 已修复:")
    if fixed_issues:
        for item in fixed_issues:
            lines.append(f" - {item}")
    else:
        lines.append(" - (无)")
    lines.append("")
    lines.append(" 未修复:")
    if unresolved_issues:
        for item in unresolved_issues:
            lines.append(f" - {item}")
    else:
        lines.append(" - (无)")
    if fix_timed_out:
        lines.append("")
        lines.append(f" 备注: AI 修复循环已达 {FIX_LOOP_TIMEOUT_SECS // 60} 分钟上限后停止。")
    lines.extend(["", "*/", ""])
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n==> 工程注释已写入: {path.relative_to(ios_dir)}")
    return path


def run_xcodebuild_tests(
    ios_dir: Path,
    log_path: Path,
    *,
    dry_run: bool = False,
    simulator_name: str = DEFAULT_SIMULATOR_NAME,
) -> TestRunReport:
    workspace = ios_dir / "Runner.xcworkspace"
    project = ios_dir / "Runner.xcodeproj"
    if workspace.is_dir():
        flag, name = "-workspace", str(workspace)
    elif project.is_dir():
        flag, name = "-project", str(project)
    else:
        print("FAIL: 未找到 Runner.xcworkspace / Runner.xcodeproj")
        return TestRunReport(
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            exit_code=1,
            succeeded=False,
            failure_excerpt="missing xcodeproj",
            log_path=str(log_path),
        )

    if not runner_tests_target_exists(ios_dir):
        print("SKIP: RunnerTests target 不存在于 project.pbxproj")
        return TestRunReport(
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            exit_code=2,
            succeeded=False,
            failure_excerpt="RunnerTests target missing",
            log_path=str(log_path),
        )

    try:
        sim_udid = resolve_simulator_udid(simulator_name)
    except SystemExit as exc:
        print(str(exc))
        return TestRunReport(
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            exit_code=1,
            succeeded=False,
            failure_excerpt=str(exc),
            log_path=str(log_path),
        )

    destination = simulator_destination(sim_udid)
    cmd = [
        "xcodebuild",
        "test",
        flag,
        name,
        "-scheme",
        "Runner",
        "-destination",
        destination,
        "-only-testing:RunnerTests",
    ]
    print(f"\n==> xcodebuild test → {log_path}")
    if dry_run:
        print(f"    [dry-run] {' '.join(cmd)}")
        return TestRunReport(
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            exit_code=0,
            succeeded=True,
            log_path=str(log_path),
        )

    reset_att_permission(sim_udid, APP_BUNDLE_ID)
    uninstall_app_from_simulator(sim_udid, APP_BUNDLE_ID)

    log_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        cmd,
        cwd=ios_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    log_path.write_text(out, encoding="utf-8")
    report = parse_test_log(out, log_path)
    report.exit_code = proc.returncode if proc.returncode != 0 else report.exit_code
    report.succeeded = proc.returncode == 0 and report.succeeded

    if report.succeeded:
        print("    PASS: xcodebuild test")
    else:
        print(f"    FAIL: xcodebuild test (exit {proc.returncode}), 见 {log_path}")
    print_test_report(report)
    return report


def run_compile_fix_loop(
    ios_dir: Path,
    git_root: Path,
    log_dir: Path,
    initial_build: BuildReport,
    api_issues: list[str],
    *,
    args: argparse.Namespace,
    key_pool: ApiKeyPool | None = None,
) -> tuple[int, BuildReport, ApiKeyPool | None, list[str], list[str]]:
    """编译失败时 AI 修 RunnerTests → 重新 build-for-testing。"""
    build = initial_build
    fixed_issues: list[str] = []
    unresolved = list(build.errors[-10:]) if build.errors else ["compile failed"]

    if build.succeeded:
        return 0, build, key_pool, fixed_issues, []

    if args.skip_agent or args.skip_fix:
        return 1, build, key_pool, fixed_issues, unresolved

    key_pool = ensure_key_pool(args, key_pool)
    deadline = time.monotonic() + args.fix_timeout
    round_no = 0

    print(f"\n==> AI 编译修复循环（按当前 Core API 修 RunnerTests，限时 {args.fix_timeout // 60} 分钟）")
    while time.monotonic() < deadline:
        round_no += 1
        remaining = int(deadline - time.monotonic())
        if remaining < 90:
            print(f"    剩余 {remaining}s，不足以继续修复")
            break

        agent_timeout = min(remaining - 60, FIX_AGENT_ROUND_TIMEOUT_SECS)
        if round_no == 1:
            print("    编译失败 → 只改 RunnerTests，对齐当前 Core 最新 ko_*")
        prompt = build_repair_agent_prompt(
            ios_dir,
            kind="compile",
            round_no=round_no,
            build_report=build,
            api_issues=api_issues,
            fixed_so_far=fixed_issues,
        )
        rc = run_agent(
            git_root,
            prompt,
            log_dir / f"agent-compile-round{round_no}.log",
            f"compile-round-{round_no}",
            dry_run=args.dry_run,
            model=args.model,
            timeout_secs=agent_timeout if not args.dry_run else None,
            key_pool=key_pool,
        )
        if args.dry_run:
            return 0, build, key_pool, fixed_issues, []

        prev_errors = list(build.errors)
        build = run_xcodebuild_build_for_testing(
            ios_dir,
            log_dir / f"xcodebuild-build-round{round_no}.log",
            dry_run=False,
            simulator_name=args.simulator,
        )
        if build.succeeded:
            if prev_errors:
                fixed_issues.append(f"编译错误已消除（第 {round_no} 轮）")
            unresolved.clear()
            print(f"    ✓ 第 {round_no} 轮后编译通过")
            return 0, build, key_pool, fixed_issues, unresolved

        unresolved = build.errors[-10:] if build.errors else ["compile still failing"]
        print(f"    第 {round_no} 轮后仍编译失败")
        if rc != 0:
            print(f"    warn: agent compile round {round_no} exit {rc}")

    return 1, build, key_pool, fixed_issues, unresolved


def run_fix_loop(
    ios_dir: Path,
    git_root: Path,
    log_dir: Path,
    initial_report: TestRunReport,
    *,
    api_issues: list[str] | None = None,
    dry_run: bool = False,
    model: str | None = None,
    fix_timeout_secs: int = FIX_LOOP_TIMEOUT_SECS,
    key_pool: ApiKeyPool | None = None,
    args: argparse.Namespace | None = None,
) -> tuple[int, list[TestRunReport], list[str], list[str]]:
    """失败时 AI 修复 → 重跑，总限时 fix_timeout_secs。"""
    reports: list[TestRunReport] = [initial_report]
    fixed_issues: list[str] = []
    unresolved_issues: list[str] = [
        f"{c.suite}.{c.method}" for c in initial_report.failed_cases
    ]
    if initial_report.succeeded:
        return 0, reports, fixed_issues, unresolved_issues

    deadline = time.monotonic() + fix_timeout_secs
    round_no = 0
    report = initial_report

    print(f"\n==> AI 修复循环（参考 Core_test_temp 修 Core，限时 {fix_timeout_secs // 60} 分钟）")
    while time.monotonic() < deadline:
        round_no += 1
        remaining = int(deadline - time.monotonic())
        if remaining < 90:
            print(f"    剩余 {remaining}s，不足以继续修复")
            break

        agent_timeout = min(remaining - 60, FIX_AGENT_ROUND_TIMEOUT_SECS)
        print(
            f"\n    第 {round_no} 轮：{len(report.failed_cases)} 个用例未 pass → "
            "参考 Core_test_temp 修 Core（不改 RunnerTests）"
        )
        base_branch = effective_base_branch(args) if args else None
        prompt = build_repair_agent_prompt(
            ios_dir,
            kind="test",
            round_no=round_no,
            test_report=report,
            api_issues=api_issues,
            fixed_so_far=fixed_issues,
            base_branch=base_branch,
        )
        rc = run_agent(
            git_root,
            prompt,
            log_dir / f"agent-fix-round{round_no}.log",
            f"fix-round-{round_no}",
            dry_run=dry_run,
            model=model,
            timeout_secs=agent_timeout if not dry_run else None,
            key_pool=key_pool,
        )
        if dry_run:
            return 0, reports, fixed_issues, []

        prev_failed = {f"{c.suite}.{c.method}" for c in report.failed_cases}
        report = run_xcodebuild_tests(
            ios_dir,
            log_dir / f"xcodebuild-test-round{round_no}.log",
            simulator_name=DEFAULT_SIMULATOR_NAME,
        )
        write_test_report(report, log_dir, tag=f"round{round_no}")
        reports.append(report)

        if report.succeeded:
            fixed_issues.extend(sorted(prev_failed))
            unresolved_issues.clear()
            print(f"    ✓ 第 {round_no} 轮修复后全部通过")
            return 0, reports, fixed_issues, unresolved_issues

        now_failed = {f"{c.suite}.{c.method}" for c in report.failed_cases}
        resolved = prev_failed - now_failed
        fixed_issues.extend(sorted(resolved))
        unresolved_issues = sorted(now_failed)
        print(f"    第 {round_no} 轮后仍失败: {', '.join(unresolved_issues) or '(见日志)'}")

        if rc != 0:
            print(f"    warn: agent round {round_no} exit {rc}")

    timed_out = True
    write_post_refactor_notes(
        ios_dir,
        reports=reports,
        fixed_issues=fixed_issues,
        unresolved_issues=unresolved_issues,
        fix_timed_out=timed_out,
    )
    return 1, reports, fixed_issues, unresolved_issues


def phase_plan(args: argparse.Namespace) -> TestPlan:
    ios_dir = Path(args.project_root).resolve()
    git_root = _git_root(ios_dir)
    core_path = core_dir(ios_dir)
    if not core_path.is_dir():
        raise SystemExit(f"Core 目录不存在: {core_path}")

    core_rel = str(core_path.relative_to(git_root))
    base_ref = effective_base_branch(args)
    if args.only_file:
        scope_files = {args.only_file}
    elif base_ref:
        scope_files = git_changed_core_files(git_root, base_ref, core_rel)
    else:
        scope_files = set()

    all_methods = scan_ko_methods(core_path)
    changed_methods = methods_in_files(all_methods, scope_files) if scope_files else []

    suites = suites_for_scope(scope_files)
    plan = TestPlan(
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        project_root=str(ios_dir),
        baseline_branch=base_ref,
        only_files=sorted(scope_files) if scope_files else [],
        changed_methods=changed_methods,
        suites=suites,
        runner_tests_target_exists=runner_tests_target_exists(ios_dir),
        unit_tests_supported=check_unit_test_support(ios_dir).supported,
    )

    out_dir = Path(args.log_dir).resolve()
    md = write_plan(plan, out_dir)
    print(f"==> plan: {md}")
    print(f"    suites: {len(suites)}, changed methods: {len(changed_methods)}")
    return plan


def phase_needs_agent(args: argparse.Namespace) -> bool:
    if args.skip_agent:
        return False
    return args.phase in ("agent", "fix")


def ensure_key_pool(args: argparse.Namespace, key_pool: ApiKeyPool | None) -> ApiKeyPool:
    if key_pool is not None:
        return key_pool
    pool = ApiKeyPool(collect_api_keys(args))
    pool.ensure_ready(dry_run=args.dry_run, skip_login=args.skip_login)
    return pool


def setup_agent_auth(args: argparse.Namespace) -> ApiKeyPool | None:
    if not phase_needs_agent(args):
        return None
    return ensure_key_pool(args, None)


def run_full_pipeline(args: argparse.Namespace) -> int:
    """plan → scaffold → 校验 API → build →（编译失败则 AI 修）→ test →（失败则 AI 修）。"""
    ios_dir = Path(args.project_root).resolve()
    git_root = _git_root(ios_dir)
    log_dir = Path(args.log_dir).resolve()
    log_dir.mkdir(parents=True, exist_ok=True)
    key_pool: ApiKeyPool | None = None

    print("=" * 60)
    print("post-refactor-tests 全流程")
    print(f"  iOS 工程: {ios_dir}")
    print(f"  日志目录: {log_dir}")
    print("=" * 60)

    plan = phase_plan(args)
    _ = plan

    print("\n==> scaffold RunnerTests")
    scaffold_tests(ios_dir, plan.suites, force=args.force_scaffold)

    api_issues = print_api_ref_check(ios_dir)

    build = run_xcodebuild_build_for_testing(
        ios_dir,
        log_dir / "xcodebuild-build.log",
        dry_run=args.dry_run,
        simulator_name=args.simulator,
    )
    print(f"\n{build.summary_line()}")

    if not build.succeeded:
        if args.skip_fix or args.skip_agent or args.dry_run:
            if not args.dry_run:
                write_post_refactor_notes(
                    ios_dir,
                    reports=[],
                    fixed_issues=[],
                    unresolved_issues=build.errors[-10:] or ["编译失败"],
                    fix_timed_out=False,
                )
            return build.exit_code or 1

        crc, build, key_pool, cfixed, cunresolved = run_compile_fix_loop(
            ios_dir,
            git_root,
            log_dir,
            build,
            api_issues,
            args=args,
            key_pool=key_pool,
        )
        print(f"\n{build.summary_line()}")
        if not build.succeeded:
            write_post_refactor_notes(
                ios_dir,
                reports=[],
                fixed_issues=cfixed,
                unresolved_issues=cunresolved or ["编译未通过"],
                fix_timed_out=(crc != 0),
            )
            return crc or 1

    if args.skip_run:
        print("\n==> skip run (--skip-run)")
        return 0

    report = run_xcodebuild_tests(
        ios_dir,
        log_dir / "xcodebuild-test.log",
        dry_run=args.dry_run,
        simulator_name=args.simulator,
    )
    write_test_report(report, log_dir, tag="initial")
    print(f"\n{report.summary_line()}")

    if report.succeeded:
        if not args.dry_run:
            write_post_refactor_notes(
                ios_dir,
                reports=[report],
                fixed_issues=[],
                unresolved_issues=[],
                fix_timed_out=False,
            )
        return 0

    if args.skip_fix or args.dry_run:
        if not args.dry_run:
            write_post_refactor_notes(
                ios_dir,
                reports=[report],
                fixed_issues=[],
                unresolved_issues=[f"{c.suite}.{c.method}" for c in report.failed_cases],
                fix_timed_out=False,
            )
        return report.exit_code or 1

    key_pool = ensure_key_pool(args, key_pool)
    rc, reports, fixed, unresolved = run_fix_loop(
        ios_dir,
        git_root,
        log_dir,
        report,
        api_issues=api_issues,
        dry_run=args.dry_run,
        model=args.model,
        fix_timeout_secs=args.fix_timeout,
        key_pool=key_pool,
        args=args,
    )
    final = reports[-1]
    print(f"\n{final.summary_line()}")

    if final.succeeded:
        write_post_refactor_notes(
            ios_dir,
            reports=reports,
            fixed_issues=fixed,
            unresolved_issues=[],
            fix_timed_out=False,
        )
        return 0

    # run_fix_loop 超时分支已写 notes；未超时但失败也补写
    if rc != 0:
        write_post_refactor_notes(
            ios_dir,
            reports=reports,
            fixed_issues=fixed,
            unresolved_issues=unresolved,
            fix_timed_out=True,
        )
    return rc


def main() -> int:
    parser = argparse.ArgumentParser(
        description="重构后行为回归测试（独立步骤）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python3 post_refactor_tests.py -p /path/to/ios
  python3 post_refactor_tests.py -p /path/to/ios --api-key key_xxx
  API_KEYS="k1,k2" python3 post_refactor_tests.py -p /path/to/ios
  python3 post_refactor_tests.py -p /path/to/ios --phase run --skip-agent
  python3 post_refactor_tests.py -p /path/to/ios --base-branch A_Stage/1.0
        """,
    )
    parser.add_argument(
        "-p",
        "--project-root",
        required=True,
        help="iOS 工程根目录（含 Runner.xcworkspace 或 Runner.xcodeproj）",
    )
    parser.add_argument(
        "--phase",
        choices=["plan", "scaffold", "agent", "run", "fix", "all"],
        default="all",
        help=(
            "plan=扫描计划; scaffold=写模板; agent=仅修测试 API 引用; "
            "run=先编译再 test; fix=仅 AI 修复失败用例; all=完整流程（默认）"
        ),
    )
    parser.add_argument(
        "--base-branch",
        default=None,
        help="从该 git 分支检出 Core → Core_test_temp（只读对照，流程结束自动删除）",
    )
    parser.add_argument(
        "--baseline-branch",
        default=None,
        help="对比基线分支（git diff 范围；未指定 --base-branch 时亦用于 Core_test_temp）",
    )
    parser.add_argument("--only-file", default=None, help="仅关注单个 Core 文件")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR), help="计划与日志目录")
    parser.add_argument("--dry-run", action="store_true", help="不写 agent、不跑真 xcodebuild")
    parser.add_argument("--force-scaffold", action="store_true", help="覆盖已有测试文件")
    parser.add_argument("--skip-agent", action="store_true", help="跳过 AI 修正/修复")
    parser.add_argument("--skip-run", action="store_true", help="跳过 xcodebuild test")
    parser.add_argument("--skip-fix", action="store_true", help="测试失败时不进入 AI 修复循环")
    parser.add_argument(
        "--fix-timeout",
        type=int,
        default=FIX_LOOP_TIMEOUT_SECS,
        help=f"AI 修复循环总限时秒数（默认 {FIX_LOOP_TIMEOUT_SECS}=30min）",
    )
    parser.add_argument(
        "--agent-timeout",
        type=int,
        default=FIX_AGENT_ROUND_TIMEOUT_SECS,
        help="单次 agent 调用超时秒数",
    )
    parser.add_argument(
        "--simulator",
        default=DEFAULT_SIMULATOR_NAME,
        help=f"xcodebuild 模拟器名称（默认 {DEFAULT_SIMULATOR_NAME}）",
    )
    parser.add_argument("--model", default=os.environ.get("AGENT_MODEL", "auto"))
    parser.add_argument(
        "--api-key",
        default=None,
        help="Cursor API key（也可用环境变量 CURSOR_API_KEY / API_KEYS / API_KEYS_FILE）",
    )
    parser.add_argument(
        "--skip-login",
        action="store_true",
        help="不自动 agent login（未传 API key 且未登录时报错退出）",
    )
    args = parser.parse_args()

    ios_dir = Path(args.project_root).resolve()
    if not ios_dir.is_dir():
        raise SystemExit(f"工程目录不存在: {ios_dir}")

    if ensure_unit_test_support(ios_dir) is None:
        return 0

    git_root = _git_root(ios_dir)
    base_ref = effective_base_branch(args)
    try:
        if base_ref:
            snapshot_core_temp_from_branch(
                git_root, ios_dir, base_ref, dry_run=args.dry_run
            )

        log_dir = Path(args.log_dir).resolve()
        log_dir.mkdir(parents=True, exist_ok=True)

        key_pool: ApiKeyPool | None = None

        if args.phase == "all":
            return run_full_pipeline(args)

        if args.phase in ("agent", "fix"):
            key_pool = setup_agent_auth(args)

        plan: TestPlan | None = None
        if args.phase in ("plan", "scaffold", "agent", "run", "fix"):
            plan = phase_plan(args)

        if args.phase == "plan":
            return 0

        if args.phase == "scaffold":
            print("\n==> scaffold RunnerTests")
            suites = plan.suites if plan else list(SUITE_CATALOG)  # type: ignore[union-attr]
            scaffold_tests(ios_dir, suites, force=args.force_scaffold)
            return 0

        plan_path = log_dir / "TEST_PLAN.md"

        if args.phase == "agent":
            api_issues = verify_test_api_refs(ios_dir)
            print_api_ref_check(ios_dir)
            prompt = build_adjust_agent_prompt(ios_dir, api_issues)
            rc = run_agent(
                git_root,
                prompt,
                log_dir / "agent-adjust.log",
                "adjust-api-refs",
                dry_run=args.dry_run,
                model=args.model,
                timeout_secs=args.agent_timeout,
                key_pool=key_pool,
            )
            return 0 if rc == 0 else 1

        if args.phase == "run":
            api_issues = print_api_ref_check(ios_dir)
            build = run_xcodebuild_build_for_testing(
                ios_dir,
                log_dir / "xcodebuild-build.log",
                dry_run=args.dry_run,
                simulator_name=args.simulator,
            )
            print(f"\n{build.summary_line()}")
            if not build.succeeded:
                return build.exit_code or 1
            report = run_xcodebuild_tests(
                ios_dir,
                log_dir / "xcodebuild-test.log",
                dry_run=args.dry_run,
                simulator_name=args.simulator,
            )
            write_test_report(report, log_dir, tag="manual")
            print(f"\n{report.summary_line()}")
            if not report.succeeded:
                write_post_refactor_notes(
                    ios_dir,
                    reports=[report],
                    fixed_issues=[],
                    unresolved_issues=[f"{c.suite}.{c.method}" for c in report.failed_cases],
                    fix_timed_out=False,
                )
            return 0 if report.succeeded else 1

        if args.phase == "fix":
            log_file = log_dir / "xcodebuild-test.log"
            if not log_file.is_file():
                print(f"FAIL: 无上次测试日志 {log_file}，请先 --phase run")
                return 1
            text = log_file.read_text(encoding="utf-8", errors="replace")
            initial = parse_test_log(text, log_file)
            if initial.succeeded:
                print("上次测试已通过，无需修复")
                return 0
            rc, _, fixed, unresolved = run_fix_loop(
                ios_dir,
                git_root,
                log_dir,
                initial,
                api_issues=verify_test_api_refs(ios_dir),
                dry_run=args.dry_run,
                model=args.model,
                fix_timeout_secs=args.fix_timeout,
                key_pool=key_pool,
                args=args,
            )
            return rc

        return 0
    finally:
        if base_ref:
            remove_core_temp(ios_dir, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
