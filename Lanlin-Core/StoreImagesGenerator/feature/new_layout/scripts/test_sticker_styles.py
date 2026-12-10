#!/usr/bin/env python3
"""贴纸风格对比测试：同一批主体 × 多种风格各出一张，供肉眼挑选风格。

与 scripts/test_sticker_gen.py 的区别：那个测「线上链路质量」（App 描述→LLM 派生
主体→生图），本脚本测「风格」——固定一组中性主体名词，把风格作为唯一变量横向铺开。

做法：把原 base 模板里写死的风格形容词（"cute glossy 3D-rendered" 那串）抽成一个
{style} 槽位，绿底 chroma-key 抠图指令保持不变（与风格无关、抠图必需）。主体用纯名词
（"a lizard" 而非 "a glossy 3D lizard"），保证唯一变量是风格本身。

每个 主体×风格 落两张：
  - <subject>__<style>.raw.png   抠图前的 Gemini 绿底原图（看生图本身）
  - <subject>__<style>.cut.png   抠图后透明 PNG 叠灰白棋盘格底（看抠图边缘/绿边）
再写 manifest.json（每格的风格 / 主体 / 完整 prompt / 是否成功）。

用法（仓库根目录）：
    .venv/bin/python -m scripts.test_sticker_styles
    .venv/bin/python -m scripts.test_sticker_styles --styles flat_vector,pixel_art
    .venv/bin/python -m scripts.test_sticker_styles --subjects "a lizard,a lipstick bullet"
    .venv/bin/python -m scripts.test_sticker_styles --model gemini-3-pro-image
"""
from __future__ import annotations

import argparse
import io
import sys
import json
import time
from pathlib import Path

from PIL import Image
from google.genai import types

import config
from core.image_utils import _remove_solid_background
from core.prompt_builder import _loosest_safety_settings
from core.sticker_gen import build_sticker_prompt, load_style_library

# 默认中性测试主体（纯名词，不带任何风格词，保证唯一变量是风格）。
_DEFAULT_SUBJECTS = ["a lizard", "a lipstick bullet"]


def build_style_prompt(subject: str, style_id: str) -> str:
    """拼风格对比用 prompt：复用线上 build_sticker_prompt，确保与生产链路同一份拼接。"""
    return build_sticker_prompt(subject, style_id)


def _slugify(text: str) -> str:
    import re
    s = re.sub(r"[\s/\\:]+", "_", (text or "").strip())
    s = re.sub(r"[^\w一-鿿_-]", "", s)
    return s or "x"


