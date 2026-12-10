---
id: 134-collage-poster-deterministic-pipeline
title: demo 骨架 + meetup pack + 确定性管线（读 pack / 步骤2 叠手机 / 落盘快照）
depends_on: []
max_retries: 3
---

## 背景 / 目标

主工具合成管线围绕「单手机 mockup」范式焊死，新增风格只能塞特例字段。要验证「AI 生素材
+ 固定步骤 + prompt 包驱动」这条新路，先在 `demo/collage_poster/` 建一个**独立、单向依赖
core、可随时删**的 demo（不改 `core/`、不改 `app.py`）。本 plan 只做管线里**零方差的确定性
部分**：读 pack.json、步骤2 用 `core.image_utils._composite_app_layer_im` 叠手机截图、产物
落盘 + pack 快照。AI 两步留给 plan 135。确定性部分是本 demo **唯一能写单测**的部分。

依据设计文档 `docs/superpowers/specs/2026-07-21-风格化上架图AI管线demo-design.md`。
注意：设计文档里的 `core.config.get_client` 实际在项目根 `config.py`（`import config`），
但本 plan 不涉及 AI 调用，仅记录以备 plan 135 使用。

## 具体改动点

- [1] 建目录结构 `demo/collage_poster/{packs,outputs,screenshots,static,tests}`（`outputs`
  放 `.gitkeep`），并加 `demo/collage_poster/README.md` 一句话说明用途 + 「独立可删、单向依赖
  core」。
- [2] 新增 `demo/collage_poster/packs/meetup.json`：按设计文档「pack JSON」schema 写全字段
  （`id/label/canvas{w,h}/background.prompt/phone{screenshot,anchor,tilt,top_frac,height_frac}/
  decor_and_text{slogan,instruction}`），值用设计文档 Meetup 奶油金示例。
- [3] 放手机屏截图：`screenshots/meetup_1.png`。若手头暂无真图，生成一张纯色占位 PNG（尺寸
  ~9:19.5 竖屏）写入该路径，保证确定性管线与单测不依赖真图也能跑；README 注明可替换为真图。
- [4] 新增 `demo/collage_poster/renderer.py`：薄封装步骤2。函数 `compose_phone(bg_im, screenshot_im,
  phone_cfg)`：把 pack 的 `anchor/tilt/top_frac/height_frac` 转成 `_composite_app_layer_im`
  能吃的 `app_box`/`layout` 入参（`_composite_app_layer_im(canvas, app, app_box=..., layout=...)`
  签名见 `core/image_utils.py:682`），返回叠好手机的 RGBA 图。**不读写文件、纯内存**。
- [5] 新增 `demo/collage_poster/pipeline.py` 的确定性骨架：`load_pack(path)`（解析 + 基本校验）、
  `run_deterministic(pack, bg_im)`（调 renderer 出 `底图_phone`）、`persist(run_dir, images,
  pack)`（把中间产物 + 成品 + **当次 pack 快照 json** 落到
  `outputs/<pack_id>_<时间戳>_<跑号>/`）。AI 步骤先留 TODO 占位，由 plan 135 填。
- [6] 新增 `demo/collage_poster/tests/test_pipeline.py`：覆盖 (a) `load_pack` 解析/校验；
  (b) 步骤2 几何**确定性**——同一 `bg_im`+`screenshot`+`phone_cfg` 连跑两次，输出逐像素一致
  （`ImageChops.difference` 无非零像素）；(c) `persist` 产出目录结构正确、pack 快照内容与输入
  一致。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py`）

## 验收标准

<!-- demo 为独立新目录，不改任何 core/ 模块，无主工具回归面，不跑 955 全量。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py` 全绿
- `.venv/bin/python -c "import config, core.image_utils"` 不报错（确认 demo 依赖的 core/根 config
  可正常 import，路径无误）
- `git diff --stat` 改动仅落在 `demo/collage_poster/` 下，未触及 `core/`、`app.py`、项目根其他文件
- 手工跑一次 `run_deterministic` + `persist`，`outputs/meetup_<ts>_1/` 下能看到 `底图_phone.png`
  与 `pack.snapshot.json`，手机位置逐像素可复现

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 134 在 `demo/collage_poster/` 下建了一个独立、单向依赖 core、可随时删的 demo，只实现管线的**零方差确定性部分**（读 pack、步骤2 叠手机、产物+快照落盘），AI 两步留 TODO 给 plan 135。全程未改 `core/`、`app.py`、根 config。

改动文件（全在 `demo/collage_poster/` 下）：
- **[1]** 目录结构 `packs/outputs/screenshots/static/tests`（`outputs/.gitkeep`）+ `README.md`（注明独立可删、单向依赖 core）。
- **[2]** `packs/meetup.json` — 按设计文档 schema 写全字段，用 Meetup 奶油金示例值。
- **[3]** `screenshots/meetup_1.png` — 1080×2340（~9:19.5）纯色占位 PNG，保证确定性管线/单测不依赖真图；README 注明可换真图。
- **[4]** `renderer.py` — `compose_phone(bg_im, screenshot_im, phone_cfg)` + `phone_cfg_to_app_box`，把 pack 的 `anchor/tilt/top_frac/height_frac` 翻译成 `_composite_app_layer_im` 的归一化 `app_box`（`w_frac` 由 `height_frac` 按截图宽高比反推、水平居中、`bottom` 锚定底边、`tilt→angle`），纯内存不落盘。
- **[5]** `pipeline.py` — `load_pack`（解析+校验 id/label/canvas/phone.screenshot/decor_and_text）、`run_deterministic`（调 renderer 出 `底图_phone`，步骤3 留 TODO）、`persist`（中间产物+成品+`pack.snapshot.json` 落 `outputs/<pack_id>_<时间戳>_<跑号>/`）、`make_run_dir`。
- **[6]** `tests/test_pipeline.py` — 覆盖 (a) load_pack 解析 + 6 类校验失败；(b) `compose_phone`/`run_deterministic`/`phone_cfg_to_app_box` 连跑两次逐像素一致；(c) persist 目录结构 + 快照内容与输入一致。

验收结果：
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py` → **12 passed**。
- `.venv/bin/python -c "import config, core.image_utils"` → IMPORT_OK。
- `git diff --stat` 改动仅 `demo/`（新增未跟踪目录）；`core/`、`config.py` 零 diff；`app.py` 的 diff 是前序 plan 130-133 遗留、本次未触及。
- 手工跑 `run_deterministic` + `persist` → `outputs/meetup_20260722-024202_1/` 下有 `底图_phone.png`(1284×2778) 与 `pack.snapshot.json`，连跑两次手机位置逐像素一致（`getbbox() is None`）。
