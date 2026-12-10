---
id: 152-gen-title-ai-artword
title: gen_title 接艺术字引擎（title_gen）+ 硬失败回退 PIL
depends_on: [151-gen-title-pil-engine]
max_retries: 3
---

## 背景 / 目标
`gen_title` 补第二条引擎——AI 艺术字（复用 `core/title_gen` 出透明 PNG），由模板
`params.engine == "ai_artword"` 选。贴回几何 demo 自持：按黑板 `geom.headline_center`
在内存里居中贴回 base（超画布等比缩入，纯 PIL），不引入 `orchestrator.paste_ai_headline_layer`
（文件路径版）。艺术字任一环硬失败自动回退 151 的 PIL，保证每张图恒有标题（对齐主工具兜底）。

## 具体改动点
- [1] 改 `demo/collage_poster/handlers/gen_title.py`：实现 engine=="ai_artword" 分支。
  - `main_color = title_gen.derive_main_color(base 背景字节)`；主/副拆标题（复用 151 已接的拆分口径）。
  - `data = title_gen.generate_title_bytes(main, sub, main_color=..., stroke/sub_color/shadow=palette 派生, style_id=params.get("style_id"), client=ctx.ai)`（参数名以 title_gen 公开 API 实际签名为准）。
  - 透明 PNG → demo 自持贴回：按 `geom.headline_center` 居中贴到 base，超画布时等比缩入，纯 PIL。产出 RGBA。
- [2] 艺术字硬失败回退 PIL：无图/安全拦截/抠图空/异常 → 捕获后改走 151 的 `add_headline` 路径（复用同一函数，不重复实现），失败仅 warning，保证恒有标题。
- [3] 扩 `demo/collage_poster/tests/test_handler_gen_title.py`（艺术字部分）：
  - monkeypatch 掉真实 `title_gen.generate_title_bytes`/`derive_main_color`，断言 engine=="ai_artword" 走艺术字路径、贴回中心 == `geom.headline_center`。
  - 艺术字返回空/抛错 → 回退 PIL（断言 add_headline 被调、仍产出图）。
  - **不打真实出图**。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_title.py`）

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_title.py` 全绿（含艺术字分派 + 回退 PIL）
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py`

## 执行摘要
## 执行摘要

`gen_title` 的第二条引擎已落地：`params.engine == "ai_artword"` 时复用 `core/title_gen` 出透明艺术字 PNG，由 demo 自持按 `geom.headline_center` 居中贴回（纯 PIL、不碰文件系统），任一环硬失败自动回退 151 的 PIL 通路。`core/` 零改动。

改了两个文件：

- `demo/collage_poster/handlers/gen_title.py`
  - ai_artword 分支：配色**只派生一次**（艺术字与回退 PIL 共用，降级不会二次调 LLM）→ `_render_ai_artword` → 返回 None 就 warning + 走 `_render_pil`。
  - `_render_ai_artword:derive_main_color(base)` 反推主色 → `resolve_title_style` 归一风格 → `_split_title` 外部预切主/副 → `generate_title_bytes(main, sub, main_color=…, stroke/sub_color/shadow=palette 派生, style_id=…, client=…)`。整段包 try，异常仅 warning。
  - `_paste_artword`：字节 → RGBA → 超画布等比缩入 → 按 geom 中心对齐 → `alpha_composite`。算式与 `orchestrator.paste_ai_headline_layer` 同源，差别是吃字节/吐内存图、落点直接用 geom 不重算。
  - `_split_title` 分段规则与 `Geometry._build` / `orchestrator._split_headline_text` 同源，支持 `style_main_words` 覆盖；自持而非 import core 私有函数。
  - `_render_pil` 加 keyword `overrides`，用 `_UNSET` 哨兵区分「没传」与「传了 None」（None 是合法值＝派生失败回落预设）。既有调用点行为不变。
- `demo/collage_poster/tests/test_handler_gen_title.py` +18 例（30 → 49），新增 `_ArtwordSpy` 与 `artword` fixture 全桩。

验收：`test_handler_gen_title.py` 49 passed，`test_engine.py` 32 passed。另跑 `demo/collage_poster/tests/` 全包 179 passed、`tests/test_title_gen.py` 30 passed，无回归。把 `socket.socket.connect` 换成抛错再跑本文件仍 49 passed，实测零网络。

两处与 plan 字面的差异：

1. `client` 不无条件传 `ctx.ai`。`generate_title_bytes` 要 google-genai 的 `client.models.generate_content` 形状，而 `ctx.ai` 是出图适配层、当前不暴露 `.models`，硬塞会每次白失败一轮。改成鸭子类型判断（`_artword_client`），形状对得上走注入口子1、否则让 title_gen 按 config 自取，两种情形各有测试；日后 ai_client 补上 `.models` 即自动生效。与 151 的 `derive_text_palette(client=None)` 同源判断。
2. 回退复用 `_render_pil`（内存版 `add_headline_im`）而非 plan 写的 `add_headline` —— 后者吃路径要落盘，与 handler 只吃/吐内存图冲突，理由同 151。
