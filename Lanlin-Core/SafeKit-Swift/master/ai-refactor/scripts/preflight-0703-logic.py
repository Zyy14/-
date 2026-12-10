#!/usr/bin/env python3
"""0703 Logic 补跑前离线预检：文件可发现、peer 可加载、今日横向规则可扫。"""

from __future__ import annotations

import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL))

from horizontal_diversity import (  # noqa: E402
    HORIZONTAL_HOTSPOT_FILES,
    HorizontalDiversityConfig,
    branch_for_r,
    git_show_file,
    is_horizontal_hotspot_file,
    load_peers_from_batch_r,
)
from run import (  # noqa: E402
    DEFAULT_CONFIG,
    SCRIPT_HARD_RULES,
    discover_refactor_files,
    repo_layout,
)
from skill_validate import scan_source  # noqa: E402

GIT_ROOT = Path("/Users/apple/Work/CodeBase-Web-Pro-Swift")
IOS = GIT_ROOT / "ios"
FILES = ("KoBusinessLogic.swift", "KoWebSetupLogic.swift")
BATCH_R = int(sys.argv[1]) if len(sys.argv) > 1 else 6


def main() -> int:
    layout = repo_layout(IOS, DEFAULT_CONFIG)
    all_files = discover_refactor_files(layout.core, layout.cfg.skip_files)
    print(f"Core 可重构文件: {len(all_files)} 个")
    for f in FILES:
        if f not in all_files:
            print(f"  ✗ {f} 不在 refactor 列表")
            return 1
        print(f"  ✓ {f} 可重构")

    cfg = HorizontalDiversityConfig(
        enabled=True,
        max_similarity=layout.cfg.horizontal_diversity.max_similarity,
        hotspot_max_similarity=layout.cfg.horizontal_diversity.hotspot_max_similarity,
        branch_template="A_Stage/ai_0703_{r}",
        batch_start_r=1,
    )
    core_rel = "ios/Runner/src/Core"
    peers = load_peers_from_batch_r(
        GIT_ROOT, core_rel, batch_r=BATCH_R, cfg=cfg
    )
    print(f"\nr={BATCH_R} peer 快照: {len(peers)} 个")
    for label, _ in peers[-3:]:
        print(f"  - {label}")

    for fname in FILES:
        mbm = fname in cfg.method_by_method_files
        hot_file = is_horizontal_hotspot_file(fname)
        print(f"\n{fname}: method_by_method_auto={mbm} hotspot_file={hot_file}")
        src = git_show_file(GIT_ROOT, branch_for_r(cfg, BATCH_R), f"{core_rel}/{fname}")
        if not src:
            src = (layout.core / fname).read_text(encoding="utf-8")
        baseline = git_show_file(GIT_ROOT, "A_Stage/1.0_ai_base", f"{core_rel}/{fname}")
        if not baseline:
            print("  ⚠ 无 base 快照")
            continue
        peer_sources = [(lbl, git_show_file(GIT_ROOT, branch_for_r(cfg, int(lbl[1:])), f"{core_rel}/{fname}") or "")
                        for lbl, _ in peers]
        peer_sources = [(l, s) for l, s in peer_sources if s]
        hits = scan_source(
            src,
            filename=fname,
            baseline=baseline,
            peer_sources=peer_sources,
            horizontal_cfg=cfg,
        )
        hard = [v for v in hits if v.rule in SCRIPT_HARD_RULES]
        print(f"  scan 硬违规: {len(hard)}（补跑前预期 peer 横向可能为 0）")
        for v in hard[:5]:
            print(f"    [{v.rule}] {v.message[:80]}")

    print("\n预检 OK — 可执行 supplement-0703-logic.sh")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
