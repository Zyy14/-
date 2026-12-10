"""
整理模块：OCR 后把人员文件夹原地重命名为 GG-xx-姓名 / GGT-xx-缺名，
并把子目录里的图片摊平到文件夹根下（不打 zip）。
起始编号规则与原 自动压缩.sh 一致。
旧的 compress_person_folder 仍保留，主流程不再调用。
"""

from __future__ import annotations

import logging
import re
import shutil
import zipfile
from pathlib import Path

logger = logging.getLogger(__name__)

# 文件名不能出现的字符（含路径分隔符）
_ILLEGAL_NAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
_WHITESPACE = re.compile(r"\s+")

MISSING_NAME_LABEL = "缺名"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".heic", ".webp"}
SKIP_DIR_NAMES = {"__MACOSX", ".DS_Store"}


def parse_zip_input(user_input: str) -> tuple[str, int, int]:
    """
    解析用户输入的起始编号。

    返回: (prefix, start_num, pad_width)

    示例：
        "69"    → ("", 69, 0)          → GG-69
        "t179"  → ("T", 179, 0)        → GGT-179
        "001"   → ("", 1, 3)           → GG-001
        "T40"   → ("T", 40, 0)         → GGT-40
    """
    clean = user_input.strip()

    m = re.match(r'^([A-Za-z]*)(\d+)$', clean)
    if not m:
        raise ValueError(f"格式错误: '{user_input}'，请输入类似 69 或 t179 的起始编号")

    prefix_raw = m.group(1)
    num_raw = m.group(2)

    prefix = prefix_raw.upper()
    start_num = int(num_raw, 10)

    # 只有用户显式输入前导 0 时才补零
    if num_raw.startswith("0") and len(num_raw) > 1:
        pad_width = len(num_raw)
    else:
        pad_width = 0

    return prefix, start_num, pad_width


def sanitize_zip_person_name(name: str) -> str:
    """文件夹名里的姓名：去空白和非法字符。"""
    s = _WHITESPACE.sub("", (name or "").strip())
    s = _ILLEGAL_NAME_CHARS.sub("", s)
    s = s.strip(" .")
    return s


def person_folder_label(ocr_name: str | None) -> str:
    """有 OCR 姓名用姓名；扫不到身份证人头照姓名 → 缺名。"""
    safe = sanitize_zip_person_name(ocr_name or "")
    return safe if safe else MISSING_NAME_LABEL


def format_zip_name(
    prefix: str,
    pad_width: int,
    index: int,
    start_num: int,
    person_name: str = "",
) -> str:
    """根据参数生成文件夹名（不含后缀），如 GGT-760-严俊。"""
    num = start_num + index
    if pad_width > 0:
        num_str = f"{num:0{pad_width}d}"
    else:
        num_str = str(num)

    if prefix:
        base = f"GG{prefix}-{num_str}"
    else:
        base = f"GG-{num_str}"

    safe = sanitize_zip_person_name(person_name)
    return f"{base}-{safe}" if safe else base


def _is_skipped_part(name: str) -> bool:
    return name.startswith(".") or name in SKIP_DIR_NAMES


def _unique_dest(dir_path: Path, filename: str) -> Path:
    dest = dir_path / filename
    if not dest.exists():
        return dest
    stem, suffix = Path(filename).stem, Path(filename).suffix
    n = 1
    while True:
        candidate = dir_path / f"{stem}_{n:02d}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def _unique_folder(parent: Path, basename: str) -> Path:
    dest = parent / basename
    if not dest.exists():
        return dest
    n = 1
    while True:
        candidate = parent / f"{basename}_{n:02d}"
        if not candidate.exists():
            return candidate
        n += 1


