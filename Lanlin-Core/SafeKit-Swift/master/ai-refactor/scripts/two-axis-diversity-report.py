#!/usr/bin/env python3
"""两轴多样性：方法层级 vs 方法内部实现。"""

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

from skill_validate import _extract_ko_method_bodies, _ko_method_names, _method_skeleton  # noqa: E402


def _version_sort_key(path: Path) -> tuple[int, int | str]:
    stem = path.stem
    if stem == "original":
        return (0, 0)
    m = re.match(r"^r(\d+)$", stem)
    if m:
        return (1, int(m.group(1)))
    return (2, stem)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    u = a | b
    if not u:
        return 1.0
    return len(a & b) / len(u)


def _pairwise(values: list[float]) -> list[float]:
    if len(values) < 2:
        return []
    return list(values)


def _mean_pairwise_sims(items: list[str], sim_fn) -> float:
    if len(items) < 2:
        return 0.0
    sims = []
    for i, j in itertools.combinations(range(len(items)), 2):
        sims.append(sim_fn(items[i], items[j]))
    return statistics.mean(sims) if sims else 0.0


def analyze_file(snap_dir: Path, stem: str) -> dict:
    runs = sorted(snap_dir.glob("r*.swift"), key=_version_sort_key)
    original = snap_dir / "original.swift"
    if not original.is_file() or not runs:
        return {}

    labels = ["original"] + [p.stem for p in runs]
    texts = [original.read_text(encoding="utf-8")] + [p.read_text(encoding="utf-8") for p in runs]
    name_sets = [_ko_method_names(t) for t in texts]
    body_maps = [
        {n: body for n, (_, body) in _extract_ko_method_bodies(t).items()} for t in texts
    ]

    orig_names = name_sets[0]
    run_name_sets = name_sets[1:]
    run_labels = labels[1:]

    # ── 轴1：方法层级 ──
    counts = [len(s) for s in run_name_sets]
    union_run = set().union(*run_name_sets)
    inter_run = set.intersection(*run_name_sets) if run_name_sets else set()
    union_all = set().union(*name_sets)
    inter_all = set.intersection(*name_sets) if name_sets else set()

    jaccard_pairs = []
    for i, j in itertools.combinations(range(len(run_name_sets)), 2):
        jaccard_pairs.append(_jaccard(run_name_sets[i], run_name_sets[j]))

    # 相对 original 的方法增删（各 run 平均）
    added_vs_orig = [len(s - orig_names) for s in run_name_sets]
    removed_vs_orig = [len(orig_names - s) for s in run_name_sets]
    only_one_run = sum(
        1
        for name in union_run
        if sum(1 for s in run_name_sets if name in s) == 1
    )

    layer_score = 1.0 - (statistics.mean(jaccard_pairs) if jaccard_pairs else 0.0)

    # ── 轴2：方法内部实现（仅 run 间，不含 original）──
    common_15 = inter_run
    impl_rows = []
    for name in sorted(common_15):
        bodies = [body_maps[i + 1][name] for i in range(len(runs)) if name in body_maps[i + 1]]
        if len(bodies) < 2:
            continue
        skels = [_method_skeleton(b) for b in bodies]
        sims = []
        for i, j in itertools.combinations(range(len(skels)), 2):
            if not skels[i] and not skels[j]:
                sims.append(1.0)
            elif not skels[i] or not skels[j]:
                sims.append(0.0)
            else:
                sims.append(SequenceMatcher(None, skels[i], skels[j]).ratio())
        max_sim = max(sims) if sims else 0.0
        mean_sim = statistics.mean(sims) if sims else 0.0
        impl_diff = 1.0 - mean_sim
        orig_skel = _method_skeleton(body_maps[0].get(name, ""))
        vs_orig = 0.0
        if orig_skel and skels:
            vs_orig = statistics.mean(
                SequenceMatcher(None, orig_skel, s).ratio() for s in skels if s
            )
        impl_rows.append(
            {
                "name": name,
                "present": len(bodies),
                "max_sim": max_sim,
                "mean_sim": mean_sim,
                "impl_diff": impl_diff,
                "vs_orig_sim": vs_orig,
                "vs_orig_diff": 1.0 - vs_orig,
            }
        )

    impl_mean_sims = [r["mean_sim"] for r in impl_rows]
    impl_diffs = [r["impl_diff"] for r in impl_rows]
    vs_orig_diffs = [r["vs_orig_diff"] for r in impl_rows]

    # 全 union 方法：有则比内部实现（出现≥2 版本）
    all_impl_rows = []
    for name in sorted(union_run):
        bodies = [body_maps[i + 1][name] for i in range(len(runs)) if name in body_maps[i + 1]]
        if len(bodies) < 2:
            continue
        skels = [_method_skeleton(b) for b in bodies]
        sims = [
            SequenceMatcher(None, skels[i], skels[j]).ratio()
            for i, j in itertools.combinations(range(len(skels)), 2)
            if skels[i] and skels[j]
        ]
        if not sims:
            continue
        all_impl_rows.append(1.0 - statistics.mean(sims))

    return {
        "stem": stem,
        "run_count": len(runs),
        "layer": {
            "method_count_min": min(counts),
            "method_count_max": max(counts),
            "method_count_avg": statistics.mean(counts),
            "method_count_stdev": statistics.pstdev(counts) if len(counts) > 1 else 0.0,
            "original_count": len(orig_names),
            "union_run": len(union_run),
            "inter_run_15": len(inter_run),
            "union_all": len(union_all),
            "inter_all": len(inter_all),
            "jaccard_avg": statistics.mean(jaccard_pairs) if jaccard_pairs else 0.0,
            "jaccard_min": min(jaccard_pairs) if jaccard_pairs else 0.0,
            "jaccard_max": max(jaccard_pairs) if jaccard_pairs else 0.0,
            "layer_diff_score": layer_score,
            "added_vs_orig_avg": statistics.mean(added_vs_orig),
            "removed_vs_orig_avg": statistics.mean(removed_vs_orig),
            "only_in_one_run": only_one_run,
            "exclusive_ratio": only_one_run / len(union_run) if union_run else 0.0,
        },
        "impl": {
            "common_15_count": len(common_15),
            "impl_rows": impl_rows,
            "common_mean_sim_avg": statistics.mean(impl_mean_sims) if impl_mean_sims else 0.0,
            "common_impl_diff_avg": statistics.mean(impl_diffs) if impl_diffs else 0.0,
            "common_vs_orig_diff_avg": statistics.mean(vs_orig_diffs) if vs_orig_diffs else 0.0,
            "all_named_impl_diff_avg": statistics.mean(all_impl_rows) if all_impl_rows else 0.0,
            "converged_common": sum(1 for r in impl_rows if r["max_sim"] >= 0.99),
            "diverse_common": sum(1 for r in impl_rows if r["max_sim"] < 0.85),
        },
    }


