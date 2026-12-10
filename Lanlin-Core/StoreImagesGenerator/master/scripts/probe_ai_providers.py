"""手动烟测 `.env` 里配置的 5 组 AI provider 凭据是否真的能跑通。

覆盖：
    - Gemini 生图（GEMINI_IMAGE_*）
    - OpenAI 生图 1K 池（OPENAI_IMAGE_1K_*）
    - OpenAI 生图 HD 池（OPENAI_IMAGE_HD_*，未配置则跳过）
    - Gemini 文本/视觉理解（GEMINI_TEXT_*）
    - OpenAI 文本/视觉理解（OPENAI_TEXT_*，未配置则跳过）

每项用最小成本的请求真实调一次对应中转站，不打印密钥，只报 PASS/FAIL + 耗时 +
（生图）落盘路径 /（文本）解析结果。用法：

    .venv/bin/python scripts/probe_ai_providers.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from core.ai_providers import gemini_image, gemini_text, openai_image, openai_text  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs" / "_probe_ai_providers"
OUT_DIR.mkdir(parents=True, exist_ok=True)

_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
}


def _check(name: str, configured: bool, fn) -> None:
    if not configured:
        print(f"⏭️  {name}：未配置凭据，跳过")
        return
    t0 = time.time()
    try:
        detail = fn()
        print(f"✅ {name}：通过（{time.time() - t0:.1f}s）{detail}")
    except Exception as exc:  # noqa: BLE001 - 烟测脚本，故意兜底打印任意异常
        print(f"❌ {name}：失败（{time.time() - t0:.1f}s）{type(exc).__name__}: {exc}")


def main() -> None:
    print("== AI provider 烟测（读取当前 .env）==\n")

    def _gemini_image():
        data = gemini_image.generate("a small red circle on white background", (512, 512))
        path = OUT_DIR / "gemini_image.png"
        path.write_bytes(data)
        return f"→ {path}"

    def _openai_1k():
        data = openai_image.generate("a small red circle on white background", (1024, 1024))
        path = OUT_DIR / "openai_image_1k.png"
        path.write_bytes(data)
        return f"→ {path}"

    def _openai_hd():
        data = openai_image.generate("a small red circle on white background", (2048, 2048))
        path = OUT_DIR / "openai_image_hd.png"
        path.write_bytes(data)
        return f"→ {path}"

    def _gemini_text():
        r = gemini_text.analyze(None, "请只回答一个词：晴天用中文怎么说？", _SCHEMA)
        return f"→ {r}"

    def _openai_text():
        r = openai_text.analyze(None, "请只回答一个词：晴天用中文怎么说？", _SCHEMA)
        return f"→ {r}"

    _check("Gemini 生图 (GEMINI_IMAGE_*)", bool(config.GEMINI_IMAGE_API_KEY), _gemini_image)
    _check("OpenAI 生图 1K 池 (OPENAI_IMAGE_1K_*)", bool(config.OPENAI_IMAGE_1K_API_KEY), _openai_1k)
    _check("OpenAI 生图 HD 池 (OPENAI_IMAGE_HD_*)", bool(config.OPENAI_IMAGE_HD_API_KEY), _openai_hd)
    _check("Gemini 文本/视觉理解 (GEMINI_TEXT_*)", bool(config.GEMINI_TEXT_API_KEY), _gemini_text)
    _check("OpenAI 文本/视觉理解 (OPENAI_TEXT_*)", bool(config.OPENAI_TEXT_API_KEY), _openai_text)

    print(f"\n生图产物在 {OUT_DIR}，确认无误后可自行删除。")


if __name__ == "__main__":
    main()
