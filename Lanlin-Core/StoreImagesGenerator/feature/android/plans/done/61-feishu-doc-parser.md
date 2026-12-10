---
id: 61-feishu-doc-parser
title: 飞书 docx 正文解析纯函数 doc_parser.extract
depends_on: []
max_retries: 3
---

## 背景 / 目标

飞书每行产品的「APP文档」链接指向一篇 docx 云文档。产品名与 App 描述不在 bitable 列里，而在该 docx 正文中，按固定结构提取：**标题块文本的第一个单词 = APP 名**；**第一段正文（首个非空段落块）= App 描述**。这是固定结构解析，不用 LLM。

本 plan 实现纯函数 `extract(blocks)`，输入飞书 docx 的块序列，输出 `{"name", "description"}`。无 IO，可独立单测。

## 具体改动点

- [1] 新建子包 `core/feishu_import/__init__.py`（空文件即可，标记为包）。
- [2] 新建 `core/feishu_import/doc_parser.py`，实现：
  ```python
  def extract(blocks: list[dict]) -> dict:
      """docx 块序列 → {"name": str, "description": str}。
      - name        = 标题块文本去富文本样式后的第一个空格分词（首个单词）
      - description = 首个非空段落块的纯文本
      找不到对应块时该字段回落空串。"""
  ```
  需有从飞书 block 结构里取纯文本的小工具（拼接 `elements[].text_run.content`，去样式）。识别标题块与段落块用飞书 docx `block_type`（标题类 vs 文本/段落类）；具体 type 取值以参考文档/真实响应为准，解析时对未知结构容错回落空串，不抛异常。
- [3] 新建 `tests/test_doc_parser.py`：构造 docx blocks 样例——
  - 正常：含标题块（如 `"PixPin 截图工具"`）+ 多个段落，断言 `name=="PixPin"`、`description==` 首个非空段文本；
  - 缺标题：断言 `name==""`、description 仍取首段；
  - 缺正文：断言 `description==""`；
  - 富文本：标题/段落由多个 `text_run` 拼成，断言拼接与去样式正确。
  （验收：`.venv/bin/python -m pytest tests/test_doc_parser.py`）

<!--
- 纯函数无 IO，blocks 结构以飞书 docx /blocks 响应为准；真实结构待 client 联调时校正，但解析对缺字段必须容错。
-->

## 验收标准

- `.venv/bin/python -m pytest tests/test_doc_parser.py` 全绿
- `extract` 无任何网络/文件 IO；对缺块、空块、富文本均回落而不抛

## 执行摘要
已完成 plan 61 的全部「具体改动点」并通过验收。

## 执行摘要

按 plan 61 实现飞书 docx 正文解析纯函数，新增 3 个文件，无任何网络/文件 IO：

- **`core/feishu_import/__init__.py`**：空文件，标记子包（步骤 1）。
- **`core/feishu_import/doc_parser.py`**：`extract(blocks)` 遍历块序列，取首个标题块文本去样式后的首词作 `name`、首个非空文本块纯文本作 `description`，任一缺失回落空串。小工具 `_block_text` 按飞书 docx `block_type`（2=文本、3~11=heading1~9）从对应键下 `elements[].text_run.content` 拼接去样式，类型未知时容错扫描已知键；`_first_word` 按空格取首词。全程对非 dict、缺键、`elements` 非 list、空块容错不抛（步骤 2）。
- **`tests/test_doc_parser.py`**：7 个用例覆盖正常提取、缺标题、缺正文、富文本拼接去样式、跳过空白段、非法输入不抛、高级标题识别（步骤 3）。

验收：`.venv/bin/python -m pytest tests/test_doc_parser.py` → **7 passed**。`extract` 无 IO，对缺块/空块/富文本/非法结构均回落而不抛。
