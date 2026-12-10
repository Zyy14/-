#!/usr/bin/env python3
"""Group same-named ko_ methods from multiple refactor runs into compare files."""

from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path


def extract_methods(text: str) -> dict[str, str]:
    methods: dict[str, str] = {}
    pattern = re.compile(
        r"^\s*func\s+(ko_[A-Za-z0-9_]+)\s*\([^)]*\)\s*(?:->[^{]+)?\{",
        re.M,
    )
    for m in pattern.finditer(text):
        name = m.group(1)
        start = m.start()
        brace = text.find("{", m.end() - 1)
        if brace < 0:
            continue
        depth = 0
        for i in range(brace, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    methods[name] = text[start : i + 1]
                    break
    return methods


def _version_sort_key(path: Path) -> tuple[int, int | str]:
    """original → r2 → r3 … r16（避免 r10 排在 r2 前）。"""
    stem = path.stem
    if stem in ("original",) or stem.endswith("_original"):
        return (0, 0)
    m = re.match(r"^r(\d+)$", stem)
    if m:
        return (1, int(m.group(1)))
    if "_run" in stem:
        suffix = stem.rsplit("_run", 1)[-1]
        if suffix.isdigit():
            return (1, int(suffix))
        return (1, suffix)
    return (2, stem)


def run_label(stem: str) -> str:
    if stem.endswith("_original") or stem == "original":
        return "original"
    if "_run" in stem:
        return "run" + stem.rsplit("_run", 1)[-1]
    return stem


def build_method_block(
    name: str,
    runs: list[tuple[str, dict[str, str]]],
    *,
    run_count: int,
) -> list[str]:
    sections: list[str] = [
        f"// {'=' * 72}",
        f"// {name}  ({run_count} runs + original)",
        f"// {'=' * 72}",
        "",
    ]
    for label, methods in runs:
        sections.append(f"// ---------- {label} ----------")
        body = methods.get(name)
        if body:
            sections.append(body)
        else:
            sections.append("// (本版本无此方法)")
        sections.append("")
    return sections


def main() -> int:
    p = argparse.ArgumentParser(description="按方法名聚合多次重构结果")
    p.add_argument("files", nargs="+", type=Path, help="*_run*.swift")
    p.add_argument(
        "--baseline",
        type=Path,
        default=None,
        help="原版基线（如 KoData_original.swift），置于每节首位",
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=Path("/tmp/refactor-test/compare-by-method"),
    )
    p.add_argument(
        "--combined",
        type=Path,
        default=Path("/tmp/refactor-test/KoData_methods_compare.swift"),
        help="所有方法写入单文件（按方法名分节）",
    )
    p.add_argument(
        "--only-common",
        action="store_true",
        help="仅输出所有 run 文件都出现的方法（仍含 original 段）",
    )
    args = p.parse_args()

    files = sorted(args.files, key=_version_sort_key)
    run_entries: list[tuple[str, dict[str, str]]] = []
    for f in files:
        label = run_label(f.stem)
        run_entries.append((label, extract_methods(f.read_text(encoding="utf-8"))))

    runs: list[tuple[str, dict[str, str]]] = []
    if args.baseline and args.baseline.is_file():
        runs.append(
            ("original", extract_methods(args.baseline.read_text(encoding="utf-8")))
        )
    runs.extend(run_entries)

    all_names = sorted(set().union(*(m for _, m in run_entries)))
    run_counts = Counter()
    for _, methods in run_entries:
        run_counts.update(methods.keys())

    if args.only_common:
        all_names = [n for n in all_names if run_counts[n] == len(run_entries)]

    args.out_dir.mkdir(parents=True, exist_ok=True)

    stem_hint = files[0].stem.split("_run")[0] if files else "Ko"
    baseline_note = (
        f" + original ({args.baseline.name})" if args.baseline else "（无 original）"
    )
    combined: list[str] = [
        f"// {stem_hint} 同名方法横向对比",
        f"// 来源: {', '.join(f.name for f in files)}{baseline_note}",
        f"// 方法数: {len(all_names)}",
        "",
    ]

    index_lines = [
        "# 同名方法对比索引",
        "",
        f"来源 {len(files)} 个 run 文件{baseline_note}，共 {len(all_names)} 个方法名。",
        "",
        "| 方法 | run 出现次数 | original | 单文件 |",
        "|------|--------------|----------|--------|",
    ]

    origin_methods = runs[0][1] if runs and runs[0][0] == "original" else {}

    for name in all_names:
        present = run_counts[name]
        sections = build_method_block(name, runs, run_count=present)
        block = "\n".join(sections)

        per_file = args.out_dir / f"{name}.swift"
        per_file.write_text(block, encoding="utf-8")

        combined.extend(sections)
        in_origin = "✓" if name in origin_methods else "—"
        index_lines.append(
            f"| `{name}` | {present}/{len(run_entries)} | {in_origin} | [{name}.swift]({name}.swift) |"
        )

    args.combined.write_text("\n".join(combined), encoding="utf-8")
    (args.out_dir / "INDEX.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")

    print(f"方法数: {len(all_names)}")
    print(f"单文件汇总: {args.combined}")
    print(f"逐方法文件: {args.out_dir}/ ({len(all_names)} 个 .swift)")
    print(f"索引: {args.out_dir}/INDEX.md")
    if args.baseline:
        print(f"基线: {args.baseline}")
    else:
        print("基线: （未指定 --baseline）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
