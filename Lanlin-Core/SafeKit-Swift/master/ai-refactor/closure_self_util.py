#!/usr/bin/env python3
"""闭包内 ko_* 须 self. — koast_validate 与 compliance_autofix 共享。"""

from __future__ import annotations

import re

BARE_KO_CALL = re.compile(r"(?<!self\.)(?<!\.)ko_(?!objc_)\w+\s*\(")

# 闭包入口启发式（含字典值 `"key": {`、闭包数组 `[ { }, … ]`）
CLOSURE_OPENERS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\.append\s*\{"),
    re.compile(r"defer\s*\{"),
    re.compile(r"DispatchQueue\.[^{]+\{"),
    re.compile(r"=\s*\{"),
    re.compile(r":\s*\{"),
    re.compile(r",\s*\{"),
    re.compile(r"\[\s*\{"),
    re.compile(r"forEach\s*\{"),
    re.compile(r"requestTrackingAuthorization\s*\{"),
    re.compile(r"\.async\s*\{"),
    re.compile(r"\?\?\s*\{"),
)


def extract_brace_body(source: str, open_brace: int) -> tuple[str, int] | None:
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


def iter_closure_regions(source: str) -> list[tuple[int, str, int]]:
    """(open_brace_index, body, close_brace_index) — 每个闭包 `{` 只计一次。"""
    regions: list[tuple[int, str, int]] = []
    seen: set[int] = set()
    for opener in CLOSURE_OPENERS:
        for m in opener.finditer(source):
            brace = source.find("{", m.start())
            if brace < 0 or brace in seen:
                continue
            seen.add(brace)
            extracted = extract_brace_body(source, brace)
            if not extracted:
                continue
            body, close_idx = extracted
            regions.append((brace, body, close_idx))
    return regions


def fix_bare_ko_calls_in_text(text: str) -> tuple[str, int]:
    count = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return f"self.{match.group(0)}"

    return BARE_KO_CALL.sub(repl, text), count


def fix_closure_missing_self(source: str) -> tuple[str, int]:
    """闭包体内裸 `ko_*()` → `self.ko_*()`。"""
    patches: list[tuple[int, int, str, int]] = []
    for brace, body, close_idx in iter_closure_regions(source):
        new_body, n = fix_bare_ko_calls_in_text(body)
        if n > 0:
            patches.append((brace + 1, close_idx, new_body, n))

    if not patches:
        return source, 0

    total = 0
    out = source
    for start, end, new_body, n in sorted(patches, key=lambda item: item[0], reverse=True):
        out = out[:start] + new_body + out[end:]
        total += n
    return out, total
