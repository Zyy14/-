"""调用 GPT 生图（图生图）的极简脚本：给图片 + prompt，产出一张新图。

复用项目 config 的凭据（OPENAI_IMAGE_API_KEY / _API_BASE / _MODEL / _SIZE /
_QUALITY），走 OpenAI Images 的 /images/edits（multipart）端点。支持传 1~N 张
参考图；不传图则回退 /images/generations 纯文生图。

用法：
    python script/gpt_img2img.py -p "把它变成水彩风格" -i ref.png
    python script/gpt_img2img.py -p "融合这两张图" -i a.png b.jpg -o out.png
    python script/gpt_img2img.py -p "一只戴帽子的猫"          # 无参考图 = 文生图

环境变量（.env 或 shell 均可，与主项目共用）：
    OPENAI_IMAGE_API_KEY    必填，渠道 key
    OPENAI_IMAGE_API_BASE   默认 https://api.openai.com/v1（可指向本地/中转）
    OPENAI_IMAGE_MODEL      默认 gpt-image-1
    OPENAI_IMAGE_SIZE       默认 1024x1024（可用 --size 覆盖）
    OPENAI_IMAGE_QUALITY    默认 high
"""
from __future__ import annotations

import argparse
import base64
import sys
from datetime import datetime
from pathlib import Path

import httpx

# 让脚本能 import 到项目根的 config
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

_EXT_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def _parse_image_bytes(data: dict) -> bytes:
    """从 Images API 响应里取第一张图的原始字节（兼容 b64_json 与 url 两种返回）。"""
    items = (data or {}).get("data") or []
    if not items:
        raise RuntimeError(f"响应无图片数据：{str(data)[:500]}")
    first = items[0]
    if first.get("b64_json"):
        return base64.b64decode(first["b64_json"])
    if first.get("url"):
        with httpx.Client(timeout=120) as client:
            return client.get(first["url"]).content
    raise RuntimeError(f"响应格式无法解析：{str(first)[:500]}")


def generate(prompt: str, images: list[str], size: str, out_path: str) -> str:
    base = config.OPENAI_IMAGE_API_BASE.rstrip("/")
    headers = {"Authorization": f"Bearer {config.OPENAI_IMAGE_API_KEY}"}
    payload = {
        "model": config.OPENAI_IMAGE_MODEL,
        "prompt": prompt,
        "size": size or config.OPENAI_IMAGE_SIZE,
        "n": "1",
        "output_format": "png",
        "quality": config.OPENAI_IMAGE_QUALITY,
    }

    valid = [p for p in images if p and Path(p).exists()]
    if len(images) != len(valid):
        missing = [p for p in images if p not in valid]
        print(f"[警告] 以下参考图不存在，已跳过：{missing}", file=sys.stderr)

    with httpx.Client(timeout=180) as client:
        if valid:
            # 有参考图 → 图生图。多图用数组字段名 image[]，单图用 image（两种渠道都兼容）。
            field = "image[]" if len(valid) > 1 else "image"
            files = []
            for i, ref in enumerate(valid):
                ext = Path(ref).suffix.lower()
                mime = _EXT_TO_MIME.get(ext, "image/png")
                files.append((field, (f"ref_{i}{ext or '.png'}", Path(ref).read_bytes(), mime)))
            url = f"{base}/images/edits"
            print(f"[请求] {url}  model={payload['model']} size={payload['size']} refs={len(files)}")
            resp = client.post(url, headers=headers, data=payload, files=files)
        else:
            # 无参考图 → 纯文生图
            url = f"{base}/images/generations"
            print(f"[请求] {url}  model={payload['model']} size={payload['size']} refs=0")
            resp = client.post(url, headers={**headers, "Content-Type": "application/json"}, json=payload)

    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:800]}")

    img_bytes = _parse_image_bytes(resp.json())
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_bytes(img_bytes)
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser(description="GPT 图生图 / 文生图 极简脚本")
    ap.add_argument("-p", "--prompt", required=True, help="生图提示词")
    ap.add_argument("-i", "--images", nargs="*", default=[], help="参考图路径，可多张；不传则文生图")
    ap.add_argument("-o", "--output", default=None, help="输出路径，默认 script/out/时间戳.png")
    ap.add_argument("-s", "--size", default=None, help="输出尺寸，如 1024x1024；缺省用 config")
    args = ap.parse_args()

    if not config.OPENAI_IMAGE_API_KEY:
        print("[错误] 未配置 OPENAI_IMAGE_API_KEY（.env 或环境变量）", file=sys.stderr)
        sys.exit(1)

    out = args.output or f"script/out/{datetime.now():%Y%m%d_%H%M%S}.png"
    try:
        path = generate(args.prompt, args.images, args.size, out)
    except Exception as e:  # noqa: BLE001
        print(f"[失败] {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"[完成] 已保存到 {path}")


if __name__ == "__main__":
    main()
