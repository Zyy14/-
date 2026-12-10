---
id: 65-feishu-sheet-source
title: 飞书电子表格(sheet)数据源适配 —— wiki 入口 + 富文本文档链接 + zip 截图
depends_on: [61-feishu-doc-parser, 62-feishu-client, 63-feishu-slogan, 64-feishu-import-cli]
max_retries: 3
---

## 执行摘要

已完成。为「wiki 入口 + 富文本文档链接 + zip 截图」的电子表格数据源新增适配，产出与既有编排兼容的 row 结构，最大化复用 `_process_row` / `doc_parser` / `slogan` / `project_store` 等逻辑，bitable 路径保持不动。落地产物：

- `core/feishu_import/client.py`：新增 `parse_wiki_url` / `resolve_wiki_node` / `list_sheets` / `read_sheet_values` / `download_media` 五个纯协议接口。
- `core/feishu_import/sheet_source.py`：新增业务解析层（`extract_cell_link` / `extract_cell_attachments` / `cell_plain_text` / `unpack_screenshots_zip`）。
- `scripts/feishu_import.py`：新增 `SOURCE_WIKI_URL` 常量与 `list_rows_from_sheet()` 编排接入。
- `tests/test_sheet_source.py`：纯函数单测 12 项全绿。

## 背景 / 目标

用户实际给的导入入口是一个 **wiki 链接**，而非 plan 60~64 假定的多维表格(bitable)直链。
经联调真实接口逐层探明，实际数据形态如下（全部已验证）：

- 入口 `…/wiki/<node_token>` → `wiki/v2/spaces/get_node` 解析出 `obj_type=sheet`，
  真实 token `Fc4tsJaHsh0v72t9OM0cVO68n9d`，标题「上架图-agent」。
- 这是一张**电子表格(sheet/spreadsheet)**，`Sheet1`，200 行 × 2 列：
  - 第 1 行表头：`APP 文档` | `APP截图`
  - A 列「APP 文档」：富文本单元格，每格挂一个指向 **wiki 文档** 的链接，三种变体：
    1. `{type:"mention", link, text, token}`（明文 link）
    2. `{type:"url", link, text}`（明文 link）
    3. `{type:"mention", link 为 URL-encoded}`（`%3A%2F%2F` 需 unquote）
    这些 wiki 节点 `get_node` → `obj_type=docx`，可被现有 `read_docx`/`doc_parser.extract`
    成功解析（实测 Slimix 文档 129 块，抽出 name/description）。
  - B 列「APP截图」：**附件，是一个 zip 压缩包**（`{type:"attachment", fileToken, mimeType:"application/zip", text, size}`），
    走 `drive/v1/medias/<fileToken>/download` 下载。实测 `Pennye.zip` 解出
    `Pennye/1.png`~`4.png` 四张截图，另含 macOS 垃圾（`__MACOSX/`、`.DS_Store`、`._*`）需过滤。

**结论**：现有 CLI（64）按 bitable 设计，直接喂这个链接跑不通。需新增「sheet 数据源」适配，
让它产出与现有编排兼容的 row 结构，从而最大化复用 `_process_row` / `doc_parser` / `slogan` /
`project_store` / 触发生成等既有逻辑。bitable 路径保持不动，两条源可切换。

## 设计原则

- **复用优先**：sheet 适配层最终产出 `list_records()` 同形状的 row，让编排层 `_process_row`
  几乎零改动。差异只在「行从哪来」「截图怎么取字节」。
- **client.py 只懂协议**：新增的 sheet I/O（解析 wiki node、读 sheet 单元格、下载并解压 zip）
  放进 `client.py`，不含业务语义；业务编排仍在 `scripts/feishu_import.py`。
- **飞书侧只读**，鉴权复用现有 `get_token()`（FEISHU_APP_ID/SECRET）。

## 具体改动点

### A. `core/feishu_import/client.py` 新增 sheet 能力（纯协议，无业务）

- [A0] `parse_wiki_url(url) -> str`：从 `…/wiki/<token>` 解析 wiki node_token（容错 URL-encoded、query）。
- [A1] `resolve_wiki_node(node_token) -> tuple[str, str]`：调 `wiki/v2/spaces/get_node`，
  返回 `(obj_type, obj_token)`。失败抛 `FeishuError` 带上下文。
- [A2] `list_sheets(spreadsheet_token) -> list[dict]`：`sheets/v3/spreadsheets/<tok>/sheets/query`，
  返回 `[{sheet_id, title, row_count, col_count}]`。
- [A3] `read_sheet_values(spreadsheet_token, sheet_id, *, rng=None) -> list[list]`：
  `sheets/v2/.../values/<sheet_id>!<rng>`，`valueRenderOption=FormattedValue`（必须，
  否则取不到 A 列超链接、B 列附件结构）。不传 rng 时按 list_sheets 的 row/col 自动算全表范围。
- [A4] `download_media(file_token) -> bytes`：drive medias 下载（与 `download_attachment` 同接口，
  但 sheet 附件**无需** bitable 的 extra 上下文，实测裸下载即 200）。复用底层，新加薄封装即可。
