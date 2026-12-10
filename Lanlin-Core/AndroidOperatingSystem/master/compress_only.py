#!/usr/bin/env python3
"""仅整理：扫描料子目录，原地改名为 GGT-xx-…（无 OCR，姓名用文件夹名；空名→缺名）。"""
import argparse
import sys
from pathlib import Path

from compressor import (
    format_zip_name,
    organize_person_folder,
    parse_zip_input,
    person_folder_label,
)
from processor import discover_person_dirs

parser = argparse.ArgumentParser()
parser.add_argument("--start", required=True, help="起始编号，如 t360")
parser.add_argument("--dir", default="料子资源", help="数据目录（默认: 料子资源）")
parser.add_argument("--yes", action="store_true", help="跳过确认")
args = parser.parse_args()

base_dir = Path(__file__).parent

entries: list[tuple[Path, str]] = []
for d in [x.strip() for x in args.dir.split(",") if x.strip()]:
    root = base_dir / d
    if not root.is_dir():
        print(f"目录不存在: {root}")
        sys.exit(1)
    entries.extend(discover_person_dirs(root))

# 与 main 一致：按来源 → 文件夹名排序
entries.sort(key=lambda x: (x[1], x[0].name))

print(f"共 {len(entries)} 个文件夹待整理")
print("原地改名 + 图片摊平（不打 zip）")

prefix, start_num, pad_width = parse_zip_input(args.start)
print(f"起始编号: {args.start}")

print()
print("文件夹对应关系：")
for i, (f, src) in enumerate(entries):
    # 无 OCR：用文件夹名作标签；已是 GGT- 开头则仍当姓名段
    label = person_folder_label(f.name)
    folder_base = format_zip_name(prefix, pad_width, i, start_num, person_name=label)
    print(f"  [{src}] {f.name} → {folder_base}/")

if not args.yes:
    confirm = input("\n确认开始整理? (y/n): ").strip().lower()
    if confirm != "y":
        print("已取消。")
        sys.exit(0)
else:
    print("\n自动确认，开始整理...")

print()
done = 0
for i, (f, _) in enumerate(entries):
    label = person_folder_label(f.name)
    folder_base = format_zip_name(prefix, pad_width, i, start_num, person_name=label)
    if not f.is_dir():
        print(f"  跳过不存在: {f}")
        continue
    new_path = organize_person_folder(f, folder_base)
    print(f"  ✅ {f.name} → {new_path.name}")
    done += 1

print(f"\n✅ 整理完成！共 {done} 个文件夹。")
