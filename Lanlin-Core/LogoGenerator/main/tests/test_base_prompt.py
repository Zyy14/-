"""
测试：直接用 prompt_library.json 里的 prompt 生成图片，验证原始词库质量。

用法：
  python tests/test_base_prompt.py                    # 随机抽 5 条（排除 single_character_animal）
  python tests/test_base_prompt.py --count 10         # 抽 10 条
  python tests/test_base_prompt.py --all-categories   # 包含 single_character_animal
  python tests/test_base_prompt.py --category ghost_blob  # 只测某个类别
  python tests/test_base_prompt.py --provider openai_official  # 指定供应商
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))

from dotenv import load_dotenv
load_dotenv()

from core.image_generator import ImageGenerator

_LIBRARY_FILE = _ROOT / "logo_workflow" / "prompt_library.json"
_OUT_DIR = _ROOT / "output" / "test_base_prompt"


def main():
    parser = argparse.ArgumentParser(description="直接用 prompt_library 生图测试")
    parser.add_argument("--count", type=int, default=5, help="抽取条数（默认5）")
    parser.add_argument("--all-categories", action="store_true", help="包含 single_character_animal")
    parser.add_argument("--category", default=None, help="只测指定类别")
    parser.add_argument("--provider", default="openai_images", help="图像供应商（默认 openai_images）")
    parser.add_argument("--size", default="1024x1024", help="图片尺寸（默认 1024x1024）")
    args = parser.parse_args()

    library = json.loads(_LIBRARY_FILE.read_text(encoding="utf-8"))
    categories = library.get("categories", {})

    # 构建候选池
    exclude = set() if args.all_categories else {"single_character_animal"}
    pool: list[dict] = []
    for cat, entries in categories.items():
        if args.category and cat != args.category:
            continue
        if cat in exclude:
            continue
        for e in entries:
            pool.append({"category": cat, **e})

    if not pool:
        print(f"❌ 没有可用条目（category={args.category}, exclude={exclude}）")
        sys.exit(1)

    count = min(args.count, len(pool))
    samples = random.sample(pool, count)

    _OUT_DIR.mkdir(parents=True, exist_ok=True)
    run_id = time.strftime("%Y%m%d_%H%M%S")
    run_dir = _OUT_DIR / run_id
    run_dir.mkdir()

    print(f"🎨 测试：直接用 prompt_library 生图")
    print(f"   供应商 : {args.provider}")
    print(f"   尺寸   : {args.size}")
    print(f"   条数   : {count} / {len(pool)} 可用")
    print(f"   输出   : {run_dir}\n")

    gen = ImageGenerator()
    results = []

    for i, sample in enumerate(samples, start=1):
        cat = sample["category"]
        prompt = sample["prompt"]
        source = sample.get("source", "unknown")
        filename = f"{i:02d}_{cat}.png"

        print(f"[{i:2d}/{count}] 类别: {cat}")
        print(f"         来源: {source}")
        print(f"         prompt: {prompt[:80]}...")

        t0 = time.time()
        try:
            result = gen.generate(prompt, size=args.size, n=1, provider=args.provider)
            elapsed = time.time() - t0
            img_path = run_dir / filename
            img_path.write_bytes(result.image_bytes)
            print(f"         ✅ {elapsed:.1f}s → {filename}\n")
            results.append({"idx": i, "category": cat, "source": source, "file": filename, "prompt": prompt, "ok": True})
        except Exception as e:
            elapsed = time.time() - t0
            print(f"         ❌ {elapsed:.1f}s 失败: {e}\n")
            results.append({"idx": i, "category": cat, "source": source, "file": filename, "prompt": prompt, "ok": False, "error": str(e)})

    # 写 summary
    summary_file = run_dir / "summary.json"
    summary_file.write_text(json.dumps({
        "run_id": run_id,
        "provider": args.provider,
        "size": args.size,
        "total": count,
        "success": sum(1 for r in results if r["ok"]),
        "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    success = sum(1 for r in results if r["ok"])
    print(f"✅ 完成：{success}/{count} 张成功")
    print(f"   目录: {run_dir}")
    print(f"   摘要: {summary_file}")


if __name__ == "__main__":
    main()