- [A5] **URL 解析增强**：`parse_docx_url` 已支持 `/wiki/` 段（见 client.py:130），保留；
  但 wiki→docx 需先 `resolve_wiki_node`，故 read_docx 前要先解析，不能直接 read_docx(wiki_url)。

### B. `core/feishu_import/sheet_source.py` 新增（业务解析层，对应 doc_parser 的定位）

- [B0] `extract_cell_link(cell) -> str`：从 A 列富文本单元格（list 嵌套 / dict）取出文档 URL，
  容错三种变体 + URL-decode。纯函数无 IO，可单测。
- [B1] `extract_cell_attachments(cell) -> list[dict]`：从 B 列单元格取 `[{file_token, name, mime}]`。纯函数。
- [B2] `cell_plain_text(cell) -> str`：取 A 列单元格的可见文本（拼接 text 片段）→ 作为产品名候选
  （比 doc_parser 从文档首标题猜更可靠；实测文档首标题常是「产品概述」而非产品名）。
- [B3] `unpack_screenshots_zip(zip_bytes) -> list[bytes]`：解压 zip，过滤 `__MACOSX/`、`.DS_Store`、
  `._*` 与目录项，只保留图片（png/jpg/jpeg/webp），按文件名自然排序（`1.png`<`2.png`…<`10.png`）返回字节列表。纯函数可单测。

### C. `scripts/feishu_import.py` 编排接入 sheet 源

- [C0] 顶部新增常量：`SOURCE_WIKI_URL`（写死用户给的 wiki 链接，注释标注来源），
  或更通用：保留 bitable 路径，新增 `--source sheet|bitable`（默认 sheet，因真实数据是 sheet）。
- [C1] 新增 `list_rows_from_sheet() -> list[dict]`：
  入口 wiki → `resolve_wiki_node` 得 sheet token → `list_sheets` 取首个 sheet →
  `read_sheet_values` 全表 → 跳过表头 → 每数据行产出
  `{record_id, docx_url, screenshot_zip_token, name_hint}`。
  `record_id` 用「sheet_token:row_index」合成（sheet 无原生 record_id，用于去重台账）。
- [C2] 改 `_process_row` 适配两类 row（或拆分 `_process_sheet_row`）：
  - a. docx_url 是 wiki 链接 → `resolve_wiki_node` → 若 docx 则 `read_docx(obj_token)` →
    `doc_parser.extract` 得 description；name 优先用 `name_hint`（A 列文本），回落 doc_parser 的 name。
  - b. 截图：`download_media(screenshot_zip_token)` → `unpack_screenshots_zip` → list[bytes]。
  - c~e. slogan.generate / project_store.create_project / mark_imported 完全复用，不改。
- [C3] dry-run 分支：sheet 源下，dry-run 仍解析 wiki+文档（轻量）打印名/描述摘要 + zip 内截图张数
  （需下载并解压 zip 才知张数；为不在 dry-run 触网下载，可只打印「zip 待解压」或下载但不落盘——
  按 64 既有 dry-run 语义「不落盘不写台账不调 LLM」，下载解压属只读可接受，打印真实张数更有用）。
- [C4] 错误隔离 / 去重台账 / 触发 /api/batch_generate / 控制台汇总：全部复用 64 既有逻辑。

### D. 测试

- [D0] `tests/test_sheet_source.py`：纯函数单测（无网络）——
  `extract_cell_link` 三变体 + URL-decode、`extract_cell_attachments`、`cell_plain_text`、
  `unpack_screenshots_zip`（构造含 `__MACOSX`/`.DS_Store`/乱序文件名的内存 zip，断言过滤+排序）。
- [D1] `tests/test_feishu_client.py` 增 sheet 接口用例（沿用既有 `_Resp` mock 范式）：
  `parse_wiki_url`、`resolve_wiki_node`、`read_sheet_values`、`download_media`。

## 验收标准

- `.venv/bin/python scripts/feishu_import.py --dry-run --limit 2` 能：
  解析 wiki 入口 → 读到 sheet 行 → 逐行解析出文档名/描述摘要 + 截图张数，无未捕获 traceback。
- 非 dry-run `--limit 1`：真正下载 zip、解压取图、抽描述、生成 slogan、落盘建项目、
  （服务开着时）触发 `/api/batch_generate variants=3`。
- 单行失败隔离：某行 wiki 解析失败 / zip 损坏 / 无图，只记该行失败，不入台账，整批不中断。
- 去重：sheet 行的合成 record_id 入台账，重跑跳过已导入行。
- 新增纯函数单测全绿；`git status` 不出现 `_state/` 台账文件。

## 待用户确认的取舍（已在对话中定向）

- 用户已选「扩展支持 sheet」。
- 产品名来源：A 列单元格可见文本(name_hint) 优先，doc_parser 的 name 作回落（更稳）。
- dry-run 是否下载 zip 以打印真实截图张数：倾向「下载解压(只读)、打印真实张数」，不落盘不写台账不调 LLM——符合 64 语义。
