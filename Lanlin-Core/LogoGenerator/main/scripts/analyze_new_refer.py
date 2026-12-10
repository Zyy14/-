"""给已有主题增量加图：只分析新增的参考图目录，增量并入词库。

不做全量重建，保留现有手工精编的 prompt_library.json（对比 analyze_logos.py 的
--build-library 全量覆盖行为）。中间结果落 refer/logo_prompts_{theme}_{dir}.json，
支持断点续传。追加时按 source 去重，保留 _meta 里的人工字段（description/usage）。

用法：
    python scripts/analyze_new_refer.py --theme cartoon --dir logo4
    python scripts/analyze_new_refer.py --theme cartoon --dir logo4 --dry-run
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from analyze_logos import (
    _analyze_image,
    _get_theme_config,
    SUPPORTED_EXTENSIONS,
    _ROOT,
)


def analyze_dir(theme: str, new_dir: Path, mid_file: Path) -> list[dict]:
    cfg = _get_theme_config(theme)
    prompt = cfg["analysis_prompt"]

    images = sorted([
        f for f in new_dir.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    ])
    print(f"{new_dir.name} 待分析: {len(images)} 张")

    results: list[dict] = []
    done: set[str] = set()
    if mid_file.exists():
        existing = json.loads(mid_file.read_text(encoding="utf-8"))
        results = [r for r in existing.get("logos", []) if r.get("prompt")]
        done = {r["filename"] for r in results}
        print(f"已完成 {len(done)} 张，继续剩余")

    for i, img in enumerate(images, 1):
        if img.name in done:
            continue
        print(f"[{i}/{len(images)}] {img.name} ...", end=" ", flush=True)
        try:
            r = _analyze_image(img, prompt)
            r["filename"] = img.name
            results.append(r)
            print("ok")
        except Exception as e:
            print(f"失败: {e}")
        mid_file.write_text(
            json.dumps({"logos": results}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        time.sleep(0.5)

    return [r for r in results if r.get("prompt")]


def merge_into_library(theme: str, new_logos: list[dict], dry_run: bool) -> None:
    cfg = _get_theme_config(theme)
    valid_cats = set(cfg["categories"])
    fallback = cfg["categories"][0]

    lib_file = _ROOT / "logo_workflow" / theme / "prompt_library.json"
    lib = json.loads(lib_file.read_text(encoding="utf-8"))
    categories = lib["categories"]

    existing_sources = {
        e.get("source")
        for entries in categories.values()
        for e in entries
    }

    added = {c: 0 for c in categories}
    skipped = 0
    for logo in new_logos:
        if logo["filename"] in existing_sources:
            skipped += 1
            continue
        cat = logo.get("category", "").strip()
        matched = None
        for vc in valid_cats:
            if vc in cat or cat in vc:
                matched = vc
                break
        target = matched or fallback
        categories.setdefault(target, []).append({
            "source": logo["filename"],
            "brand_name": logo.get("brand_name", ""),
            "prompt": logo["prompt"],
            "design_style": logo.get("design_style", ""),
            "color_scheme": logo.get("analysis", {}).get("color_scheme", ""),
        })
        added[target] += 1

    meta = lib.setdefault("_meta", {})
    meta["total"] = sum(len(v) for v in categories.values())
    meta["categories"] = {c: len(v) for c, v in categories.items()}

    print("\n合并结果" + ("（dry-run，未写入）" if dry_run else "") + "：")
    for c, n in added.items():
        if n:
            print(f"  +{n:>2}  {c}  -> 现共 {len(categories[c])}")
    if skipped:
        print(f"  跳过 {skipped} 张（source 已存在）")
    print(f"  词库总数: {meta['total']}")

    if not dry_run:
        lib_file.write_text(
            json.dumps(lib, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"✅ 已写入 {lib_file}")


def main() -> None:
    p = argparse.ArgumentParser(description="增量分析新参考图目录并并入词库")
    p.add_argument("--theme", required=True, help="主题名，如 cartoon")
    p.add_argument("--dir", required=True,
                   help="refer/ 下的新目录名，如 logo4")
    p.add_argument("--dry-run", action="store_true",
                   help="只分析并预览合并结果，不写词库")
    args = p.parse_args()

    new_dir = _ROOT / "refer" / args.dir
    if not new_dir.is_dir():
        print(f"❌ 目录不存在: {new_dir}")
        raise SystemExit(1)

    lib_file = _ROOT / "logo_workflow" / args.theme / "prompt_library.json"
    if not lib_file.exists():
        print(f"❌ 词库不存在: {lib_file}")
        print("   新主题请先用 analyze_logos.py --build-library 初始化")
        raise SystemExit(1)

    mid_file = _ROOT / "refer" / f"logo_prompts_{args.theme}_{args.dir}.json"

    logos = analyze_dir(args.theme, new_dir, mid_file)
    if not logos:
        print("没有可合并的分析结果")
        raise SystemExit(1)
    merge_into_library(args.theme, logos, args.dry_run)


if __name__ == "__main__":
    main()
