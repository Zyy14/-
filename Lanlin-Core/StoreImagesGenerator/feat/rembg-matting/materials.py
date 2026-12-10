"""
素材加载：
1. 从 Excel 解析每个产品的文案（每页标题），
2. 匹配本地已下载的 APP A 面页面截图。
"""
import re
import glob
from pathlib import Path
from functools import lru_cache

import openpyxl

import config


# 产品名 -> 截图目录的别名映射（Excel 中名称与目录名可能不完全一致）
def _normalize_name(name: str) -> str:
    """提取产品英文名主体，例如 'Livia -- 产品文档' -> 'livia'。"""
    if not name:
        return ""
    # 取第一个连续的英文/数字段
    m = re.match(r"\s*([A-Za-z0-9]+)", str(name))
    return m.group(1).lower() if m else str(name).strip().lower()


def _parse_copy(text: str):
    """
    将文案列解析为有序的页面标题列表。

    支持形如:
        图1（色号采集页）：Sample lipstick shades
        图2（趋势统计页）：Track shade trends
    返回: [{"index":1, "page":"色号采集页", "title":"Sample lipstick shades"}, ...]
    """
    if not text:
        return []
    text = str(text)
    # 以 "图N" 作为分隔锚点
    pattern = re.compile(r"图\s*(\d+)\s*[（(]([^）)]*)[）)]\s*[:：]\s*([^图]*)")
    items = []
    for m in pattern.finditer(text):
        idx = int(m.group(1))
        page = m.group(2).strip()
        title = m.group(3).strip()
        # 去掉换行与多余空白
        title = re.sub(r"\s+", " ", title).strip()
        if title:
            items.append({"index": idx, "page": page, "title": title})
    items.sort(key=lambda x: x["index"])
    return items


@lru_cache(maxsize=1)
def _build_screenshot_index():
    """
    扫描截图目录，返回 {normalized_name: [png 路径列表(已排序)]}。
    """
    index = {}
    base = config.SCREENSHOTS_DIR
    if not base.exists():
        return index
    for child in sorted(base.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        pngs = sorted(glob.glob(str(child / "**" / "*.png"), recursive=True))
        if pngs:
            index[_normalize_name(child.name)] = pngs
    return index


@lru_cache(maxsize=1)
def load_products():
    """
    读取 Excel 并合并截图，返回产品列表。

    每个产品:
    {
        "id": "livia",
        "name": "Livia",
        "intro": "<Excel 第一列产品描述，供 LLM theme_stickers / 背景主题分析>",
        "type": "AppStore工具包",
        "pages": [{"index":1,"page":"色号采集页","title":"...","screenshot":"<abs path>"}...],
        "screenshots": [全部截图路径],
    }
    """
    products = []
    if not config.EXCEL_PATH.exists():
        return products

    wb = openpyxl.load_workbook(config.EXCEL_PATH, data_only=True)
    ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.worksheets[0]
    shot_index = _build_screenshot_index()

    rows = list(ws.iter_rows(values_only=True))
    for row in rows[1:]:  # 跳过表头
        if not row or not row[0]:
            continue
        name = str(row[0]).strip()
        ptype = str(row[1]).strip() if len(row) > 1 and row[1] else ""
        copy_text = row[2] if len(row) > 2 else ""

        norm = _normalize_name(name)
        if not norm:
            continue

        pages = _parse_copy(copy_text)
        screenshots = shot_index.get(norm, [])

        # 将截图按顺序分配给每个页面（图1->第一张，依此类推）
        for i, page in enumerate(pages):
            page["screenshot"] = screenshots[i] if i < len(screenshots) else None

        products.append(
            {
                "id": norm,
                "name": norm.capitalize(),
                "intro": name,
                "type": ptype,
                "pages": pages,
                "screenshots": screenshots,
            }
        )

    return products


def get_product(product_id: str):
    for p in load_products():
        if p["id"] == product_id:
            return p
    return None
