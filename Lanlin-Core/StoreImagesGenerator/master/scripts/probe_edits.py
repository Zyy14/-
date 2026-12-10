#!/usr/bin/env python3
"""探测 OpenAI/中转渠道 的 /images/edits 是否可用（模特工坊同款请求）。

用法（在仓库根目录）：
    .venv/bin/python -m scripts.probe_edits [参考图路径]

不传参考图时默认用 assets/female_models/model_01.png。
读 .env 里的 OPENAI_IMAGE_{1K,HD}_* 中转站配置（199 清理：不再有不分池的单一
OPENAI_IMAGE_API_KEY/_API_BASE，改走 core.ai_providers.openai_image 统一入口，按
目标像素 1024x1024 自动路由到 1K 池），发一次 n=1 的最小请求：
  - 成功：打印 ✅ 并把返回图存到 outputs/probe_edits.png
  - 失败：打印 ❌ + 失败原因（如 401 Invalid Token / moderation 拦截 / 全站耗尽）
key 不回显，只显示前缀与长度。
"""
from __future__ import annotations

import sys
from pathlib import Path

import config
from core.ai_providers import openai_image
from core.ai_providers.errors import AIClientError
from PIL import Image


def main() -> int:
    ref = sys.argv[1] if len(sys.argv) > 1 else "assets/female_models/model_01.png"

    key = config.OPENAI_IMAGE_1K_API_KEY or config.OPENAI_IMAGE_HD_API_KEY
    if not key:
        print("❌ 未配置 OPENAI_IMAGE_1K_API_KEY / OPENAI_IMAGE_HD_API_KEY（检查 .env）")
        return 1
    if not Path(ref).exists():
        print(f"❌ 参考图不存在：{ref}")
        return 1

    print(f"1K base = {config.OPENAI_IMAGE_1K_API_BASE or '(未配置)'}")
    print(f"HD base = {config.OPENAI_IMAGE_HD_API_BASE or '(未配置)'}")
    print(f"model   = {config.OPENAI_IMAGE_MODEL}")
    print(f"key     = {key[:6]}…（{len(key)} 位）")
    print(f"ref     = {ref}")
    print("--- 发送 generate(target_wh=(1024,1024)) ---")

    try:
        with Image.open(ref) as im:
            ref_img = im.convert("RGB")
        data = openai_image.generate(
            "a woman, natural lifestyle photo", (1024, 1024), ref_images=[ref_img],
        )
    except AIClientError as e:
        print(f"❌ 调用失败：{type(e).__name__}: {e}")
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"❌ 调用失败：{type(e).__name__}: {e}")
        return 1

    if not data:
        print("❌ 渠道返回但没有图片数据")
        return 1

    out = config.BASE_DIR / "outputs" / "probe_edits.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"✅ 成功，返回 {len(data)} 字节，已存到 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
