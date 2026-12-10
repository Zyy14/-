"""
本地测试脚本 — 测试 StyleAnalyzer 和 StyleWorkflow，不需要启动飞书机器人。

用法：
    # 只做风格分析（不生图）
    python tests/test_workflow.py analyze --ref ./ref1.png --ref ./ref2.png

    # 完整工作流：分析风格 + 批量生成 N 张图
    python tests/test_workflow.py run "提示词" --ref ./ref1.png -n 3
    python tests/test_workflow.py run --ref ./ref1.png --ref ./ref2.png -n 5 --size 1024x1024
    python tests/test_workflow.py run --ref ./ref1.png -n 3 --provider openai_images
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

load_dotenv()

from config.settings import settings
from core.image_generator import ImageGenerator, ImageInput
from core.style_analyzer import StyleAnalyzer
from core.workflow import WorkflowProgress, create_workflow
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


def _load_reference_inputs(ref_paths: list[str] | None) -> list[ImageInput]:
    paths = list(ref_paths or [])
    if not paths:
        print("❌ 请至少提供一张参考图（--ref PATH）")
        sys.exit(1)
    out: list[ImageInput] = []
    for ref_path_str in paths:
        ref_path = Path(ref_path_str)
        if not ref_path.exists():
            print(f"❌ 参考图片不存在: {ref_path_str}")
            sys.exit(1)
        image_bytes = ref_path.read_bytes()
        media_type = _detect_media_type(ref_path_str)
        out.append(ImageInput(image_bytes=image_bytes, media_type=media_type))
    return out


def cmd_analyze(args: argparse.Namespace) -> None:
    reference_images = _load_reference_inputs(args.ref)
    n = len(reference_images)
    analyzer = StyleAnalyzer(settings)
    print(f"开始分析 {n} 张参考图…")
    t0 = time.time()
    for i, img in enumerate(reference_images, start=1):
        desc = analyzer.analyze([img])
        print(f"\n[{i}/{n}]")
        print(desc)
    elapsed = time.time() - t0
    print(f"\n总耗时 {elapsed:.1f}s")


def cmd_run(args: argparse.Namespace) -> None:
    reference_images = _load_reference_inputs(args.ref)
    for ref_path_str, inp in zip(args.ref, reference_images):
        print(
            f"📎 已加载参考图: {ref_path_str} "
            f"({len(inp.image_bytes)} bytes, {inp.media_type})"
        )

    print()
    print("工作流参数摘要：")
    print(f"   prompt      : {args.prompt!r}")
    print(f"   ref 张数    : {len(reference_images)}")
    print(f"   count       : {args.count}")
    print(f"   size        : {args.size or '默认'}")
    print(f"   provider    : {args.provider}")
    print()

    def on_progress(p: WorkflowProgress) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        label = p.stage  # analyzing / expanding / generating
        print(f"[{ts}] [{label}] {p.message} ({p.current}/{p.total})")

    workflow = create_workflow(StyleAnalyzer(settings), ImageGenerator())
    t0 = time.time()
    results = workflow.run(
        reference_images,
        args.prompt,
        args.count,
        size=args.size,
        provider=args.provider,
        on_progress=on_progress,
    )
    elapsed = time.time() - t0

    if not results:
        print("❌ 工作流未返回任何图片")
        sys.exit(1)

    print()
    print("风格分析结果（style_descriptions）：")
    for i, line in enumerate(results[0].style_descriptions, start=1):
        print(f"  [{i}] {line}")
    print()

    if results[0].expanded_prompts:
        print(f"差异化 prompt 列表（共 {len(results[0].expanded_prompts)} 条）：")
        for i, ep in enumerate(results[0].expanded_prompts, start=1):
            print(f"\n  [{i}] {ep}")
        print()
    else:
        print(f"merged_prompt（兜底，所有图相同）：\n{results[0].merged_prompt}")
        print()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts_file = time.strftime("%Y%m%d_%H%M%S")
    saved: list[Path] = []
    for i, r in enumerate(results, start=1):
        out_file = out_dir / f"workflow_{ts_file}_{i}.png"
        out_file.write_bytes(r.image_bytes)
        saved.append(out_file)
        prompt_preview = r.merged_prompt[:60].replace("\n", " ")
        print(f"   [图{i}] prompt: {prompt_preview}…")

    print(f"✅ 完成，总耗时 {elapsed:.1f}s")
    for p in saved:
        print(f"   保存路径 : {p.resolve()}")


def main() -> None:
    setup_logger()
    parser = argparse.ArgumentParser(description="本地测试 StyleAnalyzer / StyleWorkflow")
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="仅风格分析，不生图")
    p_analyze.add_argument(
        "--ref",
        action="append",
        dest="ref",
        metavar="PATH",
        required=True,
        help="参考图路径，可多次传入",
    )

    p_run = sub.add_parser("run", help="分析 + 批量生图")
    p_run.add_argument(
        "prompt",
        nargs="?",
        default="",
        help="用户提示词（可选）",
    )
    p_run.add_argument(
        "--ref",
        action="append",
        dest="ref",
        metavar="PATH",
        required=True,
        help="参考图路径，可多次传入",
    )
    p_run.add_argument(
        "-n",
        "--count",
        type=int,
        default=3,
        metavar="N",
        help="生成张数（1~20，默认 3）",
    )
    p_run.add_argument(
        "--size",
        default=None,
        metavar="WxH",
        help="尺寸，如 1024x1024",
    )
    p_run.add_argument(
        "--provider",
        default="openai_images",
        metavar="NAME",
        help="供应商（默认 openai_images）",
    )
    p_run.add_argument("--out", default="./output/workflow", help="输出目录（默认 ./output/workflow）")

    args = parser.parse_args()

    if args.command == "analyze":
        cmd_analyze(args)
    elif args.command == "run":
        if args.count < 1 or args.count > 20:
            print("❌ -n/--count 须在 1~20 之间")
            sys.exit(1)
        cmd_run(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
