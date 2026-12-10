#!/usr/bin/env python3
"""按方法名聚合多版实现，附骨架相似度注释（original + r17…r27）。"""

from __future__ import annotations

import argparse
import itertools
import re
import statistics
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

import importlib.util

_gmc_path = Path(__file__).with_name("group-methods-compare.py")
_spec = importlib.util.spec_from_file_location("group_methods_compare", _gmc_path)
_gmc = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(_gmc)

_version_sort_key = _gmc._version_sort_key
run_label = _gmc.run_label

from skill_validate import _extract_ko_method_bodies, _method_skeleton  # noqa: E402


def extract_methods(text: str) -> dict[str, str]:
    return {name: body for name, (_, body) in _extract_ko_method_bodies(text).items()}


def _skeleton_sim(a: str, b: str) -> float:
    sa, sb = _method_skeleton(a), _method_skeleton(b)
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return SequenceMatcher(None, sa, sb).ratio()


def _method_stats(
    name: str,
    runs: list[tuple[str, dict[str, str]]],
    *,
    present: int,
    total_runs: int,
    sim_threshold: float,
) -> list[str]:
    labels = [label for label, methods in runs if name in methods]
    bodies = {label: methods[name] for label, methods in runs if name in methods}

    run_only = [(l, b) for l, b in bodies.items() if l != "original"]
    sims: list[float] = []
    pairs_high: list[tuple[str, str, float]] = []
    for (la, ba), (lb, bb) in itertools.combinations(run_only, 2):
        s = _skeleton_sim(ba, bb)
        sims.append(s)
        if s >= sim_threshold:
            pairs_high.append((la, lb, s))

    max_sim = max(sims) if sims else 0.0
    mean_sim = statistics.mean(sims) if sims else 0.0

    vs_base = None
    if "original" in bodies and run_only:
        vs_list = [_skeleton_sim(bodies["original"], b) for _, b in run_only]
        vs_base = 1.0 - max(vs_list)

    lines = [
        f"// {'=' * 72}",
        f"// {name}  ({present}/{total_runs} runs + original)",
        f"// 骨架相似度: max={max_sim:.3f}  mean={mean_sim:.3f}"
        + (f"  vs-base差异度={vs_base:.3f}" if vs_base is not None else ""),
    ]
    if pairs_high:
        pairs_high.sort(key=lambda x: -x[2])
        pair_txt = ", ".join(f"{a}↔{b} {s:.2f}" for a, b, s in pairs_high[:8])
        lines.append(f"// 高相似对(≥{sim_threshold:.2f}): {pair_txt}")
    lines.append(f"// {'=' * 72}")
    lines.append("")
    return lines


def main() -> int:
    p = argparse.ArgumentParser(description="按方法名对比并附相似度注释")
    p.add_argument("files", nargs="+", type=Path, help="r17.swift r18.swift …")
    p.add_argument("--baseline", type=Path, required=True, help="original.swift")
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--combined", type=Path, required=True)
    p.add_argument("--stem", type=str, default="Ko")
    p.add_argument(
        "--only-common",
        action="store_true",
        help="仅输出所有 run 都有的方法",
    )
    p.add_argument(
        "--sim-threshold",
        type=float,
        default=0.70,
        help="在节头列出骨架相似度 ≥ 此值的两两对（默认 0.70）",
    )
    args = p.parse_args()

    files = sorted(args.files, key=_version_sort_key)
    run_entries: list[tuple[str, dict[str, str]]] = []
    for f in files:
        run_entries.append((run_label(f.stem), extract_methods(f.read_text(encoding="utf-8"))))

    runs: list[tuple[str, dict[str, str]]] = [
        ("original", extract_methods(args.baseline.read_text(encoding="utf-8")))
    ]
    runs.extend(run_entries)

    all_names = sorted(set().union(*(m for _, m in run_entries)))
    run_counts = Counter()
    for _, methods in run_entries:
        run_counts.update(methods.keys())

    if args.only_common:
        all_names = [n for n in all_names if run_counts[n] == len(run_entries)]

    args.out_dir.mkdir(parents=True, exist_ok=True)

    run_labels = ", ".join(label for label, _ in run_entries)
    combined: list[str] = [
        f"// {args.stem} 同名方法横向对比（含骨架相似度）",
        f"// 顺序: original → {run_labels}",
        f"// 方法数: {len(all_names)}",
        f"// 骨架归一化: skill_validate._method_skeleton",
        "",
    ]

    index_lines = [
        "# 同名方法对比索引（含相似度）",
        "",
        f"顺序: **original** → {run_labels}",
        "",
        "| 方法 | 出现 | maxXsim | vs-base | 单文件 |",
        "|------|------|---------|---------|--------|",
    ]

    for name in all_names:
        present = run_counts[name]
        header = _method_stats(
            name,
            runs,
            present=present,
            total_runs=len(run_entries),
            sim_threshold=args.sim_threshold,
        )
        body_lines = []
        for label, methods in runs:
            body_lines.append(f"// ---------- {label} ----------")
            body = methods.get(name)
            if body:
                body_lines.append(body)
            else:
                body_lines.append("// (本版本无此方法)")
            body_lines.append("")

        block = "\n".join(header + body_lines)
        (args.out_dir / f"{name}.swift").write_text(block, encoding="utf-8")
        combined.extend(header + body_lines)

        # parse max from header for index
        max_line = next(l for l in header if "max=" in l)
        m_max = re.search(r"max=([\d.]+)", max_line)
        m_vs = re.search(r"vs-base差异度=([\d.]+)", max_line)
        max_s = m_max.group(1) if m_max else "—"
        vs_s = m_vs.group(1) if m_vs else "—"
        index_lines.append(
            f"| `{name}` | {present}/{len(run_entries)} | {max_s} | {vs_s} | "
            f"[{name}.swift]({name}.swift) |"
        )

    args.combined.write_text("\n".join(combined), encoding="utf-8")
    (args.out_dir / "INDEX.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")

    print(f"方法数: {len(all_names)}")
    print(f"汇总: {args.combined}")
    print(f"逐方法: {args.out_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
