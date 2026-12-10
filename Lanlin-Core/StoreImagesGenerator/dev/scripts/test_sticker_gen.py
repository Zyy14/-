#!/usr/bin/env python3
"""本地贴纸质量测试：一批 App 说明 → 走线上真实流程生成贴纸 → 落盘供肉眼评估。

复用线上同一条链路，不另搭旁路：
    App 描述
      │ core.product_profile.derive_profile()      —— LLM 派生 key_motifs（贴纸主体）
      ▼ core.product_profile.profile_to_ai_theme()
    ai_theme["theme_stickers"]
      │ core.image_utils.pick_random_sticker_subjects()  —— 选 2~3 个主体
      ▼ core.sticker_gen.generate_sticker_bytes()         —— Gemini 绿底图 → BFS 抠图
    透明 PNG

为方便判断「质量不符合要求」具体卡在哪一环，每个主体落两张图：
  - <slug>__<i>__<label>.raw.png    抠图前的 Gemini 绿底原图（看生图本身）
  - <slug>__<i>__<label>.cut.png    抠图后的透明 PNG，叠白棋盘格底（看抠图边缘）
再写一份 manifest.json（每个 app 的描述 / 派生 motifs / 实际生成的主体清单）。

用法（仓库根目录）：
    .venv/bin/python -m scripts.test_sticker_gen
    .venv/bin/python -m scripts.test_sticker_gen --apps path/to/apps.json
    .venv/bin/python -m scripts.test_sticker_gen --all-motifs   # 每个 app 跑全部 motif，不随机抽 2~3
    .venv/bin/python -m scripts.test_sticker_gen --model gemini-3-pro-image

apps.json 为对象数组，每项至少含 name 与 description；可选 type：
    [{"name": "蜥蜴图鉴", "type": "App", "description": "一款记录爬宠..."}]
缺省读 scripts/sticker_test_apps.sample.json。
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import time
from pathlib import Path

from PIL import Image

import config
from core.ai_providers.errors import AIClientError
from core.ai_providers.fallback import generate_image_with_fallback
from core.image_utils import pick_random_sticker_subjects
from core.product_profile import derive_profile, profile_to_ai_theme
from core.sticker_gen import (
    _STICKER_EDGE,
    build_sticker_prompt,
    generate_sticker_bytes,
    resolve_subject,
    resolve_sticker_style,
)

_DEFAULT_APPS = Path(__file__).resolve().parent / "sticker_test_apps.sample.json"


def _slugify(name: str, idx: int) -> str:
    """app 名 → 安全目录名（保留中文，去路径分隔/空白），空则用序号兜底。"""
    s = re.sub(r"[\s/\\:]+", "_", (name or "").strip())
    s = re.sub(r"[^\w一-鿿_-]", "", s)
    return s or f"app_{idx:02d}"


def _checkerboard(size: tuple[int, int], cell: int = 16) -> Image.Image:
    """生成灰白棋盘格底，用于把透明 PNG 叠上去看抠图边缘是否干净。"""
    w, h = size
    bg = Image.new("RGB", size, (255, 255, 255))
    px = bg.load()
    for y in range(h):
        for x in range(w):
            if ((x // cell) + (y // cell)) % 2:
                px[x, y] = (204, 204, 204)
    return bg


def _save_cut_preview(png_bytes: bytes, dest: Path) -> tuple[int, int]:
    """把透明 PNG 叠到棋盘格底另存（看抠图质量），返回贴纸尺寸。"""
    with Image.open(io.BytesIO(png_bytes)) as im:
        cut = im.convert("RGBA")
        board = _checkerboard(cut.size)
        board.paste(cut, (0, 0), cut)
        board.save(dest, format="PNG")
        return cut.size


def _load_apps(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("apps 文件必须是对象数组")
    return data


def main() -> int:
    ap = argparse.ArgumentParser(description="本地贴纸质量测试")
    ap.add_argument("--apps", type=Path, default=_DEFAULT_APPS, help="App 说明 JSON 数组")
    ap.add_argument("--model", default=None, help="图像模型 ID，缺省用 config.IMAGE_MODEL")
    ap.add_argument(
        "--all-motifs", action="store_true",
        help="对每个 app 生成 LLM 派生的全部 motif，而非线上随机抽 2~3 个",
    )
    ap.add_argument(
        "--out", type=Path, default=None,
        help="输出目录，缺省 outputs/sticker_test/<时间戳>",
    )
    args = ap.parse_args()

    if not args.apps.exists():
        print(f"❌ App 说明文件不存在：{args.apps}")
        return 1

    apps = _load_apps(args.apps)
    if not apps:
        print("❌ App 说明列表为空")
        return 1

    model_id = config.resolve_model(args.model)

    ts = time.strftime("%Y%m%d_%H%M%S")
    out_root = args.out or (config.OUTPUT_DIR / "sticker_test" / ts)
    out_root.mkdir(parents=True, exist_ok=True)

    print(f"模型     = {model_id}")
    print(f"App 数量 = {len(apps)}")
    print(f"模式     = {'全部 motif' if args.all_motifs else '随机抽 2~3（同线上）'}")
    print(f"输出目录 = {out_root}")
    print("=" * 60)

    manifest: list[dict] = []
    ok_count = 0
    fail_count = 0

    for idx, app in enumerate(apps, 1):
        name = (app.get("name") or app.get("id") or f"app_{idx:02d}").strip()
        slug = _slugify(name, idx)
        app_dir = out_root / f"{idx:02d}_{slug}"
        app_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n[{idx}/{len(apps)}] {name}")

        # 线上 product dict 结构：derive_profile 读 name/type/description(theme/intro)。
        product = {
            "id": slug,
            "name": name,
            "type": app.get("type") or "App",
            "description": app.get("description") or app.get("theme") or "",
            "pages": app.get("pages") or [],
        }

        profile = derive_profile(product)
        ai_theme = profile_to_ai_theme(profile)
        motifs = (profile or {}).get("key_motifs") or []
        print(f"  派生 motifs：{[m.get('subject') for m in motifs]}")

        if args.all_motifs and motifs:
            subjects = [
                {"subject": m.get("subject"), "label": m.get("label") or m.get("subject")}
                for m in motifs
            ]
        else:
            # 线上路径：随机抽 2~3（缺主题时回退星星）。固定 seed 让复现稳定。
            import random
            subjects = pick_random_sticker_subjects(
                product, page={"index": 1}, variant=0, ai_theme=ai_theme,
                rng=random.Random(idx),
            )
        print(f"  本次主体：{[s.get('subject') for s in subjects]}")

        app_entry = {
            "name": name,
            "type": product["type"],
            "description": product["description"],
            "positioning": (profile or {}).get("positioning", ""),
            "key_motifs": motifs,
            "stickers": [],
        }

        for i, subj in enumerate(subjects):
            subject = (subj.get("subject") or "").strip()
            label = (subj.get("label") or subject).strip()
            label_slug = _slugify(label, i)
            prompt = build_sticker_prompt(subject)

            sticker = {
                "index": i,
                "subject": subject,
                "label": label,
                "resolved_subject": resolve_subject(subject),
                "prompt": prompt,
                "ok": False,
            }

            # 抓 Gemini 原始绿底图：复用 generate_sticker_bytes 内部同款调用，
            # 但额外把抠图前的原图留下，方便分辨「是生图差还是抠图差」。
            raw_bytes = _generate_raw_green(subject)
            if raw_bytes:
                raw_path = app_dir / f"{i:02d}__{label_slug}.raw.png"
                raw_path.write_bytes(raw_bytes)
                sticker["raw_file"] = raw_path.name

            cut_bytes = generate_sticker_bytes(subject, model_id=model_id)
            if cut_bytes:
                cut_path = app_dir / f"{i:02d}__{label_slug}.cut.png"
                size = _save_cut_preview(cut_bytes, cut_path)
                (app_dir / f"{i:02d}__{label_slug}.png").write_bytes(cut_bytes)
                sticker["cut_file"] = cut_path.name
                sticker["size"] = list(size)
                sticker["ok"] = True
                ok_count += 1
                print(f"    ✅ [{i}] {label}（{subject}）尺寸={size}")
            else:
                fail_count += 1
                print(f"    ❌ [{i}] {label}（{subject}）生成失败")

            app_entry["stickers"].append(sticker)

        manifest.append(app_entry)

    (out_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
    )

    print("\n" + "=" * 60)
    print(f"完成：成功 {ok_count} 张，失败 {fail_count} 张")
    print(f"结果目录：{out_root}")
    print(f"清单：{out_root / 'manifest.json'}")
    print("评估提示：*.raw.png 看生图本身，*.cut.png（棋盘格底）看抠图边缘。")
    return 0


def _generate_raw_green(subject: str) -> bytes | None:
    """单独抓一张抠图前的绿底原图（与 generate_sticker_bytes 内部同一入口/同一 prompt）。

    生成是抽卡，这张原图与最终抠图那次并非同一张，仅用于「生图本身长什么样」的
    定性判断，不追求和 cut 图一一对应。失败返回 None。

    199 迁移：不再自己 client.models.generate_content 裸调 Vertex，改走
    core.ai_providers.fallback.generate_image_with_fallback——与线上
    generate_sticker_bytes 同一 provider 入口，返回的正是「抠图前」的原始生图字节。
    """
    final_style = resolve_sticker_style()
    prompt = build_sticker_prompt(subject, final_style)
    try:
        return generate_image_with_fallback(
            prompt, (_STICKER_EDGE, _STICKER_EDGE), prefer="openai",
        )[0]
    except AIClientError:
        return None


if __name__ == "__main__":
    sys.exit(main())
