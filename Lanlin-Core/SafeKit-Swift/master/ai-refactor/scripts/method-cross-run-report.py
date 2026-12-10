#!/usr/bin/env python3
"""同名方法跨 run 差异性报告（基于 skill_validate 骨架归一化）。"""

from __future__ import annotations

import argparse
import itertools
import re
import statistics
import sys
from difflib import SequenceMatcher
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

from skill_validate import _extract_ko_method_bodies, _method_skeleton  # noqa: E402


def _load_methods(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    return {name: body for name, (_, body) in _extract_ko_method_bodies(text).items()}


def _version_sort_key(path: Path) -> tuple[int, int | str]:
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


def _run_label(stem: str) -> str:
    if stem.endswith("_original") or stem == "original":
        return "original"
    if "_run" in stem:
        return "run" + stem.rsplit("_run", 1)[-1]
    return stem


def _pairwise_skeleton_sims(bodies: list[str]) -> list[float]:
    skels = [_method_skeleton(b) for b in bodies]
    out: list[float] = []
    for i, j in itertools.combinations(range(len(skels)), 2):
        if not skels[i] and not skels[j]:
            out.append(1.0)
        elif not skels[i] or not skels[j]:
            out.append(0.0)
        else:
            out.append(SequenceMatcher(None, skels[i], skels[j]).ratio())
    return out


def _grade(max_sim: float) -> str:
    if max_sim >= 0.99:
        return "收敛"
    if max_sim >= 0.95:
        return "高风险"
    if max_sim >= 0.85:
        return "中"
    return "好"


def main() -> int:
    p = argparse.ArgumentParser(description="同名方法跨 run 差异性报告")
    p.add_argument("files", nargs="+", type=Path, help="*_run*.swift")
    p.add_argument("--baseline", type=Path, default=None)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--stem", type=str, default="Ko")
    args = p.parse_args()

    run_files = sorted(args.files, key=_version_sort_key)
    labels = [_run_label(f.stem) for f in run_files]
    run_methods = [_load_methods(f) for f in run_files]

    baseline_methods: dict[str, str] = {}
    if args.baseline and args.baseline.is_file():
        baseline_methods = _load_methods(args.baseline)

    all_names = sorted(set().union(*run_methods))
    rows: list[dict] = []

    for name in all_names:
        bodies = [m[name] for m in run_methods if name in m]
        present = len(bodies)
        sims = _pairwise_skeleton_sims(bodies) if len(bodies) >= 2 else []
        max_sim = max(sims) if sims else 0.0
        mean_sim = statistics.mean(sims) if sims else 0.0
        identical_pairs = sum(1 for s in sims if s >= 0.99)
        vs_base = None
        if name in baseline_methods and bodies:
            base_skel = _method_skeleton(baseline_methods[name])
            vs_list = [
                SequenceMatcher(None, base_skel, _method_skeleton(b)).ratio()
                for b in bodies
            ]
            vs_base = 1.0 - max(vs_list) if vs_list else None
        rows.append(
            {
                "name": name,
                "present": present,
                "max_sim": max_sim,
                "mean_sim": mean_sim,
                "identical_pairs": identical_pairs,
                "vs_base_diff": vs_base,
                "grade": _grade(max_sim) if present >= 2 else "—",
            }
        )

    converged = [r for r in rows if r["grade"] == "收敛"]
    high_risk = [r for r in rows if r["grade"] == "高风险"]
    good = [r for r in rows if r["grade"] == "好"]

    lines = [
        f"# {args.stem} 同名方法跨 run 差异性",
        "",
        f"- Run 文件: {len(run_files)}（{', '.join(labels)}）",
        f"- 方法名合计: {len(all_names)}",
        f"- 骨架归一化: skill_validate `_method_skeleton`（含 guard↔if、switch↔if-chain）",
        "",
        "## 总评",
        "",
        f"| 等级 | 方法数 | 说明 |",
        f"|------|--------|------|",
        f"| 好（max<0.85） | {len(good)} | 跨 run 差异明显 |",
        f"| 中（0.85–0.95） | {len([r for r in rows if r['grade']=='中'])} | 部分趋同 |",
        f"| 高风险（0.95–0.99） | {len(high_risk)} | 极易收敛 |",
        f"| 收敛（≥0.99） | {len(converged)} | 跨 run 几乎相同 |",
        "",
        "## 逐方法",
        "",
        "| 方法 | 出现 | maxXsim | meanXsim | 相同对 | vs基线差异度 | 等级 |",
        "|------|------|---------|----------|--------|--------------|------|",
    ]

    for r in sorted(rows, key=lambda x: (-x["max_sim"], x["name"])):
        vs = f"{r['vs_base_diff']:.2f}" if r["vs_base_diff"] is not None else "—"
        lines.append(
            f"| `{r['name']}` | {r['present']}/{len(run_files)} | "
            f"{r['max_sim']:.2f} | {r['mean_sim']:.2f} | {r['identical_pairs']} | {vs} | {r['grade']} |"
        )

    if converged:
        lines.extend(["", "## 收敛方法（优先优化 skill）", ""])
        for r in sorted(converged, key=lambda x: -x["max_sim"]):
            lines.append(f"- `{r['name']}` maxXsim={r['max_sim']:.2f}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"报告: {args.out}")
    print(f"收敛 {len(converged)}/{len(all_names)}  好 {len(good)}/{len(all_names)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
