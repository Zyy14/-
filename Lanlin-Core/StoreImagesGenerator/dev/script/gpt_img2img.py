"""调用 GPT 生图（图生图）的极简脚本：给图片 + prompt，产出一张新图。

199 清理：不再自己拼 httpx 请求 + 读不分池的 OPENAI_IMAGE_API_KEY/_API_BASE
（该配置项已删除，被 OPENAI_IMAGE_{1K,HD}_* 取代），改走
core.ai_providers.openai_image 统一入口——凭据轮换/重试/1K-HD 路由都在 provider
层完成，本脚本只负责读参考图 + 拼 prompt + 落盘。支持传 1~N 张参考图；不传图则
回退纯文生图。

用法：
    python script/gpt_img2img.py -p "把它变成水彩风格" -i ref.png
    python script/gpt_img2img.py -p "融合这两张图" -i a.png b.jpg -o out.png
    python script/gpt_img2img.py -p "一只戴帽子的猫"          # 无参考图 = 文生图

环境变量（.env 或 shell 均可，与主项目共用）：
    OPENAI_IMAGE_1K_API_KEY / OPENAI_IMAGE_1K_API_BASE   1K 池中转站凭据（必配其一）
    OPENAI_IMAGE_HD_API_KEY / OPENAI_IMAGE_HD_API_BASE   HD 池中转站凭据（可选）
    OPENAI_IMAGE_MODEL      默认 gpt-image-2
    OPENAI_IMAGE_SIZE       默认 1024x1024（可用 --size 覆盖，解析为 target_wh）
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image

# 让脚本能 import 到项目根的 config / core
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402
from core.ai_providers import openai_image  # noqa: E402
from core.ai_providers.errors import AIClientError  # noqa: E402


def _parse_size(size: str) -> tuple[int, int]:
    w_str, h_str = size.lower().split("x")
    return int(w_str), int(h_str)


def generate(prompt: str, images: list[str], size: str, out_path: str) -> str:
    valid = [p for p in images if p and Path(p).exists()]
    if len(images) != len(valid):
        missing = [p for p in images if p not in valid]
        print(f"[警告] 以下参考图不存在，已跳过：{missing}", file=sys.stderr)

    ref_images = []
    for p in valid:
        with Image.open(p) as im:
            ref_images.append(im.convert("RGB"))

    target_wh = _parse_size(size or config.OPENAI_IMAGE_SIZE)
    print(f"[请求] model={config.OPENAI_IMAGE_MODEL} target_wh={target_wh} refs={len(ref_images)}")
    data = openai_image.generate(prompt, target_wh, ref_images=ref_images or None)

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_bytes(data)
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser(description="GPT 图生图 / 文生图 极简脚本")
    ap.add_argument("-p", "--prompt", required=True, help="生图提示词")
    ap.add_argument("-i", "--images", nargs="*", default=[], help="参考图路径，可多张；不传则文生图")
    ap.add_argument("-o", "--output", default=None, help="输出路径，默认 script/out/时间戳.png")
    ap.add_argument("-s", "--size", default=None, help="输出尺寸，如 1024x1024；缺省用 config")
    args = ap.parse_args()

    if not (config.OPENAI_IMAGE_1K_API_KEY or config.OPENAI_IMAGE_HD_API_KEY):
        print("[错误] 未配置 OPENAI_IMAGE_1K_API_KEY / OPENAI_IMAGE_HD_API_KEY（.env 或环境变量）", file=sys.stderr)
        sys.exit(1)

    out = args.output or f"script/out/{datetime.now():%Y%m%d_%H%M%S}.png"
    try:
        path = generate(args.prompt, args.images, args.size, out)
    except AIClientError as e:
        print(f"[失败] {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:  # noqa: BLE001
        print(f"[失败] {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"[完成] 已保存到 {path}")


if __name__ == "__main__":
    main()
