#!/usr/bin/env python3
"""
美女图标准化工作流 CLI

功能：
- 批量生成：输入美女图 + 主题，生成正面微笑的标准化图片
- 审核标记：标记优质结果，积累反馈词库
- 配置管理：编辑 prompt 模板
"""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from config.settings import Settings
from core.app_scene_generator import get_app_scene_generator
from core.image_generator import ImageGenerator, ImageInput
from utils.logger import logger

# 数据目录
BEAUTY_WORKFLOW_DIR = Path(__file__).parent / "beauty_workflow"
PROMPT_TEMPLATES_FILE = BEAUTY_WORKFLOW_DIR / "prompt_templates.json"
FEEDBACK_LIBRARY_FILE = BEAUTY_WORKFLOW_DIR / "feedback_library.json"
OUTPUT_DIR = Path(__file__).parent / "output" / "beauty_sessions"

# 创建必要目录
BEAUTY_WORKFLOW_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def load_prompt_templates() -> dict[str, Any]:
    """加载 prompt 模板配置"""
    if not PROMPT_TEMPLATES_FILE.exists():
        raise FileNotFoundError(f"配置文件不存在: {PROMPT_TEMPLATES_FILE}")
    with open(PROMPT_TEMPLATES_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_prompt_templates(data: dict[str, Any]) -> None:
    """保存 prompt 模板配置"""
    with open(PROMPT_TEMPLATES_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_feedback_library() -> dict[str, Any]:
    """加载反馈词库"""
    if not FEEDBACK_LIBRARY_FILE.exists():
        return {"themes": {}}
    with open(FEEDBACK_LIBRARY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_feedback_library(data: dict[str, Any]) -> None:
    """保存反馈词库"""
    with open(FEEDBACK_LIBRARY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def build_prompt(
    theme: Optional[str] = None,
    custom_prompt: Optional[str] = None,
    raw_prompt: Optional[str] = None,
    extra: Optional[str] = None,
) -> tuple[str, dict[str, Optional[str]]]:
    """
    构造最终 prompt

    返回: (final_prompt, custom_parts)
    - final_prompt: 最终完整 prompt
    - custom_parts: 各部分拆解（用于 session 记录）
    """
    if raw_prompt:
        return raw_prompt, {"base": None, "theme": None, "extra": None, "raw": raw_prompt}

    config = load_prompt_templates()
    base = config["base_prompt"]["content"]

    if custom_prompt:
        theme_part = custom_prompt
        theme_name = "custom"
    elif theme and theme in config["themes"]:
        theme_config = config["themes"][theme]
        if not theme_config.get("enabled", True):
            raise ValueError(f"主题 [{theme}] 已禁用")
        theme_part = theme_config["prompt"]
        theme_name = theme
    else:
        theme_part = ""
        theme_name = None

    parts = [base, theme_part]
    if extra:
        parts.append(extra)

    final_prompt = " ".join(p for p in parts if p)

    custom_parts = {
        "base": base,
        "theme": theme_part if theme_part else None,
        "extra": extra,
        "raw": None
    }

    return final_prompt, custom_parts


def generate_session_id() -> str:
    """生成 session ID"""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def cmd_generate(args: argparse.Namespace) -> None:
    """批量生成命令"""
    # 支持单文件或目录
    input_files = []
    if hasattr(args, 'input_file') and args.input_file:
        input_path = Path(args.input_file)
        if not input_path.exists():
            logger.error(f"输入文件不存在: {input_path}")
            sys.exit(1)
        input_files = [input_path]
    else:
        input_dir = Path(args.input_dir)
        if not input_dir.exists():
            logger.error(f"输入目录不存在: {input_dir}")
            sys.exit(1)
        # 收集图片文件
        for ext in ["*.jpg", "*.jpeg", "*.png", "*.webp"]:
            input_files.extend(input_dir.glob(ext))

    if not input_files:
        logger.error("未找到图片文件")
        sys.exit(1)

    logger.info(f"找到 {len(input_files)} 张图片")

    # 构造 prompt
    try:
        final_prompt, custom_parts = build_prompt(
            theme=args.theme,
            custom_prompt=args.custom_prompt,
            raw_prompt=args.raw_prompt,
            extra=args.extra
        )
    except Exception as e:
        logger.error(f"构造 prompt 失败: {e}")
        sys.exit(1)

    logger.info(f"最终 Prompt:\n{final_prompt}\n")

    # 创建 session 目录
    session_id = generate_session_id()
    session_dir = OUTPUT_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    # 复制原图到 session/input/
    input_backup_dir = session_dir / "input"
    input_backup_dir.mkdir(exist_ok=True)

    # 初始化 session 数据
    session_data = {
        "session_id": session_id,
        "created_at": datetime.now().isoformat(),
        "theme": args.theme,
        "provider": args.provider,
        "prompt_parts": custom_parts,
        "final_prompt": final_prompt,
        "images": []
    }

    # 初始化生成器
    generator = ImageGenerator()

    # 验证 n 参数
    n_images = max(1, min(args.n, 10))
    if n_images != args.n:
        logger.warning(f"参数 --n 已调整为合法范围: {n_images} (原值: {args.n})")

    # 批量生成
    for idx, img_file in enumerate(input_files, start=1):
        logger.info(f"\n{'='*60}")
        logger.info(f"处理 [{idx}/{len(input_files)}]: {img_file.name}")
        logger.info(f"{'='*60}")

        # 复制原图
        original_backup = input_backup_dir / img_file.name
        shutil.copy2(img_file, original_backup)

        # 生成图片
        try:
            logger.info(f"开始调用图片生成: provider={args.provider}, size=1024x1024, n={n_images}")
            logger.info(f"参考图: {img_file.name} ({len(img_file.read_bytes())} bytes)")

            result = generator.generate(
                prompt=final_prompt,
                size="1024x1024",
                n=n_images,
                provider=args.provider,
                reference_images=[ImageInput(image_bytes=img_file.read_bytes())]
            )

            if result.images:
                for variant_idx, img_bytes in enumerate(result.images, start=1):
                    # 第一张不带后缀，后续张带 _2, _3...
                    if variant_idx == 1:
                        image_id = f"beauty_{idx:03d}"
                        output_file = session_dir / f"{image_id}.png"
                    else:
                        image_id = f"beauty_{idx:03d}_{variant_idx}"
                        output_file = session_dir / f"{image_id}.png"

                    output_file.write_bytes(img_bytes)
                    logger.info(f"✓ 生成成功 [{variant_idx}/{len(result.images)}]: {output_file}")

                    session_data["images"].append({
                        "id": image_id,
                        "file": output_file.name,
                        "original_file": img_file.name,
                        "variant_index": variant_idx,
                        "prompt": final_prompt,
                        "approved": False,
                        "note": ""
                    })
            else:
                logger.error(f"✗ 生成失败: 无返回数据")
                logger.error(f"result 对象: {result}")

        except Exception as e:
            logger.opt(exception=True).error("✗ 生成失败: {}", str(e))
            continue

    # 保存 session.json
    session_file = session_dir / "session.json"
    with open(session_file, "w", encoding="utf-8") as f:
        json.dump(session_data, f, ensure_ascii=False, indent=2)

    logger.info(f"\n{'='*60}")
    logger.info(f"✓ 完成！Session ID: {session_id}")
    logger.info(f"  输出目录: {session_dir}")
    logger.info(f"  成功生成: {len(session_data['images'])} 张")
    logger.info(f"{'='*60}")


def cmd_generate_from_app(args: argparse.Namespace) -> None:
    """根据 App 描述自动生成场景并批量生成图片"""
    # 收集输入文件
    input_files = []
    if hasattr(args, 'input_file') and args.input_file:
        input_path = Path(args.input_file)
        if not input_path.exists():
            logger.error(f"输入文件不存在: {input_path}")
            sys.exit(1)
        input_files = [input_path]
    else:
        input_dir = Path(args.input_dir)
        if not input_dir.exists():
            logger.error(f"输入目录不存在: {input_dir}")
            sys.exit(1)
        for ext in ["*.jpg", "*.jpeg", "*.png", "*.webp"]:
            input_files.extend(input_dir.glob(ext))

    if not input_files:
        logger.error("未找到图片文件")
        sys.exit(1)

    logger.info(f"找到 {len(input_files)} 张图片")

    # 生成候选场景并随机选择
    settings = Settings()
    scene_gen = get_app_scene_generator(settings)

    try:
        candidate_scenes, selected_scene = scene_gen.pick_random_scene(
            args.app_description, num_scenes=args.num_scenes
        )
    except Exception as e:
        logger.error(f"场景生成失败: {e}", exc_info=True)
        sys.exit(1)

    # 构造最终 prompt: base_prompt + 场景 prompt + extra
    config = load_prompt_templates()
    base = config["base_prompt"]["content"]
    scene_prompt = selected_scene["prompt"]

    parts = [base, scene_prompt]
    if args.extra:
        parts.append(args.extra)
    final_prompt = " ".join(p for p in parts if p)

    logger.info(f"\n选中场景: {selected_scene['name']}")
    logger.info(f"场景理由: {selected_scene.get('rationale', '')}")
    logger.info(f"最终 Prompt:\n{final_prompt}\n")

    # 创建 session 目录
    session_id = generate_session_id()
    session_dir = OUTPUT_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    input_backup_dir = session_dir / "input"
    input_backup_dir.mkdir(exist_ok=True)

    # 初始化 session 数据
    session_data = {
        "session_id": session_id,
        "created_at": datetime.now().isoformat(),
        "source_type": "app_description",
        "app_description": args.app_description,
        "provider": args.provider,
        "num_scenes_requested": args.num_scenes,
        "candidate_scenes": candidate_scenes,
        "selected_scene_id": selected_scene["scene_id"],
        "final_prompt": final_prompt,
        "images": []
    }

    # 初始化生成器
    generator = ImageGenerator()

    # 验证 n 参数
    n_images = max(1, min(args.n, 10))
    if n_images != args.n:
        logger.warning(f"参数 --n 已调整为合法范围: {n_images} (原值: {args.n})")

    # 批量生成
    for idx, img_file in enumerate(input_files, start=1):
        logger.info(f"\n{'='*60}")
        logger.info(f"处理 [{idx}/{len(input_files)}]: {img_file.name}")
        logger.info(f"{'='*60}")

        # 复制原图
        original_backup = input_backup_dir / img_file.name
        shutil.copy2(img_file, original_backup)

        # 生成图片
        try:
            logger.info(f"开始调用图片生成: provider={args.provider}, size=1024x1024, n={n_images}")
            logger.info(f"参考图: {img_file.name} ({len(img_file.read_bytes())} bytes)")

            result = generator.generate(
                prompt=final_prompt,
                size="1024x1024",
                n=n_images,
                provider=args.provider,
                reference_images=[ImageInput(image_bytes=img_file.read_bytes())]
            )

            if result.images:
                for variant_idx, img_bytes in enumerate(result.images, start=1):
                    if variant_idx == 1:
                        image_id = f"beauty_{idx:03d}"
                        output_file = session_dir / f"{image_id}.png"
                    else:
                        image_id = f"beauty_{idx:03d}_{variant_idx}"
                        output_file = session_dir / f"{image_id}.png"

                    output_file.write_bytes(img_bytes)
                    logger.info(f"✓ 生成成功 [{variant_idx}/{len(result.images)}]: {output_file}")

                    session_data["images"].append({
                        "id": image_id,
                        "file": output_file.name,
                        "original_file": img_file.name,
                        "scene_id": selected_scene["scene_id"],
                        "variant_index": variant_idx,
                        "prompt": final_prompt,
                        "approved": False,
                        "note": ""
                    })
            else:
                logger.error(f"✗ 生成失败: 无返回数据")
                logger.error(f"result 对象: {result}")

        except Exception as e:
            logger.opt(exception=True).error("✗ 生成失败: {}", str(e))
            continue

    # 保存 session.json
    session_file = session_dir / "session.json"
    with open(session_file, "w", encoding="utf-8") as f:
        json.dump(session_data, f, ensure_ascii=False, indent=2)

    logger.info(f"\n{'='*60}")
    logger.info(f"✓ 完成！Session ID: {session_id}")
    logger.info(f"  输出目录: {session_dir}")
    logger.info(f"  选中场景: {selected_scene['name']}")
    logger.info(f"  成功生成: {len(session_data['images'])} 张")
    logger.info(f"{'='*60}")


def cmd_approve(args: argparse.Namespace) -> None:
    """审核标记命令"""
    session_dir = OUTPUT_DIR / args.session
    session_file = session_dir / "session.json"

    if not session_file.exists():
        logger.error(f"Session 不存在: {args.session}")
        sys.exit(1)

    with open(session_file, "r", encoding="utf-8") as f:
        session_data = json.load(f)

    # 解析 ID 列表
    if args.ids.lower() == "all":
        target_ids = [img["id"] for img in session_data["images"]]
    else:
        target_indices = [int(x.strip()) for x in args.ids.split(",")]
        target_ids = [f"beauty_{i:03d}" for i in target_indices]

    # 标记 approved
    approved_count = 0
    for img in session_data["images"]:
        if img["id"] in target_ids:
            img["approved"] = True
            approved_count += 1

    # 保存 session
    with open(session_file, "w", encoding="utf-8") as f:
        json.dump(session_data, f, ensure_ascii=False, indent=2)

    logger.info(f"✓ 已标记 {approved_count} 张为 approved")

    # 更新反馈词库
    if approved_count > 0:
        feedback_lib = load_feedback_library()
        theme = session_data.get("theme", "custom")

        if theme not in feedback_lib["themes"]:
            feedback_lib["themes"][theme] = {"approved_prompts": []}

        for img in session_data["images"]:
            if img["approved"]:
                feedback_entry = {
                    "session_id": session_data["session_id"],
                    "image_id": img["id"],
                    "prompt": img["prompt"],
                    "approved_at": datetime.now().isoformat()
                }
                feedback_lib["themes"][theme]["approved_prompts"].append(feedback_entry)

        save_feedback_library(feedback_lib)
        logger.info(f"✓ 反馈词库已更新")


def cmd_list(args: argparse.Namespace) -> None:
    """列出所有 session"""
    sessions = sorted(OUTPUT_DIR.glob("*/session.json"), reverse=True)

    if not sessions:
        logger.info("暂无 session")
        return

    logger.info(f"\n共 {len(sessions)} 个 session:\n")

    for session_file in sessions:
        with open(session_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        session_id = data["session_id"]
        created_at = data["created_at"]
        theme = data.get("theme", "N/A")
        total = len(data["images"])
        approved = sum(1 for img in data["images"] if img["approved"])

        logger.info(f"  [{session_id}]")
        logger.info(f"    时间: {created_at}")
        logger.info(f"    主题: {theme}")
        logger.info(f"    图片: {total} 张 (approved: {approved})")
        logger.info("")


def cmd_config(args: argparse.Namespace) -> None:
    """配置管理命令"""
    if args.config_action == "show":
        config = load_prompt_templates()
        logger.info("\n当前配置:\n")
        logger.info(json.dumps(config, ensure_ascii=False, indent=2))

    elif args.config_action == "set-base":
        config = load_prompt_templates()
        config["base_prompt"]["content"] = args.value
        save_prompt_templates(config)
        logger.info("✓ 基础 prompt 已更新")

    elif args.config_action == "add-theme":
        config = load_prompt_templates()
        theme_id = args.theme_id
        theme_prompt = args.value

        if theme_id in config["themes"]:
            logger.error(f"主题 [{theme_id}] 已存在，请使用 edit-theme 修改")
            sys.exit(1)

        config["themes"][theme_id] = {
            "name": args.theme_name or theme_id,
            "prompt": theme_prompt,
            "enabled": True
        }
        save_prompt_templates(config)
        logger.info(f"✓ 主题 [{theme_id}] 已添加")

    elif args.config_action == "edit-theme":
        config = load_prompt_templates()
        theme_id = args.theme_id

        if theme_id not in config["themes"]:
            logger.error(f"主题 [{theme_id}] 不存在")
            sys.exit(1)

        config["themes"][theme_id]["prompt"] = args.value
        save_prompt_templates(config)
        logger.info(f"✓ 主题 [{theme_id}] 已更新")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="美女图标准化工作流",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # generate 命令
    gen_parser = subparsers.add_parser("generate", help="批量生成")
    input_group = gen_parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument("--input-dir", help="输入图片目录")
    input_group.add_argument("--input-file", help="输入单张图片")
    gen_parser.add_argument("--theme", help="主题 ID（如 coffee）")
    gen_parser.add_argument("--custom-prompt", help="自定义主题 prompt（覆盖主题）")
    gen_parser.add_argument("--raw-prompt", help="完全自定义 prompt（不加 base）")
    gen_parser.add_argument("--extra", help="额外修饰词")
    gen_parser.add_argument("--provider", default="openai_images_edits", help="供应商（默认 openai_images_edits）")
    gen_parser.add_argument("--n", type=int, default=1, help="每张原图生成变体数量（1-10，默认 1）")
    gen_parser.set_defaults(func=cmd_generate)

    # generate-from-app 命令
    app_parser = subparsers.add_parser(
        "generate-from-app",
        help="根据 App 描述自动生成场景并生图"
    )
    app_input_group = app_parser.add_mutually_exclusive_group(required=True)
    app_input_group.add_argument("--input-dir", help="输入图片目录")
    app_input_group.add_argument("--input-file", help="输入单张图片")
    app_parser.add_argument("--app-description", required=True, help="App 文本描述")
    app_parser.add_argument("--num-scenes", type=int, default=3, help="生成候选场景数量（默认 3，随机选 1 个使用）")
    app_parser.add_argument("--extra", help="额外修饰词")
    app_parser.add_argument("--provider", default="openai_images_edits", help="供应商（默认 openai_images_edits）")
    app_parser.add_argument("--n", type=int, default=1, help="每张原图生成变体数量（1-10，默认 1）")
    app_parser.set_defaults(func=cmd_generate_from_app)

    # approve 命令
    approve_parser = subparsers.add_parser("approve", help="审核标记")
    approve_parser.add_argument("--session", required=True, help="Session ID")
    approve_parser.add_argument("--ids", required=True, help="图片 ID（如 1,3,5 或 all）")
    approve_parser.set_defaults(func=cmd_approve)

    # list 命令
    list_parser = subparsers.add_parser("list", help="列出所有 session")
    list_parser.set_defaults(func=cmd_list)

    # config 命令
    config_parser = subparsers.add_parser("config", help="配置管理")
    config_subparsers = config_parser.add_subparsers(dest="config_action", required=True)

    config_subparsers.add_parser("show", help="显示当前配置")

    set_base_parser = config_subparsers.add_parser("set-base", help="设置基础 prompt")
    set_base_parser.add_argument("value", help="新的基础 prompt")

    add_theme_parser = config_subparsers.add_parser("add-theme", help="添加新主题")
    add_theme_parser.add_argument("theme_id", help="主题 ID")
    add_theme_parser.add_argument("value", help="主题 prompt")
    add_theme_parser.add_argument("--theme-name", help="主题显示名称")

    edit_theme_parser = config_subparsers.add_parser("edit-theme", help="编辑主题")
    edit_theme_parser.add_argument("theme_id", help="主题 ID")
    edit_theme_parser.add_argument("value", help="新的主题 prompt")

    config_parser.set_defaults(func=cmd_config)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
