#!/usr/bin/env python3
"""探测 OpenAI/中转渠道 的 /images/edits 是否可用（模特工坊同款请求）。

用法（在仓库根目录）：
    .venv/bin/python -m scripts.probe_edits [参考图路径]

不传参考图时默认用 assets/female_models/model_01.png。
读 .env 里的 OPENAI_IMAGE_* 配置，发一次 n=1 的最小请求：
  - 成功：打印 ✅ 并把返回图存到 outputs/probe_edits.png
  - 失败：打印 ❌ + HTTP 状态码 + 上游原因（如 401 Invalid Token）
key 不回显，只显示前缀与长度。
"""
from __future__ import annotations

import sys
from pathlib import Path

import config
from core.openai_image_client import _request_once


def main() -> int:
    ref = sys.argv[1] if len(sys.argv) > 1 else "assets/female_models/model_01.png"

    if not config.OPENAI_IMAGE_API_KEY:
        print("❌ 未配置 OPENAI_IMAGE_API_KEY（检查 .env）")
        return 1
    if not Path(ref).exists():
        print(f"❌ 参考图不存在：{ref}")
        return 1

    key = config.OPENAI_IMAGE_API_KEY
    print(f"base  = {config.OPENAI_IMAGE_API_BASE}")
    print(f"model = {config.OPENAI_IMAGE_MODEL}")
    print(f"key   = {key[:6]}…（{len(key)} 位）")
    print(f"ref   = {ref}")
    print("--- 发送 /images/edits (n=1) ---")

    try:
        data = _request_once(
            prompt="a woman, natural lifestyle photo",
            model_refs=[ref],
            size="1024x1024",
            background="transparent",
        )
    except Exception as e:  # noqa: BLE001
        print(f"❌ 调用失败：{type(e).__name__}: {e}")
        return 1

    if not data:
        print("❌ 渠道返回 200 但没有图片数据")
        return 1

    out = config.BASE_DIR / "outputs" / "probe_edits.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"✅ 成功，返回 {len(data)} 字节，已存到 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
