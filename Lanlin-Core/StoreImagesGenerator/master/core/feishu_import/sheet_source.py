"""飞书电子表格(sheet)单元格解析 + zip 截图解包（纯函数，无 IO）。

对应 doc_parser 在 docx 链路里的定位：把 client 取回的 sheet 原始单元格 /
附件 zip 字节，解析成编排层要用的 URL / 文本 / 截图字节列表。

实测数据形态（plan 65）：
- A 列「APP 文档」是富文本单元格，每格挂一个 wiki 文档链接，三种变体：
    {type:"mention", link, text, token}            # 明文 link
    {type:"url",     link, text}                   # 明文 link
    {type:"mention", link 为 URL-encoded}          # %3A%2F%2F 需 unquote
  单元格外层可能再套一层 list（[[{...}, {...}]]）。
- B 列「APP截图」是附件单元格：[{type:"attachment", fileToken, mimeType, text, size}]。
- 截图 zip 内含 macOS 垃圾（__MACOSX/、.DS_Store、._* 资源叉），需过滤；
  文件名带序号（1.png..10.png），按自然序排序保证截图顺序。
"""
from __future__ import annotations

import io
import re
import zipfile
from urllib.parse import unquote

# 视为截图的图片扩展名
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")

# 合法图片级别 id（与 core/grade_config.json 的 grades[].id 一致）。
# 单元格给空 / 非法值时回落空串，由下游按「空 → 默认 8 级」处理。
_VALID_GRADES = frozenset({"5", "6", "7", "8"})

# 合法图片级别（几级图）：与 core/grade_config.json 的 grade id 对齐。
_VALID_GRADES = ("5", "6", "7", "8")


def _iter_cell_nodes(cell):
    """把单元格里嵌套的富文本节点拍平成 dict 序列。

    单元格可能是 dict、list[dict]、list[list[dict]]，或纯字符串/None。
    只产出 dict 节点，其余忽略。
    """
    if isinstance(cell, dict):
        yield cell
    elif isinstance(cell, list):
        for item in cell:
            yield from _iter_cell_nodes(item)


def extract_cell_link(cell) -> str:
    """从 A 列富文本单元格取出文档 URL（取第一个能用的）。

    容错三种变体 + URL-encoded link（unquote）。取不到回落空串。
    """
    for node in _iter_cell_nodes(cell):
        link = node.get("link")
        if isinstance(link, str) and link:
            return unquote(link)
    return ""


def cell_plain_text(cell) -> str:
    """拼接 A 列单元格的可见文本（各 text 片段），去首尾空白。

    用作产品名候选——比从文档首标题猜更可靠（文档首标题常是「产品概述」）。
    纯字符串单元格直接返回；取不到回落空串。
    """
    if isinstance(cell, str):
        return cell.strip()
    parts: list[str] = []
    for node in _iter_cell_nodes(cell):
        text = node.get("text")
        if isinstance(text, str) and text:
            parts.append(text)
    return "".join(parts).strip()


def first_english_word(text: str) -> str:
    """取文本里第一个英文单词（连续 ASCII 字母，允许内含数字）。

    产品名单元格常写成「Pennye」省钱工具、Slimix 减脂 这类「英文名 + 中文说明」，
    真正的产品名是那串英文；本函数即用于把它从整格文本里剥出来。
    首字符须是字母，可续接字母/数字（覆盖 App2、PDF 之类）。无英文回落空串。
    """
    if not isinstance(text, str) or not text:
        return ""
    m = re.search(r"[A-Za-z][A-Za-z0-9]*", text)
    return m.group(0) if m else ""


def extract_cell_grade(cell) -> str:
    """从图片级别列取几级图 id（"5"/"6"/"7"/"8"）。

    单元格可能是数字（8）、字符串（"8" / "8级"）或富文本节点。取整格可见文本里
    第一个数字段，落在合法级别集合内才返回；空 / 非法 / 越界一律回落空串，由
    下游按「空 → 默认 8 级」处理，本函数不替下游兜底默认值。
    """
    if isinstance(cell, (int, float)):
        text = str(int(cell))
    else:
        text = cell_plain_text(cell)
    if not text:
        return ""
    m = re.search(r"\d+", text)
    if not m:
        return ""
    gid = m.group(0)
    return gid if gid in _VALID_GRADES else ""


def extract_cell_package(cell) -> str:
    """从包名列取 App 包名（过审状态飞书同步的匹配键）。

    单元格通常是纯文本（com.xxx.yyy）或富文本；取整格可见文本去首尾空白。
    可能写成「包名：com.xxx」这类前缀，剥掉「包名」标签与中英文冒号只留值；
    取不到回落空串（下游存量兼容，读方回落空串）。
    """
    text = cell_plain_text(cell)
    if not text:
        return ""
    # 容错「包名：com.xxx」「包名: com.xxx」前缀，只留冒号后的值。
    m = re.match(r"^\s*包名\s*[：:]\s*(.*)$", text)
    if m:
        text = m.group(1)
    return text.strip()


def extract_cell_use_template(cell) -> bool:
    """从「是否使用模板生成」列取布尔值。

    取整格可见文本，去首尾空白后严格等于 "是" 才返回 True；空 / "否" / 任何其它
    值一律回落 False（列的设计本身就是「为空则默认否」）。
    """
    return cell_plain_text(cell) == "是"


def extract_cell_attachments(cell) -> list[dict]:
    """从 B 列单元格取附件 [{file_token, name, mime}, ...]。

    单元格形如 [{type:"attachment", fileToken, mimeType, text}]（可能多层 list 包裹）。
    只收带 fileToken 的附件节点。
    """
    out: list[dict] = []
    for node in _iter_cell_nodes(cell):
        token = node.get("fileToken") or node.get("file_token")
        if not token:
            continue
        out.append({
            "file_token": token,
            "name": node.get("text") or node.get("name") or "",
            "mime": node.get("mimeType") or node.get("mime") or "",
        })
    return out


def _is_junk(name: str) -> bool:
    """macOS 打包垃圾 / 目录项判定。"""
    if not name or name.endswith("/"):
        return True
    if name.startswith("__MACOSX/") or "/__MACOSX/" in name:
        return True
    base = name.rsplit("/", 1)[-1]
    if base == ".DS_Store" or base.startswith("._"):
        return True
    return False


def _natural_key(name: str):
    """自然排序键：把名字里的数字段当整数比较，'2.png' < '10.png'。"""
    base = name.rsplit("/", 1)[-1]
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", base)]


def unpack_screenshots_zip(zip_bytes: bytes) -> list[bytes]:
    """解压截图 zip，过滤垃圾与非图片，按文件名自然序返回图片字节列表。

    非合法 zip / 空 zip 回落空列表（不抛，交编排层判「无截图」失败）。
    """
    if not zip_bytes:
        return []
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except (zipfile.BadZipFile, OSError):
        return []
    names = [
        n for n in zf.namelist()
        if not _is_junk(n) and n.lower().endswith(_IMAGE_EXTS)
    ]
    names.sort(key=_natural_key)
    shots: list[bytes] = []
    for n in names:
        try:
            data = zf.read(n)
        except (KeyError, zipfile.BadZipFile, OSError):
            continue
        if data:
            shots.append(data)
    return shots
