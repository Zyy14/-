"""Logo 生产结果的下载文件名。磁盘仍按内容哈希存放，下载时才换成可读名字。"""
from __future__ import annotations

import re

_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
_EXT = re.compile(r"[^a-z0-9]")


def _safe_app_name(app_name: str) -> str:
    return _UNSAFE.sub("_", (app_name or "").strip()).strip(" ._")[:60]


def logo_output_filename(app_name: str, index: int, extension: str = "png") -> str:
    """下载名是「App名-logo-序号」，例如 萌宠-logo-1.png。没有 App 名时退回 logo-序号。"""
    name = _safe_app_name(app_name)
    ext = _EXT.sub("", (extension or "png").lower()) or "png"
    number = int(index)
    if not name:
        return f"logo-{number}.{ext}"
    return f"{name}-logo-{number}.{ext}"


def safe_logo_download_name(raw: str, extension: str = "png") -> str:
    """把客户端传来的下载名收成单个文件名，扩展名以图片真实格式为准。"""
    ext = _EXT.sub("", (extension or "png").lower()) or "png"
    base = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = _UNSAFE.sub("_", base).strip(" ._")
    stem, dot, suffix = base.rpartition(".")
    if dot and _EXT.sub("", suffix.lower()) == ext:
        base = stem.strip(" ._")
    base = base[:80].strip(" ._") or "logo"
    return f"{base}.{ext}"


def logo_archive_filename(app_name: str) -> str:
    """单个 App 的打包文件名，例如 萌宠-logo.zip。"""
    name = _safe_app_name(app_name)
    if not name:
        return "logo.zip"
    return f"{name}-logo.zip"


def unique_logo_filename(used: set[str], app_name: str, index: int, extension: str = "png") -> str:
    """同一包里名字撞车时，在扩展名前加 _2、_3。"""
    candidate = logo_output_filename(app_name, index, extension)
    if candidate not in used:
        used.add(candidate)
        return candidate
    stem, dot, suffix = candidate.rpartition(".")
    serial = 2
    while True:
        extra = f"{stem}_{serial}.{suffix}" if dot else f"{candidate}_{serial}"
        if extra not in used:
            used.add(extra)
            return extra
        serial += 1