def flatten_person_images(person_dir: Path) -> int:
    """
    把人员夹内所有图片挪到根目录，删除非图片与空子目录。
    图片只移动，不重编码。返回最终根目录下图片数。
    """
    person_dir = Path(person_dir)
    if not person_dir.is_dir():
        raise FileNotFoundError(person_dir)

    images: list[Path] = []
    for f in person_dir.rglob("*"):
        if not f.is_file() or f.name.startswith("."):
            continue
        rel_parts = f.relative_to(person_dir).parts
        if any(_is_skipped_part(p) for p in rel_parts[:-1]):
            continue
        if f.suffix.lower() in IMAGE_EXTENSIONS:
            images.append(f)

    for img in images:
        if img.parent.resolve() == person_dir.resolve():
            continue
        dest = _unique_dest(person_dir, img.name)
        img.rename(dest)
        logger.debug("  ↕ %s → %s", img.name, dest.name)

    # 删非图片文件（根下与子目录）
    for f in list(person_dir.rglob("*")):
        if not f.is_file() or f.name.startswith("."):
            continue
        rel_parts = f.relative_to(person_dir).parts
        if any(_is_skipped_part(p) for p in rel_parts[:-1]):
            # 整棵跳过目录稍后 shutil.rmtree
            continue
        if f.suffix.lower() not in IMAGE_EXTENSIONS:
            try:
                f.unlink()
            except OSError as e:
                logger.warning("  ⚠ 无法删除非图片 %s: %s", f, e)

    # 删空子目录 / 跳过目录（深的先删）
    for d in sorted(
        (p for p in person_dir.rglob("*") if p.is_dir()),
        key=lambda p: len(p.parts),
        reverse=True,
    ):
        if d == person_dir:
            continue
        name = d.name
        if _is_skipped_part(name):
            shutil.rmtree(d, ignore_errors=True)
            continue
        try:
            next(d.iterdir())
        except StopIteration:
            d.rmdir()
        except OSError:
            shutil.rmtree(d, ignore_errors=True)

    return sum(
        1
        for f in person_dir.iterdir()
        if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS
    )


def organize_person_folder(person_dir: Path, folder_basename: str) -> Path:
    """
    摊平图片后，把人员夹原地重命名为 folder_basename。
    若目标名已存在且不是自己，则追加 _01、_02…
    返回最终目录 Path。
    """
    person_dir = Path(person_dir).resolve()
    if not person_dir.is_dir():
        raise FileNotFoundError(person_dir)

    n_imgs = flatten_person_images(person_dir)
    logger.info("  📁 摊平后图片 %d 张: %s", n_imgs, person_dir.name)

    parent = person_dir.parent
    if person_dir.name == folder_basename:
        return person_dir

    dest = _unique_folder(parent, folder_basename)
    person_dir.rename(dest)
    logger.info("  📁 %s → %s", person_dir.name, dest.name)
    return dest


def compress_person_folder(person_dir: Path, zip_output_dir: Path,
                           zip_basename: str) -> str:
    """
    （旁路）压缩一个人员文件夹为 zip。主流程已改为 organize_person_folder。
    """
    zip_output_dir.mkdir(parents=True, exist_ok=True)

    zip_name = f"{zip_basename}.zip"
    zip_path = zip_output_dir / zip_name

    if zip_path.exists():
        suffix = 1
        while True:
            zip_name = f"{zip_basename}_{suffix:02d}.zip"
            zip_path = zip_output_dir / zip_name
            if not zip_path.exists():
                break
            suffix += 1
        logger.info("  ⚠ 已存在 %s.zip，改用 %s", zip_basename, zip_name)

    person_name = person_dir.name
    skip_dirs = {"__MACOSX"}

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in person_dir.rglob("*"):
            if not f.is_file() or f.name.startswith("."):
                continue
            rel_parts = f.relative_to(person_dir).parts
            if any(p in skip_dirs or p.startswith(".") for p in rel_parts[:-1]):
                continue
            arcname = str(Path(person_name) / f.relative_to(person_dir))
            zf.write(f, arcname)

    logger.info("  📦 %s → %s", person_name, zip_name)
    return zip_name
