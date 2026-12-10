#!/usr/bin/env python3
"""一次性迁移：把 logo_prompt_data/assets/ 根目录里的生成图挪到 assets/generated/。

人手动上传的示例图（设计台分析图、AI 推荐示意图、生产页参考图）留在
logo_prompt_data/assets/asset_*.png，继续走 git。模型生成的 Logo（生产页出图、
设计台候选预览）以及没有任何分析/参考引用的孤儿文件，挪到 generated/，由
.gitignore 排除。

判定规则：asset_id 出现在 analyses/*.json 的 asset_id，或 generation-jobs/*.json
的 reference_asset_ids 里 → 示例图，保留。其余根目录下的 asset_*.png 一律当生成图。
已经在 generated/ 下的文件不处理（幂等）。

用法：
    .venv/bin/python scripts/migrate_logo_prompt_generated_assets.py
    .venv/bin/python scripts/migrate_logo_prompt_generated_assets.py --apply
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent


def example_ids(root: Path) -> set[str]:
    ids: set[str] = set()
    analyses = root / "analyses"
    if analyses.is_dir():
        for path in analyses.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            if not isinstance(data, dict):
                continue
            asset_id = data.get("asset_id")
            if isinstance(asset_id, str) and asset_id:
                ids.add(asset_id)
    jobs = root / "generation-jobs"
    if jobs.is_dir():
        for path in jobs.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            if not isinstance(data, dict):
                continue
            for asset_id in data.get("reference_asset_ids") or []:
                if isinstance(asset_id, str) and asset_id:
                    ids.add(asset_id)
    return ids


def plan_moves(root: Path) -> dict:
    assets = root / "assets"
    keep: list[dict] = []
    move: list[dict] = []
    examples = example_ids(root)
    if not assets.is_dir():
        return {"root": str(root), "keep": keep, "move": move}
    dest = assets / "generated"
    for png in sorted(assets.glob("asset_*.png")):
        asset_id = png.stem
        json_path = assets / f"{asset_id}.json"
        has_json = json_path.exists()
        item = {
            "asset_id": asset_id,
            "src_png": str(png),
            "src_json": str(json_path) if has_json else None,
            "dest_png": str(dest / png.name),
            "dest_json": str(dest / json_path.name) if has_json else None,
        }
        if asset_id in examples:
            keep.append(item)
        else:
            move.append(item)
    return {"root": str(root), "keep": keep, "move": move}


def apply_moves(report: dict) -> dict:
    moved = 0
    for item in report["move"]:
        src_png = Path(item["src_png"])
        dest_png = Path(item["dest_png"])
        if not src_png.exists():
            continue
        dest_png.parent.mkdir(parents=True, exist_ok=True)
        src_png.replace(dest_png)
        src_json = item.get("src_json")
        dest_json = item.get("dest_json")
        if src_json and dest_json:
            src_json_path = Path(src_json)
            if src_json_path.exists():
                src_json_path.replace(Path(dest_json))
        moved += 1
    return {"moved": moved}


def main() -> None:
    parser = argparse.ArgumentParser(description="把 Logo Prompt 生成图迁出 git 跟踪路径")
    parser.add_argument("--apply", action="store_true", help="真正移动文件（默认只预演）")
    parser.add_argument(
        "--root",
        type=Path,
        default=_REPO_ROOT / "logo_prompt_data",
        help="logo_prompt_data 目录",
    )
    args = parser.parse_args()
    report = plan_moves(args.root)
    print(f"示例图保留 {len(report['keep'])} 张")
    print(f"生成图/孤儿待迁 {len(report['move'])} 张")
    if not args.apply:
        print("（预演结束，未移动文件。确认后加 --apply）")
        return
    result = apply_moves(report)
    print(f"已移动 {result['moved']} 张 → {args.root / 'assets' / 'generated'}")


if __name__ == "__main__":
    main()
