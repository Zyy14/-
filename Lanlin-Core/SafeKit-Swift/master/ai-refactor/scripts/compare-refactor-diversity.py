#!/usr/bin/env python3
"""Compare structural diversity across multiple KoData refactor outputs."""

from __future__ import annotations

import argparse
import itertools
import re
import statistics
from difflib import SequenceMatcher
from pathlib import Path


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def skeleton(text: str) -> str:
    text = re.sub(r"//.*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"\b[a-z][a-zA-Z0-9_]*\b", "id", text)
    text = re.sub(r"\s+", "", text)
    return text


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


def line_diff_count(a: str, b: str) -> int:
    la = a.splitlines()
    lb = b.splitlines()
    import difflib

    diff = difflib.unified_diff(la, lb, lineterm="")
    return sum(1 for line in diff if line.startswith(("+", "-")) and not line.startswith(("+++", "---")))


def count_tags(text: str) -> dict[str, int]:
  guards = len(re.findall(r"\bguard\b", text))
  closures = len(re.findall(r"\{[^}]*self\.ko_", text))
  dispatch = len(re.findall(r"DispatchQueue", text))
  return {
      "lines": len(text.splitlines()),
      "methods": len(extract_methods(text)),
      "guard": guards,
      "closure_self": closures,
      "dispatch": dispatch,
  }


def pairwise_skeleton(files: list[Path], texts: list[str]) -> list[tuple[str, str, float]]:
    skels = [skeleton(t) for t in texts]
    out: list[tuple[str, str, float]] = []
    for i, j in itertools.combinations(range(len(files)), 2):
        ratio = SequenceMatcher(None, skels[i], skels[j]).ratio()
        out.append((files[i].name, files[j].name, ratio))
    return out


def common_method_similarity(texts: list[str]) -> list[tuple[str, float]]:
    method_sets = [set(extract_methods(t).keys()) for t in texts]
    common = set.intersection(*method_sets) if method_sets else set()
    if not common:
        return []
    results: list[tuple[str, float]] = []
    for name in sorted(common):
        bodies = [skeleton(extract_methods(t)[name]) for t in texts]
        ratios: list[float] = []
        for i, j in itertools.combinations(range(len(bodies)), 2):
            ratios.append(SequenceMatcher(None, bodies[i], bodies[j]).ratio())
        results.append((name, statistics.mean(ratios) if ratios else 0.0))
    return results


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--baseline", type=Path, default=None)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()

    files = [f.resolve() for f in args.files]
    texts = [read_text(f) for f in files]
    lines: list[str] = []
    lines.append(f"# 多样性报告 ({len(files)} 个文件)\n")

    tags = {f.name: count_tags(t) for f, t in zip(files, texts)}
    lines.append("## 单文件统计\n")
    lines.append("| 文件 | 行数 | 方法数 | guard | 闭包self | Dispatch |")
    lines.append("|------|------|--------|-------|----------|----------|")
    for name, t in sorted(tags.items()):
        lines.append(
            f"| {name} | {t['lines']} | {t['methods']} | {t['guard']} | {t['closure_self']} | {t['dispatch']} |"
        )

    pw = pairwise_skeleton(files, texts)
    ratios = [r for _, _, r in pw]
    diffs = [
        line_diff_count(texts[i], texts[j])
        for i, j in itertools.combinations(range(len(files)), 2)
    ]
    lines.append("\n## 组内两两比较\n")
    lines.append(f"- 骨架相似度: min={min(ratios):.2f} avg={statistics.mean(ratios):.2f} max={max(ratios):.2f}")
    lines.append(f"- 行差异: min={min(diffs)} avg={statistics.mean(diffs):.0f} max={max(diffs)}")

    lines.append("\n| 文件A | 文件B | 骨架相似度 | 行差异 |")
    lines.append("|-------|-------|------------|--------|")
    for (a, b, r), d in zip(pw, diffs):
        lines.append(f"| {a} | {b} | {r:.2f} | {d} |")

    cm = common_method_similarity(texts)
    if cm:
        high = [(n, r) for n, r in cm if r > 0.55]
        low = [(n, r) for n, r in cm if r < 0.35]
        lines.append(f"\n## 同名方法跨文件相似度（{len(cm)} 个共有方法）\n")
        lines.append(f"- 高相似(>0.55): {len(high)} 个")
        lines.append(f"- 低相似(<0.35): {len(low)} 个")
        if high:
            lines.append("\n高相似方法 Top10:")
            for n, r in sorted(high, key=lambda x: -x[1])[:10]:
                lines.append(f"  - {n}: {r:.2f}")

    if args.baseline and args.baseline.exists():
        base = read_text(args.baseline)
        base_skel = skeleton(base)
        lines.append(f"\n## 相对基线 {args.baseline.name}\n")
        for f, t in zip(files, texts):
            r = SequenceMatcher(None, base_skel, skeleton(t)).ratio()
            d = line_diff_count(base, t)
            lines.append(f"- {f.name}: 骨架相似度={1-r:.2f}（差异度） 行差异={d}")

    report = "\n".join(lines) + "\n"
    if args.out:
        args.out.write_text(report, encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
