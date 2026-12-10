"""测各 OpenAI 生图中转站「请求超 1K 尺寸时，原始返回是否真的超过 1K」。

只打 OPENAI_IMAGE_1K_* / OPENAI_IMAGE_HD_*（含 _2/_3），每家只生一张，不走 resize。
默认请求 1456x3152（collage 竖屏常用档）。用法：

    .venv/bin/python scripts/probe_openai_image_sizes.py
    .venv/bin/python scripts/probe_openai_image_sizes.py 2048x2048
"""
from __future__ import annotations

import io
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from core.ai_providers.openai_image import _request_once  # noqa: E402
from core.ai_providers.relay_pool import load_credentials_from_env  # noqa: E402

PROMPT = "a small red circle on a plain white background, minimalist"
DEFAULT_SIZE = "1456x3152"
_1K_PIXELS = 1536 * 1024


def main() -> None:
    size = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SIZE
    print(f"请求 {size}，看原始返回像素是否超过 1K（{ _1K_PIXELS/1e6:.2f}MP）\n")
    any_cred = False
    for prefix, name in (("OPENAI_IMAGE_1K", "1K 池"), ("OPENAI_IMAGE_HD", "HD 池")):
        creds = load_credentials_from_env(prefix)
        for cred in creds:
            any_cred = True
            host = urlparse(cred.api_base).netloc or cred.api_base
            t0 = time.time()
            try:
                items = _request_once(cred, PROMPT, size, None, None, 1)
                im = Image.open(io.BytesIO(items[0]))
                w, h = im.size
                over = (w * h) > _1K_PIXELS or max(w, h) > 1536
                flag = "超过1K" if over else "没有超过1K"
                print(f"{name} · {host} · {cred.label}")
                print(f"  实际 {w}x{h}  ({w*h/1e6:.2f}MP)  {flag}  {time.time()-t0:.1f}s\n")
            except Exception as exc:  # noqa: BLE001 - 烟测脚本故意兜底
                print(f"{name} · {host} · {cred.label}")
                print(f"  失败 {type(exc).__name__}: {str(exc)[:200]}  {time.time()-t0:.1f}s\n")
    if not any_cred:
        print("未配置 OPENAI_IMAGE_1K_* / OPENAI_IMAGE_HD_*。")


if __name__ == "__main__":
    main()
