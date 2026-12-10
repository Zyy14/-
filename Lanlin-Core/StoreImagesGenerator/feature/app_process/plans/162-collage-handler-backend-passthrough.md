---
id: 162-collage-handler-backend-passthrough
title: 门面 5 函数加 backend 形参，出图 handler 从 params 透传
depends_on: [161-collage-gemini-provider]
max_retries: 3
---

## 背景 / 目标
161 已让 gemini provider 可被门面分派，但 backend 还没打通到 handler / 模板。本 plan 让 backend 从模板/step params 一路透传到 provider：门面 5 个出图函数新增可选参数 `backend: str | None = None`（缺省读 `config` 默认，默认 = `chatgpt_image`，现有模板零改动、产物零漂移）；出图 handler 从 `params.get("backend")` 读并透传。取值：OpenAI 侧 `chatgpt_image`，gemini 侧 `gemini`。模板 JSON 每个出图 step 写 `"backend": "gemini"` 即切换，不写走默认。

## 具体改动点
- [1] 改 `ai_client.py` 门面 5 函数签名，各加末位关键字参数 `backend: str | None = None`，透传给 `_resolve_backend(backend)`（161 已建）：`text_to_image` / `text_to_images` / `image_to_image` / `phone_screen_replace` / `foreground_on_greenscreen`。缺省 `None` → `_resolve_backend` 回退默认 `chatgpt_image`，行为与现状一致。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py`）
- [2] 改 `handlers/ai_image.py`：`handle_ai_image` 从 `params.get("backend")` 读，透传给 `ctx.ai.text_to_image` / `image_to_image` 各调用点（含 size=="canvas" 与具体档两分支）。
- [3] 改 `handlers/gen_layer.py`：`handle_gen_layer` 从 `params.get("backend")` 读，透传给 `ctx.ai.foreground_on_greenscreen`（保持 `keep_raw` kw 既有拼装方式，backend 也走 kw 以免给 ctx.ai 替身强加位置参数）。
- [4] 改 `handlers/gen_cards.py`：同 [3]，`ctx.ai.foreground_on_greenscreen` 透传 backend。
- [5] 改 `handlers/gen_theme_photos.py`：`_gen_theme` / 单张路径给 `ctx.ai.text_to_images`（及该 handler 其它出图调用）透传 backend。
- [6] 改 `handlers/overlay_foreground.py`：`ctx.ai.foreground_on_greenscreen` 透传 backend。
- [7] 改 `handlers/place_phone.py`：`ctx.ai.phone_screen_replace` 透传 backend（从 params 读）。
- [8] handler 透传统一约定：backend 一律以关键字参数传（`backend=params.get("backend")`），值为 `None` 时门面走默认，保证单测里不实现该参数的 `ctx.ai` 替身若用 `**kwargs` 吸收即可；若替身是显式签名，则在 [9] 扩替身。

<!--
说明：不改任何模板 JSON 默认行为（不写 backend = chatgpt_image，产物零漂移）。切 gemini 由后续在具体模板 step 上写 "backend":"gemini" 完成，不在本 plan。
-->

## 验收标准
<!-- 改动模块：ai_client 门面签名 + 6 个出图 handler。逐个列出对应 handler 测试，禁止裸全量。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py` 全绿（门面加形参后默认路径不变 + backend 显式传能分派）
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_ai_image.py demo/collage_poster/tests/test_handler_gen_layer.py demo/collage_poster/tests/test_handler_gen_theme_photos.py demo/collage_poster/tests/test_handler_overlay_foreground.py demo/collage_poster/tests/test_handler_place_phone.py` 全绿（扩 `_AIStub`/替身记录收到的 backend，断言 `params.backend` 被透传；不写 backend 时替身收到 `None`）
- `test_handler_gen_cards.py` 若存在则并入上一条；不存在则在 `gen_cards` 对应现有测试或 `test_handler_overlay_foreground` 同类里补一条透传断言（执行时用 `ls demo/collage_poster/tests/ | grep gen_cards` 确认）
- 无回归：上述 handler 测试 + `demo/collage_poster/tests/test_ai_client.py` 一并跑全绿
- `.venv/bin/python -c "import inspect; from demo.collage_poster import ai_client; assert all('backend' in inspect.signature(getattr(ai_client,f)).parameters for f in ['text_to_image','text_to_images','image_to_image','phone_screen_replace','foreground_on_greenscreen'])"` 通过（5 门面均有 backend 形参）

## 执行摘要
All steps complete and verified.


## 执行摘要

plan 162 已完整实现：backend 从模板/step params 一路透传到 provider，`core/` 零改动。

**改了什么**（7 个源码 + 7 个测试）：

- `ai_client.py` 门面 5 函数（`text_to_image`/`text_to_images`/`image_to_image`/`phone_screen_replace`/`foreground_on_greenscreen`）各加末位可选参数 `backend: str | None = None`，透传给 161 已建的 `_dispatch_rgba`/`_dispatch_rgba_many` → `_resolve_backend`。缺省 None 回退 config 默认（chatgpt_image），现有模板零改动、产物零漂移。
- 6 个出图 handler（`ai_image` / `gen_layer` / `gen_cards` / `gen_theme_photos` / `overlay_foreground` / `place_phone`）从 `params.get("backend")` 读，**一律以关键字**透传给 `ctx.ai` 出图函数。
- 6 个测试文件的 `ctx.ai` 替身签名补 `backend=None` 并记录，各加 2 条断言：写 `backend:"gemini"` → 替身收到 `"gemini"`；不写 → 收到 `None`。gen_cards 无独立测试文件，按现状写进已有其 `_AIStub` 的 `test_compose_cards.py`。

**验收结果**（全部实跑通过）：

- `test_ai_client.py` — 34 passed。
- 6 个 handler 测试 + `test_ai_client.py` 一并跑 — **132 passed**，无回归。
- `inspect` 断言 5 门面均有 backend 形参 — 通过。
- `git diff --name-only core/` 为空。`test_handler_analyze_theme.py` / `test_template_four_panel_showcase.py` 的脏状态为会话起始既有，非本 plan 引入。
