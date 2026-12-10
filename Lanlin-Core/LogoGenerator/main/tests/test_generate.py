"""
本地测试脚本 — 直接调用 ImageGenerator，不需要启动飞书机器人。

用法：
    # 文字生图（默认 1024x1024）
    python tests/test_generate.py "一只橙色的猫坐在窗台上"

    # 指定尺寸
    python tests/test_generate.py "一只橙色的猫坐在窗台上" --size 1536x1024

    # 参考图生图（多张参考图）
    python tests/test_generate.py "融合风格" --ref ./a.png --ref ./b.png

    # 一次生成多张（若上游只返回 1 张，则只保存 1 张）
    python tests/test_generate.py "五个不同吉祥物" -n 5

    # 指定供应商（与 .env 中 IMAGE_PROVIDER 无关，便于本地对比）
    python tests/test_generate.py "..." --ref a.png --provider openai_images_edits
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from core.image_generator import ImageGenerator, ImageInput
from utils.logger import setup_logger


def _detect_media_type(path: str) -> str:
    ext = Path(path).suffix.lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }.get(ext, "image/jpeg")


def main() -> None:
    setup_logger()

    parser = argparse.ArgumentParser(description="本地测试 ImageGenerator")
    parser.add_argument("prompt", help="图片描述文字")
    parser.add_argument("--size", default=None, help="尺寸，如 1536x1024（默认使用配置中的尺寸）")
    parser.add_argument(
        "--ref",
        action="append",
        default=None,
        metavar="PATH",
        help="参考图片路径，可多次传入（如 --ref a.png --ref b.jpg）",
    )
    parser.add_argument(
        "-n",
        "--count",
        type=int,
        default=1,
        metavar="N",
        help="一次生成的张数（1~10，>1 时请求里会带 image_generation 的 n；实际张数以接口返回为准）",
    )
    parser.add_argument(
        "--provider",
        default=None,
        metavar="NAME",
        help="供应商：responses | openai_images | openai_images_edits（及 dmx_edits 等别名）；默认用 .env 的 IMAGE_PROVIDER",
    )
    parser.add_argument("--out", default="./output/generate", help="输出目录（默认 ./output/generate）")
    args = parser.parse_args()

    if args.count < 1 or args.count > 10:
        print("❌ -n/--count 须在 1~10 之间")
        sys.exit(1)

    # 准备输出目录
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 加载参考图（可选，支持多张）
    reference_images: list[ImageInput] = []
    for ref_path_str in (args.ref or []):
        ref_path = Path(ref_path_str)
        if not ref_path.exists():
            print(f"❌ 参考图片不存在: {ref_path_str}")
            sys.exit(1)
        image_bytes = ref_path.read_bytes()
        media_type = _detect_media_type(ref_path_str)
        reference_images.append(ImageInput(image_bytes=image_bytes, media_type=media_type))
        print(f"📎 已加载参考图: {ref_path_str} ({len(image_bytes)} bytes, {media_type})")

    print(f"🎨 开始生图...")
    print(f"   prompt : {args.prompt}")
    print(f"   size   : {args.size or '默认'}")
    print(f"   count  : {args.count}")
    print(f"   ref    : {len(reference_images)} 张" if reference_images else "   ref    : 无")
    if args.provider:
        print(f"   provider: {args.provider}")
    print()

    gen = ImageGenerator()

    t0 = time.time()
    try:
        result = gen.generate(
            args.prompt,
            size=args.size,
            n=args.count,
            provider=args.provider,
            reference_images=reference_images if reference_images else None,
        )
    except Exception as e:
        print(f"\n❌ 生图失败: {e}")
        sys.exit(1)

    elapsed = time.time() - t0

    # 保存图片（可能多张）
    ts = time.strftime("%Y%m%d_%H%M%S")
    saved: list[Path] = []
    for i, img_bytes in enumerate(result.images, start=1):
        suffix = f"_{i}" if len(result.images) > 1 else ""
        out_file = out_dir / f"gen_{ts}{suffix}.{result.format}"
        out_file.write_bytes(img_bytes)
        saved.append(out_file)

    print(f"\n✅ 生图成功！耗时 {elapsed:.1f}s，共 {len(result.images)} 张")
    if args.count > len(result.images):
        print(
            f"   ⚠️  请求 n={args.count}，接口实际返回 {len(result.images)} 张"
        )
    print(f"   原始尺寸 : {result.original_size}")
    print(f"   输出尺寸 : {result.target_size}")
    for p in saved:
        print(f"   保存路径 : {p.resolve()} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
