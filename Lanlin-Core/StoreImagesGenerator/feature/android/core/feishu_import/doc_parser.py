"""飞书 docx 正文解析（纯函数，无 IO）。

输入飞书 docx `GET /docx/v1/documents/{id}/blocks` 返回的块序列，
按固定结构提取产品名与 App 描述：

- name        = 第一个标题块文本去富文本样式后的首个空格分词
- description = 首个「中文字符数达阈值」的文本段落（跳过「产品概述」这类短标签行）

对缺块、空块、富文本、未知结构一律容错回落空串，绝不抛异常。

飞书 docx block 结构参考：
- 每个 block 有整型 `block_type`：2 = 文本/段落；3~11 = 一级~九级标题。
- 文本内容放在与块类型同名的键里（文本块在 `text`，标题块在 `heading1`/`heading2`…），
  其下 `elements[]` 每个元素的 `text_run.content` 拼接即为纯文本。
"""

import re

# 飞书 docx block_type 取值
_TEXT_BLOCK_TYPE = 2  # 文本 / 段落
# 标题块：heading1(3) ~ heading9(11)
_HEADING_BLOCK_TYPES = frozenset(range(3, 12))
# 描述段落最少中文字符数：滤掉「产品概述」「产品描述」这类栏目标签行，
# 只认真正的中文正文（实测正文动辄几十字，标签行 ≤5 字）。
_MIN_DESC_CJK = 8
# 中文（含扩展）字符区间，用于数一段里的中文字数。
_CJK_RE = re.compile(r"[㐀-䶿一-鿿]")
# block_type -> 内容所在键
_BLOCK_TYPE_KEYS = {
    2: "text",
    3: "heading1",
    4: "heading2",
    5: "heading3",
    6: "heading4",
    7: "heading5",
    8: "heading6",
    9: "heading7",
    10: "heading8",
    11: "heading9",
}


def _block_text(block: dict) -> str:
    """从单个 block 取纯文本：拼接 elements[].text_run.content，去富文本样式。

    结构缺失 / 类型异常一律回落空串。
    """
    if not isinstance(block, dict):
        return ""
    btype = block.get("block_type")
    # 优先用类型对应键；类型未知时退而求其次，扫描所有可能含 elements 的内容字段。
    candidate_keys = []
    key = _BLOCK_TYPE_KEYS.get(btype)
    if key:
        candidate_keys.append(key)
    else:
        # 未知/缺失类型：尝试已知内容键，谁带 elements 用谁。
        candidate_keys = list(_BLOCK_TYPE_KEYS.values())

    for key in candidate_keys:
        content = block.get(key)
        if not isinstance(content, dict):
            continue
        elements = content.get("elements")
        if not isinstance(elements, list):
            continue
        parts = []
        for el in elements:
            if not isinstance(el, dict):
                continue
            text_run = el.get("text_run")
            if isinstance(text_run, dict):
                run_content = text_run.get("content")
                if isinstance(run_content, str):
                    parts.append(run_content)
        if parts:
            return "".join(parts)
    return ""


def _first_word(text: str) -> str:
    """取去样式后文本的首个空格分词；空文本回落空串。"""
    if not text:
        return ""
    stripped = text.strip()
    if not stripped:
        return ""
    return stripped.split()[0]


def _cjk_count(text: str) -> int:
    """数文本里的中文字符数（用于区分描述正文与短标签行）。"""
    return len(_CJK_RE.findall(text)) if text else 0


def extract(blocks: list) -> dict:
    """docx 块序列 → {"name": str, "description": str}。

    - name        = 第一个标题块文本去富文本样式后的首个空格分词（首个单词）
    - description = 全部「中文字符数 ≥ _MIN_DESC_CJK」的文本/段落块，按文档顺序
                    换行拼接。以此跳过「产品概述」「产品描述」这类短中文标签行，
                    也天然跳过 App Store Listing / Subtitle 这类英文栏目名。
                    若通篇无达标中文段落，回落到首个非空文本块（旧行为，保底）。
    找不到对应块时该字段回落空串，对任何异常结构容错。
    """
    name = ""
    desc_parts: list[str] = []  # 全部达标中文段落，按文档顺序
    fallback_desc = ""  # 无达标中文段落时的保底：首个非空文本块
    if not isinstance(blocks, list):
        return {"name": name, "description": ""}

    for block in blocks:
        if not isinstance(block, dict):
            continue
        btype = block.get("block_type")
        # 标题：取首个非空标题块的首词
        if not name and btype in _HEADING_BLOCK_TYPES:
            text = _block_text(block)
            first = _first_word(text)
            if first:
                name = first
        # 描述：累积所有中文字数达阈值的文本段落
        elif btype == _TEXT_BLOCK_TYPE:
            text = _block_text(block).strip()
            if not text:
                continue
            if not fallback_desc:
                fallback_desc = text
            if _cjk_count(text) >= _MIN_DESC_CJK:
                desc_parts.append(text)

    description = "\n".join(desc_parts) if desc_parts else fallback_desc
    return {"name": name, "description": description}
