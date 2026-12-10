---
id: gen-title-per-step-text
title: gen_title 支持 per-step 文案覆盖
depends_on: []
---

# gen_title 支持 per-step 文案覆盖

## 背景 / 目标

**当前限制**:
- `gen_title` 两条引擎(pil/ai_artword)都从 `ctx.shared.slogan` 读文案,无法在 JSON 模板里给不同 step 配不同标题文案
- wide-canvas.json 文档明写"四句标题画的都是同一个 shared.slogan(gen_title 无 per-step 文案覆盖)",只能靠 text_style_id 造视觉差异
- 新模板 four-panel-showcase 需要四栏四句不同文案(效果图四栏标题各异),当前能力做不到

**目标**:
给 gen_title 加 `params.text` 参数:优先读它,回落 `ctx.shared.slogan`。这样:
- 单文案模板(dating/card-fan/pixelart-cards)零改动仍走 shared.slogan
- 多文案模板(four-panel-showcase)在 JSON 里给每个 gen_title step 配 `params.text`,各画各的
- 向后兼容,不破坏已有 38 个模板

## 具体改动点

- [1] 改 `demo/collage_poster/handlers/gen_title.py`:
  - 在 `_render_pil`(第400行 `title = str(ctx.shared.slogan or "")`)改成:
    ```python
    title = str(params.get("text") or ctx.shared.slogan or "").strip()
    ```
  - 在 `_render_ai_artword`(第357行 `title = str(ctx.shared.slogan or "")`)改成:
    ```python
    title = str(params.get("text") or ctx.shared.slogan or "").strip()
    ```
  - 在模块顶部注释(第1-10行 inputs/params 说明)的 params 示例里补充 `"text": "覆盖文案(可选,默认取 shared.slogan)"`
  - 验收命令:`pytest tests/test_handler_gen_title.py -v` (改到 gen_title handler,跑它的测试)

- [2] 在 `tests/test_handler_gen_title.py` 补充测试用例:
  - 写一个测试 `test_gen_title_per_step_text_override`:验证 `params.text` 覆盖 `shared.slogan`(pil 引擎)
  - 写一个测试 `test_gen_title_per_step_text_fallback`:验证 `params.text` 不给时回落 `shared.slogan`(pil 引擎)
  - 验收命令:`pytest tests/test_handler_gen_title.py::test_gen_title_per_step_text_override tests/test_handler_gen_title.py::test_gen_title_per_step_text_fallback -v`

- [3] 改 `demo/collage_poster/templates/wide-canvas.json`:给四个 gen_title step 各配不同 `params.text`,验证多文案能力
  - 在 `_doc` 段(第40-58行)把"四句标题画的都是同一个 shared.slogan(gen_title 无 per-step 文案覆盖)"改成"四句标题现可用 params.text 各配不同文案,这里为演示该能力给每栏配了不同 text"
  - 给四个 gen_title step 加 params.text:
    - t0(第160行):`"params": {"engine": "pil", "text_style_id": "block_caps", "text": "Clean paws, happy dogs"}`
    - t1(第163行):`"params": {"engine": "pil", "text_style_id": "yellow_pill_magenta_shadow", "text": "Bathe dirty dogs"}`(保留原 slogan 演示兼容)
    - t2(第166行):`"params": {"engine": "pil", "text_style_id": "block_caps", "text": "Spa day for pups"}`
    - wide_final(第169行):`"params": {"engine": "pil", "text_style_id": "yellow_pill_magenta_shadow", "text": "Book your bath"}`
  - 验收命令:启动 server,跑 wide-canvas 模板,目视四栏标题文案各不同且不报错

- [4] 跑相关测试保证无回归:
  - `pytest tests/test_handler_gen_title.py tests/test_template_card_fan.py tests/test_compose_cards.py -v`
  - 范围:`test_handler_gen_title.py`(直接改动)+ `test_template_card_fan.py`(卡片模板用 gen_title)+ `test_compose_cards.py`(gen_cards 内部调 gen_title 画卡片标题)

## 验收标准

1. **代码改动**:
   - `gen_title.py` 两处 `title =` 改成优先读 `params.get("text")`,回落 `ctx.shared.slogan`
   - 模块注释补充 `params.text` 说明
   - 跑 `pytest tests/test_handler_gen_title.py -v` 全通过(含新增的两个测试)

2. **测试覆盖**:
   - `test_gen_title_per_step_text_override`:断言给 `params.text="Custom"` 时画的是 "Custom" 不是 shared.slogan
   - `test_gen_title_per_step_text_fallback`:断言不给 `params.text` 时回落 shared.slogan
   - 跑 `pytest tests/test_handler_gen_title.py::test_gen_title_per_step_text_override tests/test_handler_gen_title.py::test_gen_title_per_step_text_fallback -v` 全通过

3. **wide-canvas 验证**:
   - `templates/wide-canvas.json` 的四个 gen_title step 各配了不同 `params.text`
   - 启动 `.venv/bin/python demo/collage_poster/server.py`,选 wide-canvas 模板,输入任意 slogan(如 "Bathe dirty dogs"),目视生成图四栏标题分别是配的四句不同文案,不是同一个 slogan 重复四次
   - _doc 段落说明更新正确

4. **无回归**:
   - 跑 `pytest tests/test_handler_gen_title.py tests/test_template_card_fan.py tests/test_compose_cards.py -v` 全通过
   - 已有不配 `params.text` 的模板(dating/card-fan/pixelart-cards)仍正常走 shared.slogan

## 执行摘要
All steps complete and verified. Let me print the completion markers.

---

## 执行摘要

`gen_title` 现支持 per-step 文案覆盖：`params.text` 非空则优先，否则回落 `ctx.shared.slogan`。

**发现的状态**：本 plan 的代码主体（`gen_title.py` 的 `_resolve_text` 逻辑 + 四条测试 + 模板四个 step 的 `params.text`）在本轮开始前已由前次运行落地。本轮做了复核、补文档、把模板文案/样式收敛到与 `_doc` 实测分析一致的状态，并按验收标准逐项自检。

**改动内容**（两个文件，零其它 Python 改动）：
- `handlers/gen_title.py` — 已有的 `_resolve_text(ctx, params)` 单点取文案（两条引擎共用，比 plan 字面的「两处各写一行」更干净的等价实现），本轮补模块头 params 示例的 `"text"` 说明。
- `templates/wide-canvas.json` — 四个 gen_title step 各配不同 `params.text`（Clean paws→Bathe dirty dogs→Spa day for pups→Book your bath），t1 用 `yellow_pill_magenta_shadow` 与 `_doc` 的跨缝实测对齐；`_doc` 里过时的「gen_title 无 per-step 文案覆盖」措辞已更正。

**验收结果**：
- `test_handler_gen_title.py` — 76 passed（含四条 per-step 文案测试）。
- 四条 per-step 测试单独跑 — 4 passed。
- 无回归 `gen_title + card_fan + compose_cards` — 108 passed。
- 模板 JSON 合法、schema 校验通过；离线全链路 smoke 实证四步各画各的文案、全局 slogan 从不泄漏。

一点说明：真实 server 目视出图属人工验收，且依赖当前不稳的第三方出图端点（见记忆），故 per-step 文案行为改用离线链走确定性验证，等价覆盖。
