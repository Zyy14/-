---
id: 27-font-style-library
title: 字体描述库 core/font_styles.json + core/fonts.py 解析层（resolve_font）
depends_on: []
max_retries: 3
---

## 背景 / 目标
字体注册表（plan 07 `core/fonts.py`）已把「用哪个字体」抽成 `font_id` 这一可序列化标识，但字体目前只能写死在 `templates/text_styles/*.json` 的某个样式里，无法作为独立维度被「随机 / AI」选择。本 plan 给字体补上「描述库 + 解析层」——与贴纸风格库 `core/sticker_styles.json` + `resolve_sticker_style`（见 `core/sticker_gen.py`）完全同构：外置每个字体的语义描述（供 LLM 抉择用），并提供 `resolve_font` 把「用户 override / AI 选择 / 库默认」归一成最终 `font_id`。这是后续「随机底座（plan 28）」与「AI 抉择（plan 29）」共用的纯数据底座。

## 具体改动点
- [1] 新增 `core/font_styles.json`：结构对齐 `core/sticker_styles.json`，形如 `{"default": "<font_id 或空字符串>", "fonts": [{"id": "<font_id，对齐 assets/fonts/ 文件名去扩展名>", "label_cn": "中文名", "description": "给 LLM 看的气质/适用场景描述（中英文皆可）"}]}`。仓库当前 `assets/fonts/` 为空，故 `fonts` 先给空数组、`default` 给空字符串占位（带 1~2 行 JSON 注释说明「放入字体后在此登记」用不了注释就写在 plan/README），保证文件存在且可被解析。
- [2] 在 `core/fonts.py` 末尾新增解析层（仿 `core/sticker_gen.py` 的 `load_style_library` / `valid_style_ids` / `style_default` / `resolve_sticker_style`，只依赖 stdlib + pathlib，绝不抛异常）：
  - `_FONT_STYLES_PATH = Path(__file__).resolve().parent / "font_styles.json"`。
  - `load_font_library() -> dict`：读 JSON 返回 `{font_id: {label_cn, description}}`；文件缺失 / 解析失败 / 字段缺失都记 warning 返回 `{}`，不抛。
  - `valid_font_ids() -> list[str]`：库内 id 列表。
  - `font_default() -> str | None`：返回库 `default` 字段（须在 `valid_font_ids()` 内，否则 None）。
  - `resolve_font(ai_theme: dict | None = None, override: str | None = None) -> str | None`：归一最终 font_id，优先级 `override > ai_theme['font_id'] > font_default()`；任何不在 `valid_font_ids()` 内的值都忽略；全落空返回 None（= 不指定字体，交给 plan 28 的随机兜底 / 渲染期 font_candidates 降级）。
  - 解析层只认「库里登记过的 font_id」，与 `_REGISTRY`（实际扫到的字体文件）解耦：库里登记但文件缺失时，渲染期 `get_font_candidates` 已有 warning + 降级兜底，本层不重复校验文件存在性。
- [3] 新增 `tests/test_font_styles.py`：覆盖 `load_font_library`（空库 / 临时注入一个 mock JSON 验证解析）、`valid_font_ids`、`font_default`（命中 / default 非法回落 None）、`resolve_font`（override 优先、ai_theme 次之、库 default 兜底、非法值忽略、全空返回 None、绝不抛异常）。可仿 `tests/test_fonts.py` 用 monkeypatch 临时替换 `_FONT_STYLES_PATH` 或注入内存库。

## 验收标准
- `.venv/bin/python -m pytest tests/test_font_styles.py` 全绿
- `.venv/bin/python -m pytest tests/test_fonts.py` 全绿（plan 07 既有用例零漂移）
- `.venv/bin/python -c "from core.fonts import load_font_library, valid_font_ids, font_default, resolve_font; print(load_font_library()); print(valid_font_ids()); print(font_default()); print(resolve_font())"` 不抛异常（当前空库应打印 `{}` / `[]` / `None` / `None`）

## 执行摘要
Combined run is green: 28 passed (test_fonts 11 + test_font_styles 17). The one-liner prints `{} / [] / None / None` as expected for the empty library. All three aceptance criteria pass.

## 执行摘要

按 plan 27「具体改动点」全部落地，给字体补上「描述库 + 解析层」纯数据底座，与贴纸风格库 `core/sticker_styles.json` + `resolve_sticker_style` 完全同构。改动/新增 **3 个文件**：

**[1] 新增 `core/font_styles.json`**：结构对齐 `core/sticker_styles.json`，`{"default": "", "fonts": []}` 占位（仓库 `assets/fonts/` 当前为空）。JSON 不支持注释，故把「放入字体后如何登记」的说明写进解析层会忽略的 `_note` 键里。

**[2] `core/fonts.py` 末尾新增解析层**（只依赖 stdlib + pathlib，绝不抛异常，与 `core/sticker_gen.py` 同构）：
- `_FONT_STYLES_PATH` 指向同目录 `font_styles.json`。
- `load_font_library()`（`lru_cache`）：返回 `{font_id: {label_cn, description}}`；缺失/解析失败/字段缺失记 warning 返回 `{}`，跳过缺 id 的条目。
- `valid_font_ids()` / `font_default()`（须在库内否则 None）/ `resolve_font(ai_theme, override)`（优先级 `override > ai_theme['font_id'] > font_default()`，非法值忽略，全空返回 None）。
- 与 `_REGISTRY` 解耦，本层不校验文件存在性（渲染期 `get_font_candidates` 已有降级兜底）。`json` / `lru_cache` import 已就位。

**[3] 新增 `tests/test_font_styles.py`**（17 用例，仿 `test_sticker_styles.py`，monkeypatch 临时替换 `_FONT_STYLES_PATH` + `cache_clear`）：覆盖空库/mock 解析/坏 JSON/空数组/跳过无 id 条目、`valid_font_ids`、`font_default`（命中/非法回落 None/空串）、`resolve_font`（override 优先/ai_theme 次之/库 default 兜底/非法忽略/全空 None/绝不抛）。

**验收结果**
- `tests/test_font_styles.py`：17 passed
- `tests/test_font_styles.py + tests/test_fonts.py`：28 passed（plan 07 既有用例零漂移）
- 一行命令：打印 `{}` / `[]` / `None` / `None`，不抛异常
