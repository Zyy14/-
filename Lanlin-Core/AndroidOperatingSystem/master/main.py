#!/usr/bin/env python3
"""
证件信息自动化提取工具
------------------------
遍历料子文件夹，识别身份证（正/反面）和营业执照，
提取结构化数据，原地整理为 GGT-xx 文件夹，导出为 Excel。
"""

import argparse
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# 注册 HEIC 格式支持（需要在任何 PIL 操作之前）
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass

from blacklist import Blacklist
from compressor import (
    format_zip_name,
    organize_person_folder,
    parse_zip_input,
    person_folder_label,
)
from exporter import export_to_excel
from ocr_client import OcrClient
from processor import PersonProcessor, PersonData

logger = logging.getLogger(__name__)

# 默认料子目录（相对项目根）
DEFAULT_DATA_DIR = "料子资源"


# ------------------------------------------------------------------ #
#  配置日志
# ------------------------------------------------------------------ #

def setup_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s [%(levelname)-7s] %(message)s"
    datefmt = "%H:%M:%S"
    logging.basicConfig(level=level, format=fmt, datefmt=datefmt)


# ------------------------------------------------------------------ #
#  打印摘要
# ------------------------------------------------------------------ #

def print_summary(results: list[PersonData]):
    total = len(results)
    complete = sum(
        1 for r in results
        if r.name and r.valid_period and r.credit_code and not r.anomaly
    )
    empty = sum(1 for r in results if r.anomaly.startswith("空文件夹"))
    too_few = sum(1 for r in results if "仅" in r.anomaly and "张图片" in r.anomaly)
    incomplete = sum(1 for r in results if "料子不全" in r.anomaly)
    no_front = sum(1 for r in results if "身份证正面" in r.anomaly)
    no_back = sum(1 for r in results if "身份证背面" in r.anomaly)
    no_biz = sum(1 for r in results if "营业执照" in r.anomaly)
    expired = sum(1 for r in results if r.is_expired)
    near_expiry = sum(1 for r in results if r.is_near_expiry)
    anomaly = sum(1 for r in results if r.anomaly)
    blacklist_hit = sum(1 for r in results if "严重重复" in r.anomaly)
    severe = sum(1 for r in results if "严重重复" in r.anomaly)
    name_mismatch = sum(1 for r in results if "法人与身份证姓名不符" in r.anomaly)
    multi_co_bad = sum(1 for r in results if "一人多公司异常" in r.anomaly)

    print()
    print("=" * 56)
    print("  处理完成！")
    print("=" * 56)
    print(f"  总人数:         {total}")
    print(f"  完整可用:       {complete}")
    print(f"  空文件夹:       {empty}")
    print(f"  图片数不足:     {too_few}")
    print(f"  料子不全:       {incomplete}")
    print(f"  缺身份证正面:   {no_front}")
    print(f"  缺身份证背面:   {no_back}")
    print(f"  缺营业执照:     {no_biz}")
    print(f"  身份证已过期:   {expired}")
    print(f"  临近过期(6月):  {near_expiry}")
    print(f"  严重重复:       {severe}")
    print(f"  法人姓名不符:   {name_mismatch}")
    print(f"  一人多公司异常: {multi_co_bad}")
    print(f"  查重命中:       {blacklist_hit}")
    print(f"  存在异常:       {anomaly}")
    print("=" * 56)

    if severe > 0 or name_mismatch > 0 or multi_co_bad > 0:
        print()
        print("  ⚠ 查重/法人核对详情：")
        for r in results:
            if any(k in r.anomaly for k in ("严重重复", "法人与身份证姓名不符", "一人多公司异常")):
                print(f"    [{r.source_dir}] {r.folder_name}: {r.anomaly}")

    if anomaly > 0:
        print()
        print("  异常详情：")
        for r in results:
            if r.anomaly:
                print(f"    [{r.source_dir}] {r.folder_name}: {r.anomaly}")


# ------------------------------------------------------------------ #
#  整理步骤（原地重命名为 GGT-xx-姓名，不打 zip）
# ------------------------------------------------------------------ #

def do_organize(results: list[PersonData], start=None, auto_yes: bool = False):
    """
    交互式获取起始编号，原地整理所有人员文件夹：
    摊平图片 → 改名为 GGT-xx-姓名（无 OCR 姓名则 GGT-xx-缺名）。
    按 source_dir → 文件夹名字母序依次编号。
    """
    print()
    print("=" * 56)
    print("  整理步骤（原地改名，不压缩）")
    print("=" * 56)
    print(f"  共 {len(results)} 个文件夹待整理")
    print()
    print("  命名规则：编号 + OCR 姓名；扫不到姓名 → 缺名")
    print("    输入 69   → GG-69-张三/")
    print("    输入 t760 → GGT-760-严俊/")
    print("    无姓名     → GGT-760-缺名/")
    print("  夹内只留图片（摊平，不嵌套）")
    print()

    if start:
        try:
            prefix, start_num, pad_width = parse_zip_input(start.strip())
            print(f"  起始编号(参数): {start.strip()}")
        except ValueError as e:
            print(f"  ❌ {e}")
            return
    else:
        while True:
            try:
                user_input = input("  起始编号: ").strip()
                prefix, start_num, pad_width = parse_zip_input(user_input)
                break
            except ValueError as e:
                print(f"  ❌ {e}，请重新输入。")
                print()

    print()
    print("  文件夹对应关系：")
    for i, r in enumerate(results):
        folder_base = format_zip_name(
            prefix, pad_width, i, start_num,
            person_name=person_folder_label(r.name),
        )
        print(f"    [{r.source_dir}] {r.folder_name} → {folder_base}/")

    print()
    if auto_yes or start:
        confirm = "y"
        print("  确认开始整理? y (自动确认)")
    else:
        confirm = input("  确认开始整理? (y/n): ").strip().lower()
    if confirm != "y":
        print("  已取消整理。")
        return

    print()
    print("  开始整理...")

    done = 0
    for i, r in enumerate(results):
        person_dir = Path(r.folder_path)
        if not person_dir.is_dir():
            logger.warning("跳过不存在的目录: %s", person_dir)
            continue

        folder_base = format_zip_name(
            prefix, pad_width, i, start_num,
            person_name=person_folder_label(r.name),
        )
        try:
            new_path = organize_person_folder(person_dir, folder_base)
        except Exception as e:
            logger.error("整理失败 %s: %s", person_dir, e)
            continue
        r.folder_path = str(new_path)
        r.folder_name = new_path.name
        r.zip_name = new_path.name  # 总表「压缩包」列仍写此名
        done += 1

    print()
    print(f"  ✅ 整理完成！共 {done} 个文件夹。")


