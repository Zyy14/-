#!/usr/bin/env python3
"""Swift 编译期常见踩坑 — 静态启发式（D1/D2/假 guard）。"""

from __future__ import annotations

import re

from closure_self_util import extract_brace_body, iter_closure_regions
from skill_validate import SkillViolation, _line_text

_GUARD_ELSE = re.compile(r"\bguard\b[^{;]*?\belse\s*\{", re.DOTALL)
_EXIT_IN_GUARD = re.compile(
    r"\b(return|throw|break|continue|fatalError|preconditionFailure|assertionFailure)\b"
)
_INOUT_PARAM = re.compile(r"(\w+)\s*:\s*inout\b")
_ESCAPING_QUEUE = re.compile(
    r"\[\s*\(\s*\(\s*\)\s*->\s*Void\s*\)\s*\]|"
    r"\[\s*\(\s*\([^)]*\)\s*->\s*[^]]+\)\s*\]|"
    r"\[String:\s*\(\s*[^)]*\)\s*->\s*[^]]+\]"
)


def scan_guard_fallthrough(source: str, filename: str = "") -> list[SkillViolation]:
    """guard else 体须 return/throw/break/continue，禁止空 fallthrough。"""
    violations: list[SkillViolation] = []
    lines = source.splitlines()
    for m in _GUARD_ELSE.finditer(source):
        brace = source.find("{", m.end() - 1)
        if brace < 0:
            continue
        extracted = extract_brace_body(source, brace)
        if not extracted:
            continue
        body, _ = extracted
        if _EXIT_IN_GUARD.search(body):
            continue
        line = source[: brace].count("\n") + 1
        violations.append(
            SkillViolation(
                "guard_fallthrough",
                line,
                _line_text(lines, line),
                "guard else 须 return/throw/break/continue，禁止空 fallthrough（改 if let 或 else 内 return）",
            )
        )
    return violations


def _method_body_span(source: str, func_name: str) -> tuple[int, int] | None:
    m = re.search(rf"\bfunc\s+{re.escape(func_name)}\s*\(", source)
    if not m:
        return None
    brace = source.find("{", m.end() - 1)
    if brace < 0:
        return None
    extracted = extract_brace_body(source, brace)
    if not extracted:
        return None
    _, close = extracted
    return brace, close


def _parse_inout_params(source: str, func_name: str) -> list[str]:
    m = re.search(rf"\bfunc\s+{re.escape(func_name)}\s*\(", source)
    if not m:
        return []
    i = m.end()
    depth = 1
    while i < len(source) and depth:
        ch = source[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        i += 1
    params = source[m.end() : i - 1]
    return _INOUT_PARAM.findall(params)


def scan_inout_escaping_capture(source: str, filename: str = "") -> list[SkillViolation]:
    """逃逸队列/路由字典闭包内禁止直接写 inout 形参（须 *Draft 副本）。"""
    violations: list[SkillViolation] = []
    lines = source.splitlines()
    for name in set(re.findall(r"\bfunc\s+(ko_\w+)\s*\(", source)):
        inout_names = _parse_inout_params(source, name)
        if not inout_names:
            continue
        span = _method_body_span(source, name)
        if span is None:
            continue
        body_start, body_end = span
        method_src = source[body_start : body_end + 1]
        if not _ESCAPING_QUEUE.search(method_src):
            continue
        for brace, body, _ in iter_closure_regions(method_src):
            if not body.strip():
                continue
            for param in inout_names:
                if re.search(rf"\b{re.escape(param)}Draft\b", body):
                    continue
                if not re.search(rf"\b{re.escape(param)}\s*\[", body):
                    continue
                abs_brace = body_start + brace
                line = source[: abs_brace].count("\n") + 1
                violations.append(
                    SkillViolation(
                        "inout_escaping_capture",
                        line,
                        _line_text(lines, line),
                        f"方法 {name}：逃逸闭包内直接写 inout `{param}`；"
                        f"须 `var {param}Draft = {param}` → 闭包改 draft → 末 `{param} = {param}Draft`",
                    )
                )
    return violations


def scan_swift_compile_rules(source: str, filename: str = "") -> list[SkillViolation]:
    violations: list[SkillViolation] = []
    violations.extend(scan_guard_fallthrough(source, filename))
    violations.extend(scan_inout_escaping_capture(source, filename))
    return violations
