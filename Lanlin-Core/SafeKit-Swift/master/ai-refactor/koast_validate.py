#!/usr/bin/env python3
"""KoAst 友好静态检查（ai-refactor 交付门禁，不修改 script-micro-refactor）。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class KoAstViolation:
    rule: str
    line: int
    excerpt: str
    message: str


# (rule_id, pattern, message) — 针对 script-micro-refactor 流水线已知风险
_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "sdk_ko_adjustLaunch",
        re.compile(r"\bfunc\s+ko_adjustLaunch\b"),
        "禁止新增 ko_adjustLaunch：Adjust 启动逻辑须保留在 ko_adjustInit 内局部闭包，"
        "ATT completion 须 launch()",
    ),
    (
        "sdk_ko_registerAnalyticsFb",
        re.compile(r"\bfunc\s+ko_registerAnalyticsFb\b"),
        "禁止把 ko_registerAnalytics 内 FB 初始化抽成无参 void 子方法 ko_registerAnalyticsFb"
        "（void-merge 会合并；须保留在同方法内 inline）",
    ),
    (
        "tuple_return",
        re.compile(r"\bfunc\s+ko_\w+[^{]*->\s*\([^)]*,"),
        "禁止 ko_* 元组返回（return-wrap 用 .0 解包）；拆为多个单值 ko_* 方法",
    ),
    (
        "named_tuple_return",
        re.compile(r"\bfunc\s+ko_\w+[^{]*->\s*\([^)]*:"),
        "禁止 ko_* 命名字段元组返回；拆为多个单值 ko_* 方法",
    ),
    (
        "inout_param",
        re.compile(r"\bfunc\s+ko_\w+\([^)]*(?:\binout\s+\[|\w+\s*:\s*inout\s)"),
        "禁止 ko_* 使用 inout 参数（params/regroup 跳过）；用局部副本 return 或 ko_set",
    ),
    (
        "string_interpolation",
        re.compile(r"\\\([^)]+\)"),
        "禁止字符串插值 \\(...\\)；用 + / joined / String(format:)",
    ),
    (
        "method_ref_array",
        re.compile(r"\[\s*self\.ko_\w+\s*,"),
        "禁止方法引用数组；用 append { self.ko_x() } 任务队列",
    ),
]

# ko_registerAnalytics 内连续无参 void 调用（call-chain / void-merge 敏感）
_REGISTER_ANALYTICS_VOID_CHAIN = re.compile(
    r"func\s+ko_registerAnalytics\s*\(\)\s*\{([^}]*)\}",
    re.DOTALL,
)
_VOID_KO_CALL = re.compile(r"\bko_(?!objc_)\w+\(\s*\)")


def scan_source(source: str, filename: str = "") -> list[KoAstViolation]:
    violations: list[KoAstViolation] = []
    lines = source.splitlines()

    for rule_id, pattern, message in _RULES:
        for match in pattern.finditer(source):
            line = source[: match.start()].count("\n") + 1
            excerpt = lines[line - 1].strip() if 0 < line <= len(lines) else match.group(0)[:80]
            if rule_id == "inout_param" and "(inout" in excerpt and "-> Void" in excerpt:
                continue
            violations.append(KoAstViolation(rule_id, line, excerpt, message))

    for match in _REGISTER_ANALYTICS_VOID_CHAIN.finditer(source):
        body = match.group(1)
        calls = _VOID_KO_CALL.findall(body)
        if len(calls) >= 2:
            line = source[: match.start()].count("\n") + 1
            violations.append(
                KoAstViolation(
                    "sdk_register_void_chain",
                    line,
                    "func ko_registerAnalytics()",
                    "ko_registerAnalytics 内禁止连续 ≥2 个无参 void ko_*()；"
                    "FB 块须 inline，Adjust 调用须带参 ko_adjustInit(appToken:)",
                )
            )

    if "func ko_adjustInit" in source and "requestTrackingAuthorization" in source:
        if "ko_adjustLaunch" in source and re.search(
            r"requestTrackingAuthorization\s*\{[^}]*ko_adjustLaunch", source, re.DOTALL
        ):
            line = next(
                (i + 1 for i, ln in enumerate(lines) if "requestTrackingAuthorization" in ln),
                1,
            )
            violations.append(
                KoAstViolation(
                    "sdk_att_launch_routing",
                    line,
                    lines[line - 1].strip() if line <= len(lines) else "",
                    "ATT completion 须调用局部 launch()，禁止路由到 ko_adjustLaunch 方法",
                )
            )

    violations.extend(_check_manual_control_flow(source, lines))
    violations.extend(_check_closure_self(source, lines))

    return violations


_CF_CARRIER_NAMES = (
    "route",
    "flag",
    "phase",
    "stage",
    "lane",
    "gate",
    "tick",
    "kind",
    "slot",
)


def _check_manual_control_flow(
    source: str, lines: list[str]
) -> list[KoAstViolation]:
    """禁止 ai-refactor 手写 control-flow pass 负责的 dispatch 形态。"""
    out: list[KoAstViolation] = []
    for name in _CF_CARRIER_NAMES:
        declare = re.search(rf"\bvar\s+{name}\s*=", source)
        if not declare:
            continue
        assigns = re.search(rf"\b{name}\s*=\s*\d+", source)
        dispatch = re.search(
            rf"\b(?:if|switch)\s+{name}\b|\b{name}\s*==",
            source,
        )
        if assigns and dispatch:
            line = source[: declare.start()].count("\n") + 1
            excerpt = lines[line - 1].strip() if 0 < line <= len(lines) else f"var {name} = …"
            out.append(
                KoAstViolation(
                    "manual_control_flow",
                    line,
                    excerpt,
                    f"禁止人工 control-flow（var {name} + 赋值 + if/switch dispatch）；"
                    "保持自然分支，交给 script-micro-refactor control-flow pass",
                )
            )

    if re.search(r"\bvar\s+(?:flags|bits|mask)\s*=\s*0\b", source):
        if re.search(r"\|\s*=", source) and re.search(r"\b(?:flags|bits|mask)\s*&", source):
            line = next(
                (
                    i + 1
                    for i, ln in enumerate(lines)
                    if re.search(r"\bvar\s+(?:flags|bits|mask)\s*=\s*0\b", ln)
                ),
                1,
            )
            out.append(
                KoAstViolation(
                    "manual_control_flow_bitmask",
                    line,
                    lines[line - 1].strip() if line <= len(lines) else "var flags = 0",
                    "禁止人工位标志分支编码（flags |= + & dispatch）；交给 control-flow pass",
                )
            )

    return out


def _extract_brace_body(source: str, open_brace: int) -> tuple[str, int] | None:
    depth = 0
    i = open_brace
    while i < len(source):
        ch = source[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[open_brace + 1 : i], i
        i += 1
    return None


def _check_closure_self(source: str, lines: list[str]) -> list[KoAstViolation]:
    """闭包体内调用 ko_* 须显式 self.（class extension 编译要求）。"""
    from closure_self_util import BARE_KO_CALL, iter_closure_regions

    out: list[KoAstViolation] = []
    for brace, body, _ in iter_closure_regions(source):
        for km in BARE_KO_CALL.finditer(body):
            pos = brace + 1 + km.start()
            line = source[:pos].count("\n") + 1
            excerpt = lines[line - 1].strip() if 0 < line <= len(lines) else km.group(0)
            out.append(
                KoAstViolation(
                    "closure_missing_self",
                    line,
                    excerpt,
                    "闭包内调用 ko_* 须写 self.ko_*()（append/IIFE/字典闭包/DispatchQueue 等）",
                )
            )
    return out


def scan_file(path: Path) -> list[KoAstViolation]:
    if not path.is_file():
        return []
    return scan_source(path.read_text(encoding="utf-8"), path.name)


def format_report(violations: list[KoAstViolation], filename: str) -> str:
    if not violations:
        return ""
    rows = [f"  [{v.rule}] L{v.line}: {v.message}\n    {v.excerpt}" for v in violations]
    return f"{filename}:\n" + "\n".join(rows)


def _cli() -> int:
    import argparse
    import os
    import sys

    parser = argparse.ArgumentParser(description="KoAst 友好静态检查（ai-refactor 门禁）")
    parser.add_argument("-p", "--project-root", type=Path, help="iOS 工程目录（含 Runner/）")
    parser.add_argument("files", nargs="*", help="Core 下 Swift 文件名，默认扫描全部 refactor 文件")
    args = parser.parse_args()

    root = args.project_root
    if root is None:
        raw = os.environ.get("KO_AST_PROJECT_ROOT", "").strip()
        root = Path(raw).expanduser() if raw else None
    if root is None:
        print("请指定 -p /path/to/ios/", file=sys.stderr)
        return 2

    core = root / "Runner" / "src" / "Core"
    if args.files:
        paths = [core / name for name in args.files]
    else:
        paths = sorted(core.glob("Ko*.swift"))
        paths = [p for p in paths if not p.name.startswith("KoR")]

    failed = 0
    for path in paths:
        hits = scan_file(path)
        if not hits:
            continue
        failed += 1
        print(format_report(hits, path.name))
        print()

    if failed:
        print(f"FAIL: {failed} 个文件有 KoAst 违规")
        return 1
    print("OK: 无 KoAst 违规")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
