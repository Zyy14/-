---
id: 92-breakout-fill-scene-in-box
title: 新增 fill_scene_in_box——内嵌框内生成无人纯场景照并 cover+圆角回填（复用回填管线，不碰 replace_photo_in_box）
depends_on: []
max_retries: 3
---

## 背景 / 目标

突破式内嵌人像（Breakout）的第一块拼图：内嵌框里要放的是**无人纯场景背景**（人物另画后叠加冲出框顶）。

现有 `core/photo_locator.replace_photo_in_box` 会在框内生成「贴主题真人照」——但突破模式要的是**去人场景照**。为避免污染成熟的屏内换图逻辑，新增一个与之并列的 `fill_scene_in_box`，几乎完全复用其回填链路（`_nearest_ar` / `_cover_into` / 圆角 paste 回框，框外逐像素 = 原图），只改「生成什么」。

场景 prompt 来源复用项目已有成果（不新增 LLM 判断调用）：`ai_theme` + 产品画像 `in_screen_scene_of(profile)`；拿不到 / 主题抽象 → 回退一段固定的通用氛围背景 prompt。

设计文档：`docs/superpowers/specs/2026-07-07-突破式内嵌人像-design.md`（组件 1）。

## 具体改动点

- [1] 在 `core/photo_locator.py` 新增 `build_scene_fill_prompt(page, scene, product)`（或就近私有函数）：
  产出**去人纯场景** prompt。约束明确包含 "no people / no person / empty scene"（人物另画）+ 贴主题的实景内容（用传入的 `scene` 描述）。`scene` 为空时使用一段固定的**通用氛围背景**文案（柔和渐变 / 居家暖光 / 绿植氛围等，写死为模块级常量 `GENERIC_SCENE_PROMPT`）。不复用、不改动 `build_replace_prompt`。
- [2] 在 `core/photo_locator.py` 新增 `_gen_scene_bytes(client, model_id, page, scene, ar, product, max_retries=2)`：
  与现有 `_gen_photo_bytes` 同构（同样的 GenerateContentConfig / 纵横比 / 重试与 429 退避 / `_extract_image` + `_diagnose_no_image` 兜底），差异仅在 **prompt 用 [1] 的 `build_scene_fill_prompt`**，且**不强依赖 model_ref**（无人场景不需要人物参考图；若传了 model_ref 可不作为参考传入）。未返回图 / 被拦截 / 异常重试后仍失败 → 返回 None。
- [3] 在 `core/photo_locator.py` 新增 `fill_scene_in_box(client, model_id, shot_path, box_px, page, scene="", product=None)`：
  与 `replace_photo_in_box` 同构的回填——按 `box_px` 纵横比 `_nearest_ar` 选档 → 调 [2] `_gen_scene_bytes` 出无人场景照 → `_cover_into` 进框 → 圆角裁切（复用现有 radius 估值）→ paste 回 `box_px`，框外保持原图 → 落盘临时 PNG，返回路径。生成失败 / 读图失败 → 返回 None（让上层回退）。**不修改** `replace_photo_in_box`。
- [4] 新增 `tests/test_breakout_fill_scene.py`：
  (a) `build_scene_fill_prompt` 带 scene → prompt 含该 scene 关键词且含去人措辞（断言含 "no people" 类字样）；scene 为空 → prompt == 含通用氛围文案（断言用到 `GENERIC_SCENE_PROMPT`）。
  (b) `fill_scene_in_box` 回填后**框外逐像素 = 原截图**（monkeypatch `_gen_scene_bytes` 返回一张纯色图，断言 box 外像素与原图一致、box 内被替换）。
  (c) `_gen_scene_bytes` 上游返回空 → `fill_scene_in_box` 返回 None（兜底）。
  （验收：`.venv/bin/python -m pytest tests/test_breakout_fill_scene.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_fill_scene.py` 全绿
- 代码核对：`replace_photo_in_box` / `build_replace_prompt` / `_gen_photo_bytes` 未被修改（diff 仅为新增函数与常量）
- `fill_scene_in_box` 框外逐像素 = 原截图，box 内为生成场景

## 执行摘要
全部完成。

**执行摘要**

按 plan 92「具体改动点」全部落地，为突破式内嵌人像新增「框内无人纯场景背景」生成 + 回填能力，仅在 `core/photo_locator.py` 追加代码 + 新增 1 个测试文件（diff = 147 insertions / 0 deletions，成熟的屏内换图逻辑零改动）。

改了哪些文件：
- `core/photo_locator.py`（纯新增）：`GENERIC_SCENE_PROMPT` 常量 + `build_scene_fill_prompt`（去人纯场景 prompt，空 scene 回退通用氛围）、`_gen_scene_bytes`（与 `_gen_photo_bytes` 同构但不传 model_ref、prompt 走去人版）、`fill_scene_in_box`（与 `replace_photo_in_box` 同构回填，框外逐像素保原图）。
- 新增 `tests/test_breakout_fill_scene.py`：6 用例覆盖验收 (a)(b)(c)。

验收结果：
- `pytest tests/test_breakout_fill_scene.py` → 6 passed
- `git diff --stat core/photo_locator.py` → 147 insertions / 0 deletions，`replace_photo_in_box` / `build_replace_prompt` / `_gen_photo_bytes` 未被修改
- `fill_scene_in_box` 框外逐像素 = 原截图、box 内为生成场景（用例逐像素断言坐实）
