---
id: 11-template-json-externalize
title: 模板外置 JSON —— core/text_template.py + templates/text_styles/*.json + 预设迁移
depends_on: [10-decor-longshadow-handlers]
max_retries: 3
---

## 背景 / 目标
把硬编码在 `_PRESETS` 的 11 个预设迁移成外置 JSON 模板，让「加模板 = 丢一个文件、零改码」。所有 effect 类型（含 plan 10 的 decor/long_shadow/texture）此时已就绪，迁移时 schema 可当场验证。详见 spec 的「模板外置」节。

## 具体改动点
- 新增 `core/text_template.py`：
  - 扫描 `templates/text_styles/*.json`，每个反序列化为 `TextStyle`（含 effects 列表、嵌套字段）。
  - schema 校验：未知 type / 缺字段 / 颜色格式错 → 跳过该 effect + warning，不让整个模板崩；模板级错误（无 id 等）跳过该模板 + warning。
  - 颜色语义值（`[r,g,b]` / `"accent"` / `"readable_on_white"`）保留为待解析形式，渲染时才解析（不在加载期定死）。
- 新增 `templates/text_styles/*.json`：把现 11 个内置预设（neon_pill / plain_white / big_first / thin_small / bold_outline / compact_pill / soft_glow / dark_sub / italic_neon / block_caps / gradient_pill）逐个写成 JSON（effect 列表形式）。
- 改 `core/text_style.py`：`_PRESETS` 改为「少量内置兜底预设（至少 DEFAULT 的 neon_pill）+ 扫描 JSON 模板合并」。`get_text_style` / `list_text_styles` / `DEFAULT_TEXT_STYLE(_ID)` 对外签名与语义不变；未知 id 仍回退默认。JSON 模板自动进 `list_text_styles`（即进前端下拉与批量随机池，无开关）。
- 新增 `tests/test_text_template.py`：合法模板正确反序列化；坏 effect 跳过不崩；坏模板跳过不崩；颜色语义值渲染期解析正确。
- `tests/test_text_visual_regression.py`：关键预设改为「从 JSON 模板加载」后仍与基线容差内一致（验证迁移无视觉漂移）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_template.py` 全绿
- `.venv/bin/python -m pytest tests/test_text_visual_regression.py` 全绿（JSON 迁移后关键预设不漂移）
- `.venv/bin/python -m pytest tests/` 全绿
- `.venv/bin/python -c "from core.text_style import list_text_styles; ids=[t['id'] for t in list_text_styles()]; assert 'neon_pill' in ids and len(ids)>=11, ids; print(ids)"` 通过
- 复制一个 JSON 文件改 id → `list_text_styles` 自动带出新条目（手动验证可观察）

## 执行摘要
## 执行摘要

按 plan 11「具体改动点」全部落地，把硬编码在 `_PRESETS` 的 11 个预设迁移成外置 JSON 模板，实现「加模板 = 丢一个文件、零改码」。

**改动 / 新增文件**

- **新增 `core/text_template.py`**：扫描 `templates/text_styles/*.json`，`deserialize_style` 反序列化为 `TextStyle`（PillStyle 嵌套 / 颜色数组递归转元组 / effects 列表）。三层容错：模板级错误（非法 JSON、缺 id、顶层非对象）跳过整模板；单个 effect 非法（非 dict、缺 type、未知 type）只丢该 effect；未知顶层字段跳过该字段。颜色语义值（`[r,g,b]` / `"accent"` / `"readable_on_white"`）加载期原样保留，渲染期才由 Palette 解析。
- **新增 11 个 JSON 模板** `01-neon_pill.json` … `11-gradient_pill.json`：文件名数字前缀控制下拉顺序，id 取自 JSON 字段。
- **改 `core/text_style.py`**：`_PRESETS` 改为 `_build_registry()`——内置兜底仅留 DEFAULT（neon_pill），合并 JSON 模板（同名覆盖、新 id 追加），DEFAULT 固定首位；对外签名/语义不变；模板异常被兜住不拖垮注册。
- **新增 `tests/test_text_template.py`**（25 用例）。

**关键设计点**：内核 `render_text_layer` 是全有或全无分派——非空 `effects` 会绕开逐像素复刻旧视觉的 `_render_builtin_default`，而现有 5 个 handler 不覆盖副标题/白胶囊/文字阴影。故 11 个内置预设序列化为「结构化 TextStyle 字段 + `effects: []`」，继续走像素精确的 builtin 路径（保零漂移）；effects schema 仍完整搭好、校验、颜色延迟解析，服务未来新模板。与 plan 09/10 的既定分工一致。

**验收结果**
- `tests/test_text_template.py`：25 passed
- `tests/test_text_visual_regression.py`：9 passed（迁移后关键预设与基线像素均值差 < 2/255）
- `tests/` 全量：**481 passed**，无回归
- 一行命令核对：输出 11 个预设、neon_pill 在首位
- 手动验证：复制 JSON 改 id → `list_text_styles` 自动带出新条目（11→12），删除后回到 11
