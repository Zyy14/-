from __future__ import annotations

import os
import re

# 匹配「图N：文案」或「图N:文案」，N 为 1~9，兼容中英文冒号。
_PAGE_RE = re.compile(r"^\s*图\s*([1-9])\s*[：:]\s*(.*)$")

# 匹配「包名：com.xxx」或「包名:com.xxx」，兼容中英文冒号。
_PACKAGE_RE = re.compile(r"^\s*包名\s*[：:]\s*(.*)$")


def parse_titles_text(text: str) -> tuple[dict[str, list[str]], dict[str, str]]:
    """解析多 App 文案文本为 (titles_map, package_map)。

    - titles_map: {归一化App名: [t1, t2, t3, t4]}
    - package_map: {归一化App名: 包名}（只收有「包名：」行的块）
    - 不匹配「图N：」/「包名：」模式的非空行视为 App 名行，开启新块。
    - 块内「图1：」~「图4：」填入对应下标（图5+ 忽略）；「包名：」写 package_map。
    - 归一化 App 名 = strip + lower。缺失页留空字符串。
    """
    result: dict[str, list[str]] = {}
    packages: dict[str, str] = {}
    current_key: str | None = None

    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _PAGE_RE.match(line)
        if m:
            if current_key is None:
                # 没有 App 名行就先出现图行，忽略（无归属）。
                continue
            idx = int(m.group(1))
            if 1 <= idx <= 4:
                result[current_key][idx - 1] = m.group(2).strip()
            continue
        mp = _PACKAGE_RE.match(line)
        if mp:
            if current_key is None:
                # 没有 App 名行就先出现包名行，忽略（无归属）。
                continue
            pkg = mp.group(1).strip()
            if pkg:
                packages[current_key] = pkg
            continue
        current_key = line.lower()
        result.setdefault(current_key, ["", "", "", ""])

    return result, packages


ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _rel_segments(path: str) -> list[str]:
    """按 / 拆相对路径段，过滤空段（兼容反斜杠）。"""
    return [seg for seg in path.replace("\\", "/").split("/") if seg]


def group_files_by_project(rel_paths: list[str],
                           titles_map: dict[str, list[str]],
                           package_map: dict[str, str] | None = None) -> dict:
    """把相对路径清单按子文件夹分组为项目计划（纯函数，无 IO）。

    package_map 给定时，把命中包名并入每个 project 的 package_name（无则空串）。
    """
    package_map = package_map or {}
    # 保留首次出现的子文件夹顺序
    grouped: dict[str, dict] = {}
    order: list[str] = []
    warnings: list[str] = []

    for path in rel_paths:
        segs = _rel_segments(path)
        if len(segs) < 3:
            # 母文件夹直下散图 / 无子文件夹，忽略
            continue
        folder = segs[1]
        filename = segs[-1]
        stem, ext = os.path.splitext(filename)
        if ext.lower() not in ALLOWED_EXT:
            warnings.append(f"非法格式文件被忽略：{filename}")
            continue
        if folder not in grouped:
            grouped[folder] = {"shots": [], "background": None}
            order.append(folder)
        bucket = grouped[folder]
        if stem.lower() == "background":
            bucket["background"] = path
        else:
            bucket["shots"].append(path)

    projects: list[dict] = []
    seen_norms: set[str] = set()
    for folder in order:
        # 归一化文件夹名：凡在母文件夹下出现过的子文件夹都算「见过」，
        # 即便因 0 截图被跳过，也不应再判定其文案为「多余」。
        seen_norms.add(folder.strip().lower())
        bucket = grouped[folder]
        shots = sorted(bucket["shots"], key=lambda p: _rel_segments(p)[-1])
        if not shots:
            warnings.append(f"项目「{folder}」无有效截图，已跳过")
            continue
        if len(shots) > 4:
            warnings.append(f"项目「{folder}」截图超过 4 张，仅取前 4 张")
            shots = shots[:4]
        norm = folder.strip().lower()
        if norm in titles_map:
            titles = list(titles_map[norm])[:4]
        else:
            titles = ["", "", "", ""]
            warnings.append(f"项目「{folder}」未匹配到文案，标题留空")
        # 补齐到 4 元素
        titles = (titles + ["", "", "", ""])[:4]
        projects.append({
            "name": folder,
            "norm_name": norm,
            "screenshots": shots,
            "background": bucket["background"],
            "has_background": bucket["background"] is not None,
            "titles": titles,
            "package_name": package_map.get(norm, ""),
        })

    # titles_map 里多余（没匹配上任何子文件夹）的 App
    for norm in titles_map:
        if norm not in seen_norms:
            warnings.append(f"文案中的「{norm}」未找到对应文件夹，已忽略")

    return {"projects": projects, "warnings": warnings}
