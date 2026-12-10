#!/usr/bin/env python3
"""手动看效果脚本：App 描述 → 派生画像 → 拼 corner model prompt → 出图，逐个肉眼验证。

验的是 plan 69 改造后的 base + corner_motif 效果（正面视人、微笑、手持道具、
背景自然交抠图）。链路与线上一致，不另搭旁路：

    App 描述
      │ core.product_profile.derive_profile()        —— LLM 派生画像（含 corner_motif / mood_tone）
      ▼ core.model_prompt.build_corner_model_prompt() —— 按性别/主题拼右下角模特 prompt
    prompt 文本
      │ 后端出图（gemini / chatgpt_image）
      ▼ core.model_gen._flatten_to_transparent()       —— 白底/透明 → 透明 PNG
    透明 PNG（落盘）

结果落盘到 outputs/_corner_model_test/<slug>_<stamp>/：
    prompt.txt      拼好的 corner model prompt
    profile.json    派生画像（positioning / corner_motif / mood_tone 等）
    model_*.png     产出的模特图（透明底，多张时全存）；无凭证时跳过出图

不进 pytest 自动集，纯手动。

用法（仓库根目录）：
    .venv/bin/python scripts/test_corner_model_gen.py --desc "一款口红美妆试色 App" --name Livia
    .venv/bin/python scripts/test_corner_model_gen.py --desc-file path/to/desc.txt --gender male
    .venv/bin/python scripts/test_corner_model_gen.py --desc "..." --backend chatgpt_image
    .venv/bin/python scripts/test_corner_model_gen.py --desc "..." --page-index 4   # 4=男性页
可选覆盖：--name / --type / --page-index / --gender / --backend / --model / --out。
无 GCP/OpenAI 凭证时仍打印画像 + prompt 并落盘 prompt.txt / profile.json，仅跳过出图。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

# 支持直接 `python scripts/test_corner_model_gen.py` 运行：把仓库根加入 sys.path。
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from core.model_prompt import build_corner_model_prompt
from core.prompt_builder import _gender_for_index, _model_refs, pick_model_refs
from core.product_profile import derive_profile, profile_to_ai_theme

_PLACEHOLDER = "__CHUNK__"


def _slugify(name: str) -> str:
    """App 名 → 安全目录名（保留中文，去路径分隔/空白），空则兜底。"""
    s = re.sub(r"[\s/\\:]+", "_", (name or "").strip())
    s = re.sub(r"[^\w一-鿿_-]", "", s)
    return s or "app"
def _pick_refs(gender: str, page_index: int) -> list[str]:
    """按性别选 corner model 参考图（数量随 config.CORNER_MODEL_REF_COUNT）。

    与线上 generate_single 同款：池内随机抽满 N 张，池空回退空列表。
    """
    n_refs = max(1, int(config.CORNER_MODEL_REF_COUNT))
    refs = pick_model_refs(gender, n_refs)
    if not refs:
        refs = _model_refs(gender)[:n_refs]
    return refs


def _generate_image(
    backend: str, model_refs: list[str], product: dict, page: dict,
) -> str | None:
    """按后端出一张 corner model 图，返回本地临时 PNG 路径。无凭证/失败返回 None。

    199 清理：两条后端都已改走 core.ai_providers 统一入口（走中转站，不再需要
    GCP 官方凭证）——`_ai_generate_corner_model` 的 client/model_id/cfg 三个形参
    自 187 迁移起就是死参数，这里直接传 None/占位值，不再调已删除的
    config.get_client()。真正的可用性判据是 GEMINI_IMAGE_API_KEY /
    OPENAI_IMAGE_{1K,HD}_API_KEY 是否配置，交由底层 provider 在调用时判定并
    抛 AIGenerationError（外层 main() 已 try/except 兜底）。
    """
    if backend == "chatgpt_image":
        from core.openai_image_client import _openai_generate_corner_model
        return _openai_generate_corner_model(model_refs, product, page)

    from google.genai import types
    from core.vertex_client import _ai_generate_corner_model

    model_id = config.resolve_model(None)

    def _load_img(p: str):
        from PIL import Image
        with Image.open(p) as im:
            return im.convert("RGB")

    # 不传 person_generation：该字段只在 Vertex AI Enterprise 模式下合法，中转站走的是
    # Gemini Developer API 协议，SDK 会直接报 ValueError 拒绝。
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        image_config=types.ImageConfig(
            aspect_ratio="1:1",
        ),
    )
    return _ai_generate_corner_model(
        None, model_id, cfg, model_refs, product, page, _load_img,
    )


def _save_transparent(raw_path: str, dest: Path) -> bool:
    """把后端产出的白底/透明 PNG 走线上同款 matting 落盘为透明 PNG。失败原样落盘。"""
    try:
        from core.model_gen import _flatten_to_transparent
        img = _flatten_to_transparent(Path(raw_path).read_bytes())
        img.save(dest, format="PNG")
        return True
    except Exception as e:  # noqa: BLE001 — 抠图失败也把原图留下便于排查。
        print(f"    ⚠ 抠图失败（{type(e).__name__}: {e}），原样落盘")
        try:
            dest.write_bytes(Path(raw_path).read_bytes())
            return True
        except Exception:  # noqa: BLE001
            return False


def main() -> int:
    ap = argparse.ArgumentParser(description="手动看 corner model 出图效果")
    g_desc = ap.add_mutually_exclusive_group(required=True)
    g_desc.add_argument("--desc", help="App 描述文本")
    g_desc.add_argument("--desc-file", type=Path, help="从文件读 App 描述")
    ap.add_argument("--name", default="", help="App 名（缺省用 App）")
    ap.add_argument("--type", default="App", help="产品类型，缺省 App")
    ap.add_argument(
        "--page-index", type=int, default=1,
        help="页码（决定性别：4=男性，其余女性），缺省 1",
    )
    ap.add_argument(
        "--gender", choices=["female", "male"], default=None,
        help="显式指定性别，覆盖 page-index 推断",
    )
    ap.add_argument(
        "--backend", choices=["gemini", "chatgpt_image"], default="gemini",
        help="出图后端，缺省 gemini",
    )
    ap.add_argument("--model", default=None, help="图像模型 ID，缺省 config.IMAGE_MODEL")
    ap.add_argument(
        "--out", type=Path, default=None,
        help="输出目录，缺省 outputs/_corner_model_test/<slug>_<stamp>",
    )
    args = ap.parse_args()

    if args.desc_file:
        if not args.desc_file.exists():
            print(f"❌ 描述文件不存在：{args.desc_file}")
            return 1
        description = args.desc_file.read_text(encoding="utf-8").strip()
    else:
        description = (args.desc or "").strip()
    if not description:
        print("❌ App 描述为空")
        return 1

    name = (args.name or "App").strip()
    slug = _slugify(name)
    page_index = args.page_index
    gender = args.gender or _gender_for_index(page_index)

    ts = time.strftime("%Y%m%d_%H%M%S")
    out_dir = args.out or (config.OUTPUT_DIR / "_corner_model_test" / f"{slug}_{ts}")
    out_dir.mkdir(parents=True, exist_ok=True)

    product = {
        "id": slug,
        "name": name,
        "type": args.type or "App",
        "description": description,
        "pages": [],
    }
    page = {"index": page_index}

    print(f"App 名    = {name}")
    print(f"描述      = {description[:60]}{'…' if len(description) > 60 else ''}")
    print(f"页码/性别 = {page_index} / {gender}")
    print(f"后端      = {args.backend}")
    print(f"输出目录  = {out_dir}")
    print("=" * 60)

    # 1) 派生画像。199 清理：derive_profile 已不需要外部 client（改走统一文本入口，
    # 内部按 GEMINI_TEXT_*/OPENAI_TEXT_* 中转站凭据自行判定可用性），失败/未配置
    # 凭据时直接返回 None，不再需要本脚本自己先探测 config.get_client()。
    profile = derive_profile(product)
    if profile:
        product["profile"] = profile
        ai_theme = profile_to_ai_theme(profile)
        print("派生画像：")
        print(f"  positioning = {(profile.get('positioning') or '')[:80]}")
        print(f"  corner_motif = {(profile.get('corner_motif') or '')[:80]}")
        print(f"  mood_tone    = {(profile.get('mood_tone') or '')[:80]}")
        print(f"  key_motifs   = {[m.get('subject') for m in profile.get('key_motifs') or []]}")
    else:
        ai_theme = None
        print("⚠ 未派生画像（无凭证或描述不足），corner_motif 走关键词/默认场景回落")

    (out_dir / "profile.json").write_text(
        json.dumps(profile or {}, ensure_ascii=False, indent=2), encoding="utf-8",
    )

    # 2) 拼 corner model prompt（白底版，供下游 BFS 抠图）。
    prompt = build_corner_model_prompt(product, page, background="white")
    (out_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    print("-" * 60)
    print("Corner model prompt：")
    print(prompt)
    print("-" * 60)

    # 3) 出图（有凭证时；无凭证/全站失败由下面的 try/except 兜底降级为仅 prompt/profile）。
    model_refs = _pick_refs(gender, page_index)
    print(f"参考图    = {[Path(r).name for r in model_refs]}")

    try:
        raw_path = _generate_image(args.backend, model_refs, product, page)
    except Exception as e:  # noqa: BLE001
        print(f"❌ 出图调用异常（{type(e).__name__}: {e}），仅保留 prompt/profile")
        print(f"完成（仅 prompt/profile）：{out_dir}")
        return 0

    if not raw_path:
        print("⚠ 后端未返回图片（无凭证/被拦截/限流），仅保留 prompt/profile")
        print(f"完成（仅 prompt/profile）：{out_dir}")
        return 0

    dest = out_dir / f"model_{gender}_p{page_index}.png"
    if _save_transparent(raw_path, dest):
        print(f"✅ 出图落盘：{dest}")
    else:
        print("❌ 出图落盘失败")

    print("=" * 60)
    print(f"完成：{out_dir}")
    print("肉眼验收：看 model_*.png 主题是否相关、姿势正面微笑、背景自然（交抠图）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