def _checkerboard(size: tuple[int, int], cell: int = 16) -> Image.Image:
    """灰白棋盘格底，用于把透明 PNG 叠上去看抠图边缘。"""
    w, h = size
    bg = Image.new("RGB", size, (255, 255, 255))
    px = bg.load()
    for y in range(h):
        for x in range(w):
            if ((x // cell) + (y // cell)) % 2:
                px[x, y] = (204, 204, 204)
    return bg


def _gen_green(subject: str, style_id: str, client, model_id: str) -> bytes | None:
    """出一张绿底原图（与线上 sticker_gen 同款请求参数）。失败返回 None。"""
    prompt = build_style_prompt(subject, style_id)
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=0.7,
        image_config=types.ImageConfig(aspect_ratio="1:1"),
        safety_settings=_loosest_safety_settings(),
    )
    try:
        resp = client.models.generate_content(model=model_id, contents=[prompt], config=cfg)
    except Exception as e:  # noqa: BLE001
        print(f"      调用失败：{type(e).__name__}: {e}")
        return None
    if not resp or not getattr(resp, "candidates", None):
        return None
    content = getattr(resp.candidates[0], "content", None)
    for part in (getattr(content, "parts", None) or []):
        inline = getattr(part, "inline_data", None)
        if inline and inline.data:
            return inline.data
    return None


def _matte(raw_bytes: bytes) -> bytes:
    """绿底原图 → BFS 抠图 → 裁透明留白 → PNG 字节（线上同款）。"""
    with Image.open(io.BytesIO(raw_bytes)) as raw:
        cut = _remove_solid_background(raw.convert("RGBA"))
    bbox = cut.getbbox()
    if bbox:
        cut = cut.crop(bbox)
    out = io.BytesIO()
    cut.save(out, format="PNG")
    return out.getvalue()


def main() -> int:
    lib_ids = list(load_style_library())
    ap = argparse.ArgumentParser(description="贴纸风格对比测试")
    ap.add_argument(
        "--styles", default=None,
        help=f"逗号分隔的风格 id，缺省跑库里全部。可选：{','.join(lib_ids)}",
    )
    ap.add_argument(
        "--subjects", default=None,
        help="逗号分隔的主体名词，缺省 'a lizard,a lipstick bullet'",
    )
    ap.add_argument("--model", default=None, help="图像模型 id，缺省 config.IMAGE_MODEL")
    ap.add_argument("--out", type=Path, default=None, help="输出目录")
    args = ap.parse_args()

    styles = (
        [s.strip() for s in args.styles.split(",") if s.strip()]
        if args.styles else list(lib_ids)
    )
    bad = [s for s in styles if s not in lib_ids]
    if bad:
        print(f"❌ 未知风格：{bad}，可选：{lib_ids}")
        return 1
    subjects = (
        [s.strip() for s in args.subjects.split(",") if s.strip()]
        if args.subjects else list(_DEFAULT_SUBJECTS)
    )

    model_id = config.resolve_model(args.model)
    try:
        client = config.get_client()
    except Exception as e:  # noqa: BLE001
        print(f"❌ 初始化 GenAI 客户端失败（检查 .env）：{type(e).__name__}: {e}")
        return 1

    ts = time.strftime("%Y%m%d_%H%M%S")
    out_root = args.out or (config.OUTPUT_DIR / "sticker_style_test" / ts)
    out_root.mkdir(parents=True, exist_ok=True)

    print(f"模型   = {model_id}")
    print(f"风格   = {styles}")
    print(f"主体   = {subjects}")
    print(f"总图数 = {len(styles) * len(subjects)}（×2 含 raw/cut）")
    print(f"输出   = {out_root}")
    print("=" * 60)

    manifest: list[dict] = []
    ok = fail = 0

    for subject in subjects:
        subj_slug = _slugify(subject)
        subj_dir = out_root / subj_slug
        subj_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n主体：{subject}")
        for style_id in styles:
            prompt = build_style_prompt(subject, style_id)
            entry = {"subject": subject, "style": style_id, "prompt": prompt, "ok": False}
            raw = _gen_green(subject, style_id, client, model_id)
            if raw:
                (subj_dir / f"{style_id}.raw.png").write_bytes(raw)
                try:
                    cut = _matte(raw)
                    with Image.open(io.BytesIO(cut)) as im:
                        cut_im = im.convert("RGBA")
                        board = _checkerboard(cut_im.size)
                        board.paste(cut_im, (0, 0), cut_im)
                        board.save(subj_dir / f"{style_id}.cut.png", format="PNG")
                        (subj_dir / f"{style_id}.png").write_bytes(cut)
                        entry["size"] = list(cut_im.size)
                    entry["ok"] = True
                    ok += 1
                    print(f"  ✅ {style_id}  尺寸={entry.get('size')}")
                except Exception as e:  # noqa: BLE001
                    fail += 1
                    print(f"  ⚠️  {style_id}  抠图失败：{type(e).__name__}: {e}")
            else:
                fail += 1
                print(f"  ❌ {style_id}  生图失败")
            manifest.append(entry)

    (out_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
    )
    print("\n" + "=" * 60)
    print(f"完成：成功 {ok}，失败 {fail}")
    print(f"结果目录：{out_root}")
    print("评估提示：*.raw.png 看生图风格，*.cut.png（棋盘格底）看抠图边缘是否干净。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
