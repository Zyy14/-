#!/usr/bin/env python3
"""SKILL / KoAst 门禁可确定性自动修复（无需 agent）。"""

from __future__ import annotations

from pathlib import Path

from closure_self_util import fix_closure_missing_self


def apply_autofix_source(source: str) -> tuple[str, dict[str, int]]:
    stats: dict[str, int] = {}
    updated, n = fix_closure_missing_self(source)
    if n:
        stats["closure_missing_self"] = n
    return updated, stats


def apply_autofix_file(path: Path) -> dict[str, int]:
    if not path.is_file():
        return {}
    original = path.read_text(encoding="utf-8")
    updated, stats = apply_autofix_source(original)
    if stats and updated != original:
        path.write_text(updated, encoding="utf-8")
    return stats


def apply_autofix_files(paths: list[Path]) -> dict[str, dict[str, int]]:
    """返回 {文件名: {rule: count}}，仅含实际改动的文件。"""
    out: dict[str, dict[str, int]] = {}
    for path in paths:
        stats = apply_autofix_file(path)
        if stats:
            out[path.name] = stats
    return out
