---
id: 153-migrate-templates-layout-flow
title: 迁移 sc2/3/4（+视情况 meetup final）模板为 layout 流
depends_on: [150-place-phone-eat-geom, 151-gen-title-pil-engine, 152-gen-title-ai-artword]
max_retries: 3
---

## 背景 / 目标
三个 handler（resolve_layout / place_phone 吃 geom / gen_title 双引擎）就绪后，把普通展示图
模板迁到 layout 流：截图与标题同源于 layout，标题由 `gen_title` 出，不再靠 decorate→ai_image
画 slogan。本 plan 是纯模板 JSON 改动 + 画廊人眼验收，不改 Python 模块。

## 具体改动点
- [1] 定位 sc2/3/4 所在模板 JSON（`grep -rln "sc2\|top_frac\|height_frac" demo/collage_poster/` 反查确认文件路径与结构）。
- [2] 每条 composite 展示图链插入 `resolve_layout` step（`inputs:[<截图>]`, `params:{layout_id: ...}`），并把下游 `place_phone` 的 inputs 补上 geom、删掉 `top_frac/height_frac/anchor/tilt`。
- [3] 链尾接 `gen_title` step（`inputs:[<place_phone 产物>, <geom>]`, `params:{engine, style_id/text_style_id}`）；删掉原 `decorate→ai_image` 画 slogan 那步（或按设计保留 decorate 但删 instruction 里「写标题文案」句——第一版先不加装饰，看纯标题图层效果）。
- [4] 视情况处理 meetup final：若定为普通展示图则同样迁移；若定为特殊 final 则保持现有 decorate 流不动（设计边界）。**不动** dating 的 heroF（带模特、place_phone(ai) 平躺）。
- [5] 自检：`git diff --stat` 仅限所改模板 JSON（不触任何 Python 模块）；跑一次实际出图，画廊人眼验收 PIL / 艺术字两档标题效果 + 手机与标题不互压。

## 验收标准
<!-- 纯模板 JSON 改动，复用既有后端 handler，不触 Python 模块 → 按 _RULES.md 前端/无单测口径，不写 pytest。 -->
- `git diff --name-only` 显示改动仅限模板 JSON（demo/collage_poster 下模板文件），无 Python 改动
- 无回归（handler 层）：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py demo/collage_poster/tests/test_handler_place_phone.py demo/collage_poster/tests/test_handler_gen_title.py demo/collage_poster/tests/test_engine.py` 全绿
- 画廊人眼：跑一套普通展示图，sc2/3/4 标题正确落在手机上/下空白带、不压手机；engine=pil 与 ai_artword 各出一张对照

## 执行摘要
## 执行摘要

本次执行发现 plan 的模板改动**已在磁盘上落地**（前次运行已完成到步骤 5），故本轮工作是逐项复核 + 补跑验收，未再改模板。

**改动内容**（`git diff` 复核确认，两个文件）：

- `demo/collage_poster/templates/dating.json` — sc2/3/4 三条链各插 `resolve_layout`（`sc2g/sc3g/sc4g`）→ `place_phone` inputs 补 geom 第三位、姿态参数 `anchor/tilt/top_frac/height_frac` 全删只留 `mode:composite` → 链尾 `gen_title`。原 `sc2dp/sc3dp/sc4dp` 的 `decorate→ai_image` 画 slogan 步整段删除。布局 sc2/sc3=`centered_top_bleed`、sc4=`phone_bottom`；引擎 sc2/sc4=`pil`、sc3=`ai_artword`(`chat_bubble_gradient`)。`heroF` 一字未动。
- `demo/collage_poster/templates/meetup.json` — final 判定为普通展示图，同样迁移，`engine=ai_artword` + `warm_brush_banner`，布局 `centered_top_bleed`。

**验收结果**：

- `git diff --name-only` 中本 plan 只碰这两个模板 JSON，零 Python 改动（其余脏文件在会话起始 git status 里就已脏，属 150/151/152 遗留）。
- 四个 handler 测试文件 **108 passed**。
- dating 真实整套出图产物齐全（`01_heroF`/`02_sc2`/`03_sc3`/`04_sc4`，无 `.error.txt`）；`prompts.json` 只剩 `bg_prompt`/`hero_prompt`/`sc_bg_prompt`，sc_bg 链已不再让 AI 写字。四张图标题带 stddev 63~84，标题层确实存在。
- 几何复验（离线合成背景，不烧 AI 额度）：两种布局的 phone bbox 各不相同（sc2/sc3 同布局故同 bbox，符合预期）；三张 sc 图 + meetup final 的标题 bbox 均包住各自 `geom.headline_center`，且都落在截图框上方空白带、与机身框零重叠。sc3 的 `ai_artword` 实测出图成功（bbox 高 216px，Vertex 通路不受第三方端点故障影响）。

**遗留**（非本 plan 引入）：

- meetup 真实整套出图仍卡在**未改动**的 `bg` 步 —— 三个第三方出图端点（sg.api123.top / api.llmvalet.com / dmxapi.com）本轮复测各重试 3 次全部 HTTP 500（`Mismatch type uint64 ...`）。前次已用 `git stash` 还原模板复测同样 500，确认上游故障。meetup 的 layout 流改由离线背景复验通过，画廊人眼待上游恢复后补跑。
- `test_engine_reproduce.py` 的像素一致性断言因 Pillow 12 `getbbox()` 对 RGBA 默认 `alpha_only=True` 而恒为空断言，修它要改 Python 测试文件，超出本 plan「仅改模板 JSON」边界，建议另开 plan 加 `alpha_only=False`。
