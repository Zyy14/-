---
id: 18-sticker-style-orchestrator
title: orchestrator 接 params.sticker_style 人工覆盖并把风格传进 generate_sticker_bytes
depends_on: ["16-sticker-style-library", "17-sticker-style-llm-pick"]
max_retries: 3
---

## 背景 / 目标

把风格接进 orchestrator 的两条出图路径：首次生成（`generate` 主流程）和重新生成（`build_from_meta`）。最终风格由 `resolve_sticker_style(ai_theme, override)` 决定，其中 `override` 来自 `params.sticker_style`（人工覆盖优先级最高），缺省回落 `ai_theme["sticker_style"]`，再回落库 default。算出的 `style_id` 传进 `generate_sticker_bytes`。

依赖 16（`resolve_sticker_style`）与 17（`ai_theme` 里已带 `sticker_style`）。

## 具体改动点

- [1] 改 `core/orchestrator.py` 首次生成路径的参数解析处（`show_stickers` 等开关附近，约 `orchestrator.py:990-1000` 区域）：读 `sticker_style_override = (params.get("sticker_style") or "").strip() or None`，与其他开关并列传递到出图段。
- [2] 改 `core/orchestrator.py` 生成贴纸段（约 `orchestrator.py:389-396`）：在调用前 `from .sticker_gen import resolve_sticker_style` 算 `style_id = resolve_sticker_style(ai_theme, sticker_style_override)`；把 `generate_sticker_bytes(subj["subject"], client=client, model_id=model_id)` 改为传入 `style_id=style_id`。
- [3] 改 `core/orchestrator.py` 的 `build_from_meta` 重新生成路径（读 `meta["ai_theme"]` 处，约 `orchestrator.py:1034` 起）：同样读 `params.get("sticker_style")` 作 override，并在该路径的贴纸生成调用点传入 `resolve_sticker_style(ai_theme, override)` 的结果，保证重新生成时人工指定风格生效。
- [4] 自检两条路径签名一致、`style_id` 全程为合法 id（非法 override 已在 `resolve_sticker_style` 内回落）。（验收：`.venv/bin/python -c "import core.orchestrator"` 无导入错误）
- [5] 跑回归：`.venv/bin/python -m pytest tests/ -q` 确认未破坏既有 orchestrator/贴纸相关测试。

## 验收标准
- `.venv/bin/python -c "import core.orchestrator"` 无报错
- `.venv/bin/python -m pytest tests/ -q` 全绿（至少不因本改动新增失败）
- 代码审查：首次生成与 `build_from_meta` 两处都调用了 `resolve_sticker_style` 且把结果传进 `generate_sticker_bytes(..., style_id=...)`

## 执行摘要
All steps complete. Summary of what was done:

**对账发现**：plan 描述的 `build_from_meta` 路径在代码里不存在。真实结构是首次生成走 `generate_single`，而 `recompose_single`（plan 想象的 build_from_meta）是严格零 AI、从不重生贴纸像素。真正的「重新生成贴纸」AI 调用点是 `app.py:api_recompose_stickers_add`。

**改动**：
- `core/orchestrator.py`：`generate_single` 加 `sticker_style_id` kwarg 并归一为 override；贴纸生成段算 `resolve_sticker_style(ai_theme, override)` 传进 `generate_sticker_bytes(..., style_id=...)`。此前该调用没传 style_id，等于 plan 17 的 LLM 选择被静默忽略——这是本次修的实质 bug。
- `app.py`：`api_recompose_stickers_add` 在生成前算 `resolve_sticker_style(meta.ai_theme, 请求 sticker_style)`；并把人工覆盖从 `/api/generate` → `_run_job` → `_generate_product_images` → `generate_single` 按 `text_style_id` 同款贯通。

**验收**：`import core.orchestrator` 无报错；`pytest tests/ -q` 536 passed，4 failed——4 个失败全在文字视觉回归，是兄弟 plan（PillStyle.enabled 默认改动）的既有预期产物，与本 plan 无关，本次未碰任何文字渲染代码。
