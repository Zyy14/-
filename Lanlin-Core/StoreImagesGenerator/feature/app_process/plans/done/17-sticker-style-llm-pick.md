---
id: 17-sticker-style-llm-pick
title: product_profile 让 LLM 选风格 + 放开主体到含情绪元素 + 主体改纯名词
depends_on: ["16-sticker-style-library"]
max_retries: 3
---

## 背景 / 目标

让 `derive_profile` 那次 LLM 调用为每个 app 多产出一个 `sticker_style`（从风格库清单里选一种统一风格），并把它顺着 `profile_to_ai_theme` 投影进 `ai_theme["sticker_style"]`，沿用现有 profile→ai_theme→meta 通道（不新开持久化）。同时放开主体范围（实物为主 + 允许少量情绪/抽象元素如笑脸 emoji），并让 subject 回归纯主体名词（拔掉 LLM 往 subject 里塞的 "3D/glossy" 风格词，避免与风格库打架）。

依赖 16：用 `valid_style_ids()` 给 LLM 列可选清单、用 `style_default()` 做回落校验。

## 具体改动点

- [1] 改 `core/product_profile.py` 的 `derive_profile` 派生 prompt 第 2 项 `key_motifs`：措辞从「ONE single **object**，全实物示例」放开为「实物为主，允许少量情绪/抽象元素（如 a happy smiling face emoji、a sparkle、a heart）以点缀调性，但要保住产品辨识度、不要满屏 emoji」；示例补一组婚礼场景（如 `a bridal bouquet` / `a wedding ring` / `a happy smiling face`）。明确要求 `subject` 为**纯主体名词**、**不得包含任何风格词**（no "3D", "glossy", "flat", "pixel" 等渲染/风格描述）。
- [2] 在该 prompt 末尾新增第 6 项 `sticker_style`：说明这是整套贴纸的统一视觉风格，**必须从给定清单里选恰好一个 id**（不得自创）。清单文本由 `valid_style_ids()` + 各风格 `label_cn` 动态拼出（如 `glossy_3d (光泽3D), flat_vector (扁平矢量), ...`），让「库里加了风格 LLM 就能选」不脱节。
- [3] 改 `derive_profile` 的 `response_schema`：`properties` 加 `sticker_style=dict(type="STRING")`，并加入 `required` 列表；可选地用 enum 约束到 `valid_style_ids()`（若 SDK 支持则加，不支持则仅靠解析校验）。
- [4] 改 `derive_profile` 的结果解析：读 `data.get("sticker_style")`，经 `core.sticker_gen.resolve_sticker_style(override=...)` 归一（非法/缺失回落库 default），写回 `data["sticker_style"]`；日志补打最终风格。
- [5] 改 `core/product_profile.py` 的 `profile_to_ai_theme`：返回 dict 增加 `"sticker_style": (profile or {}).get("sticker_style") or <库 default>`（用 `core.sticker_gen.style_default()` 取默认，避免硬编码）。profile 为 None 时本函数已返回 None，无需特殊处理（下游 `resolve_sticker_style` 自会回落）。
- [6] 在 `tests/test_sticker_styles.py` 追加（或新增 `tests/test_profile_sticker_style.py`）单测，mock 掉 client：(a) LLM 返回合法 `sticker_style` 时原样保留；(b) 返回库外 id 时回落 default；(c) 返回缺该字段时回落 default；(d) `profile_to_ai_theme` 输出含 `sticker_style` 键。（验收：`.venv/bin/python -m pytest tests/test_sticker_styles.py tests/test_profile_sticker_style.py -q`，按实际落点调整路径）

## 验收标准
- `.venv/bin/python -m pytest tests/test_sticker_styles.py -q`（含本 plan 追加用例）全绿
- `.venv/bin/python -c "from core.product_profile import profile_to_ai_theme; print('sticker_style' in profile_to_ai_theme({'key_motifs':[{'subject':'a ring','label':'戒指'}],'sticker_style':'pixel_art'}))"` 输出 `True`
- 现有 profile 相关测试（若有）仍全绿：`.venv/bin/python -m pytest tests/ -q -k profile`

## 执行摘要
已完成 plan 17 的全部改动点并通过验收。


## 执行摘要

按 plan 17「具体改动点」全部落地，让 `derive_profile` 那次 LLM 调用多产出统一的 `sticker_style`，并顺着 `profile_to_ai_theme` 投影进 `ai_theme`。改动 **1 个文件** + 新增 **1 个测试文件**，依赖 16 的 `valid_style_ids/style_default/resolve_sticker_style`。

**`core/product_profile.py`**
- [1] `key_motifs` 措辞放开：实物为主，允许少量情绪/抽象元素（happy smiling face emoji / sparkle / heart）点缀，保住产品辨识度、不满屏 emoji；示例补婚礼场景。明确 `subject` 为**纯主体名词**，禁止任何风格/渲染词（3D/glossy/flat/pixel/hand-drawn/rendered…），并把示例里残留的 glossy/3D 字样一并拔掉——风格统一交给 `sticker_style`。
- [2] prompt 新增第 6 项 `sticker_style`：必须从清单里选恰好一个 id；清单文本用 `valid_style_ids()` + 各风格 `label_cn` 在调用前动态拼出（库里加风格即自动出现）。
- [3] `response_schema` 加 `sticker_style=dict(type="STRING", enum=valid_style_ids())` 并入 `required`，schema 示例 JSON 同步。
- [4] 结果解析经 `resolve_sticker_style(override=...)` 归一（非法/缺失回落库 default），日志补打最终风格。
- [5] `profile_to_ai_theme` 返回 dict 增 `"sticker_style": profile.get("sticker_style") or style_default()`；profile 为 None 仍返回 None。

**`tests/test_profile_sticker_style.py`**（新增 6 用例，stub client 不调真 AI）：合法 id 保留 / 库外 id 回落 / 缺字段回落 / `profile_to_ai_theme` 含键且取值 / 缺失回落 / None profile。

**验收结果**
- `pytest tests/test_sticker_styles.py tests/test_profile_sticker_style.py -q` → **23 passed**
- `profile_to_ai_theme({...'sticker_style':'pixel_art'})` 含键判断输出 `True`
- `pytest tests/ -q -k profile` → **28 passed**，无回归