def _grade_diff(score: float) -> str:
    if score >= 0.45:
        return "高"
    if score >= 0.30:
        return "中"
    if score >= 0.15:
        return "低"
    return "极低"


def render_markdown(results: list[dict]) -> str:
    lines = [
        "# r2–r16 两轴多样性分析",
        "",
        "## 维度定义",
        "",
        "| 维度 | 度量 | 差异度 = |",
        "|------|------|----------|",
        "| **方法层级** | 各版本 `ko_*` 方法**集合**（有无、拆分/合并、数量） | `1 − avg(Jaccard方法名集)` |",
        "| **方法内部实现** | 同名方法**方法体骨架**（skill_validate 归一化） | `1 − avg(同方法跨版本骨架相似度)` |",
        "",
        "层级高 + 内部低 → 拆名不拆结构；层级低 + 内部低 → 整体趋同。",
        "",
        "## 总览",
        "",
        "| 文件 | 层级差异度 | 内部差异度(15/15) | vs原版差异度 | 方法数范围 | 共有15/15 | 独有方法 |",
        "|------|------------|-------------------|--------------|------------|-----------|----------|",
    ]

    for r in results:
        L = r["layer"]
        I = r["impl"]
        lines.append(
            f"| `{r['stem']}` | **{_grade_diff(L['layer_diff_score'])}** {L['layer_diff_score']:.2f} | "
            f"**{_grade_diff(I['common_impl_diff_avg'])}** {I['common_impl_diff_avg']:.2f} | "
            f"{I['common_vs_orig_diff_avg']:.2f} | "
            f"{L['method_count_min']:.0f}–{L['method_count_max']:.0f} | "
            f"{L['inter_run_15']} | {L['only_in_one_run']} |"
        )

    lines.extend(["", "## 分文件详情", ""])

    for r in results:
        L, I = r["layer"], r["impl"]
        lines.extend(
            [
                f"### {r['stem']}",
                "",
                "**方法层级**",
                f"- Jaccard(方法名集): avg={L['jaccard_avg']:.2f} min={L['jaccard_min']:.2f} max={L['jaccard_max']:.2f} → 差异度 **{L['layer_diff_score']:.2f}**",
                f"- 方法数: original={L['original_count']}, runs {L['method_count_min']:.0f}–{L['method_count_max']:.0f} (σ={L['method_count_stdev']:.1f})",
                f"- union={L['union_run']} intersection(15/15)={L['inter_run_15']} 仅1个版本出现={L['only_in_one_run']} ({100*L['exclusive_ratio']:.0f}%)",
                f"- vs original 平均新增/删除: +{L['added_vs_orig_avg']:.1f} / −{L['removed_vs_orig_avg']:.1f}",
                "",
                "**方法内部实现（15/15 共有方法）**",
                f"- 平均骨架相似度={I['common_mean_sim_avg']:.2f} → 差异度 **{I['common_impl_diff_avg']:.2f}**",
                f"- vs original 差异度={I['common_vs_orig_diff_avg']:.2f}",
                f"- 收敛(max≥0.99)={I['converged_common']} 多样(max<0.85)={I['diverse_common']} / {I['common_15_count']}",
                "",
            ]
        )
        # top/bottom internal diversity
        rows = sorted(I["impl_rows"], key=lambda x: x["impl_diff"], reverse=True)
        if rows:
            lines.append("| 内部差异度高 (15/15) | impl_diff | vs_orig_diff |")
            lines.append("|----------------------|-----------|--------------|")
            for row in rows[:5]:
                lines.append(
                    f"| `{row['name']}` | {row['impl_diff']:.2f} | {row['vs_orig_diff']:.2f} |"
                )
            lines.append("")
            lines.append("| 内部差异度低 (15/15) | impl_diff | mean_sim |")
            lines.append("|----------------------|-----------|----------|")
            for row in sorted(I["impl_rows"], key=lambda x: x["impl_diff"])[:5]:
                lines.append(
                    f"| `{row['name']}` | {row['impl_diff']:.2f} | {row['mean_sim']:.2f} |"
                )
            lines.append("")

    # cross-file summary
    layer_scores = [r["layer"]["layer_diff_score"] for r in results]
    impl_scores = [r["impl"]["common_impl_diff_avg"] for r in results]
    lines.extend(
        [
            "## 横向解读",
            "",
            f"- 方法层级差异度：avg={statistics.mean(layer_scores):.2f}（高=各版本方法集合差别大）",
            f"- 内部实现差异度(15/15)：avg={statistics.mean(impl_scores):.2f}（高=同名方法体差别大）",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--snap-root",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "logs/version-diversity-r2-r16/snapshots",
    )
    p.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "logs/version-diversity-r2-r16/TWO_AXIS_ANALYSIS.md",
    )
    args = p.parse_args()

    results = []
    for snap_dir in sorted(args.snap_root.iterdir()):
        if not snap_dir.is_dir():
            continue
        r = analyze_file(snap_dir, snap_dir.name)
        if r:
            results.append(r)

    results.sort(key=lambda x: x["stem"])
    md = render_markdown(results)
    args.out.write_text(md, encoding="utf-8")
    print(md)
    print(f"\n→ {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