# ------------------------------------------------------------------ #
#  主流程
# ------------------------------------------------------------------ #

def main():
    parser = argparse.ArgumentParser(description="证件信息自动化提取")
    parser.add_argument("--start", help="整理起始编号，如 69 / t179 / 001（工作台传入则跳过交互）")
    parser.add_argument("--yes", action="store_true", help="整理自动确认")
    parser.add_argument("--skip-compress", action="store_true", help="只做 OCR+导出，不整理改名")
    parser.add_argument(
        "--dir",
        default=DEFAULT_DATA_DIR,
        help=f"指定数据目录，逗号分隔（默认: {DEFAULT_DATA_DIR}）",
    )
    parser.add_argument(
        "--tag",
        default="",
        help="输出文件名标记，如 第三批 → 证件信息_第三批_时间戳.xlsx",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    load_dotenv()

    app_id = os.getenv("BAIDU_APP_ID", "").strip()
    api_key = os.getenv("BAIDU_API_KEY", "").strip()
    secret_key = os.getenv("BAIDU_SECRET_KEY", "").strip()

    if not all([app_id, api_key, secret_key]):
        print("错误: 请在 .env 文件中配置百度 OCR 的 AppID / API Key / Secret Key")
        print()
        print("  1. 复制 .env.example 为 .env")
        print("  2. 填入你的百度智能云 OCR 凭证")
        sys.exit(1)

    base_dir = Path(__file__).parent

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = base_dir / "output"
    output_dir.mkdir(exist_ok=True)
    tag = (args.tag or "").strip()
    tag_part = f"{tag}_" if tag else ""
    output_path = output_dir / f"证件信息_{tag_part}{timestamp}.xlsx"

    setup_logging(args.verbose)

    # ---- Step 0: 加载历史重复黑名单（独立 JSON，不依赖安卓火箭表）----
    blacklist_path = base_dir / "blacklist_history.json"
    blacklist = Blacklist(blacklist_path)
    bl_count = blacklist.load()
    if bl_count > 0:
        logger.info("历史黑名单已加载: %d 条", bl_count)
    else:
        logger.info("历史黑名单为空，将从本批开始积累")

    # ---- Step 1: OCR ----
    logger.info("初始化 OCR 客户端...")
    ocr = OcrClient(app_id, api_key, secret_key)

    logger.info("开始 OCR 处理...")
    processor = PersonProcessor(ocr, blacklist)

    data_dirs = [d.strip() for d in args.dir.split(",") if d.strip()]
    logger.info("数据目录: %s", data_dirs)

    results = processor.process_all(str(base_dir), data_dirs=data_dirs)

    # 排序：来源目录 → 文件夹名字母序
    results.sort(key=lambda r: (r.source_dir, r.folder_name))

    # ---- Step 1.5: 本批结果写入历史黑名单 ----
    blacklist.save()
    logger.info("历史黑名单已保存: %s", blacklist_path)
    # ---- Step 2: 整理（原地改名，不打 zip）----
    if args.skip_compress:
        print("  已跳过整理步骤（--skip-compress）")
    else:
        do_organize(
            results,
            start=args.start,
            auto_yes=args.yes or bool(args.start),
        )

    # ---- Step 3: 导出 Excel ----
    logger.info("导出 Excel...")
    exported_path = export_to_excel(results, str(output_path))

    # ---- Step 3.5: 导出外部查询清单（第二部分）----
    try:
        from export_query_list import export_query_list
        query_path = output_dir / f"待查询企业_{tag_part}{timestamp}.xlsx"
        n_query, query_path = export_query_list(Path(exported_path), query_path, usable_only=True)
        logger.info("待查询清单已导出: %s（%d 家）", query_path, n_query)
    except Exception as e:
        logger.warning("导出待查询清单失败: %s", e)
        query_path = None
        n_query = 0

    # ---- Step 4: 摘要 ----
    print_summary(results)
    print(f"\n  Excel 文件: {exported_path}")
    if query_path:
        print(f"  待查询清单: {query_path}（{n_query} 家，仅可用）")
        print("  → 把外部返回的两张表放到 企业查询结果/ 后运行:")
        print("    python import_external_result.py --excel <OCR表>")

    # 未识别图片
    all_unknown = [(r, p) for r in results for p in r.unknown_images]
    if all_unknown:
        print(f"\n  未识别图片 ({len(all_unknown)} 张):")
        for r, p in all_unknown:
            rel_path = Path(p).relative_to(base_dir) if p.startswith(str(base_dir)) else p
            print(f"    [{r.source_dir}] {r.folder_name}: {rel_path}")


if __name__ == "__main__":
    main()
