---
id: 141-collage-poster-four-image-set
title: collage_poster 从单张发展成「一套 4 张」上架图（1 人像海报 + 3 纯UI展示）
depends_on: []
max_retries: 3
---

## 背景 / 目标

当前 `demo/collage_poster/` 一个 pack 只产**一张**成品（单 `screenshot` + 单 `slogan`，三步管线跑一次）。dating 这张人像海报已认可，现在要发展成 **App Store 常见的一套 4 张**：

- **第 1 张 = hero**：人像海报，沿用现状（人像+场景大背景 + 平躺倾斜 AI 贴屏手机 + 主题装饰）。
- **第 2/3/4 张 = showcase**：纯 UI 展示版式——**不放人像**，干净渐变背景 + **正面直立手机**（走 core 自带机身框的 PIL 贴屏，零 AI 贴屏、UI 清晰）+ 各自功能标题文案。**后 3 张共用同一张生成的干净背景**。

整套保持系列感（同 App、同主题色、同字体气质、同装饰语言），每帧只换**截图 + slogan**（及必要的版式差异）。gallery 已按「同批次横排一行」展示，正好把一套 4 帧排成一行，前端几乎不动。

真实功能页截图由用户补齐 `screenshots/dating_1..4.png`；本 plan 先把**结构 + 管线 + 服务端**打通，占位可暂复用现有截图。

## 具体改动点

- [1] **Pack schema 升级（向后兼容）**：`packs/dating.json` 引入 `frames` 数组，同时保留顶层 `background`/`app`/`canvas` 作为**共享基底**。
  - 顶层新增 `showcase`（干净背景生成用）：`{ "background": { "prompt_hint": "以App主题色做的干净竖向渐变，顶部/底部留白，无人物无文字无UI" } }`。
  - `frames`：每个元素 `{ "type": "hero"|"showcase", "screenshot", "slogan", "instruction"(可选覆盖), "phone"(可选覆盖) }`。
  - hero 帧的 `phone` 缺省继承现有顶层 `phone`（ai 模式、平躺倾斜、scale/offset/rotate）；showcase 帧的 `phone` 缺省用一套直立参数（composite 模式：`anchor:"bottom"`、`tilt`、`top_frac`、`height_frac`，复用 `compose_phone`→core 机身框，无需 mockup）。
  - **兼容**：无 `frames` 的旧 pack（meetup）＝「单 hero 帧」，行为零漂移。
  - （验收：`.venv/bin/python -c "import json,glob; [json.load(open(p)) for p in glob.glob('demo/collage_poster/packs/*.json')]"` 全部合法）

- [2] **pipeline.py 帧化**：新增 `iter_frames(pack) -> list[frame_ctx]` 把 pack 展开成规范化帧列表（合并共享基底 + 帧覆盖），无 `frames` 时回退单帧。
  - 新增 `run_frame(pack, frame, shared_bg=None) -> dict`：按 `frame.type` 分派——
    - hero：`_render_bg_step` 走人像图生图（现状）→ `run_deterministic`(ai) → `render_final`。
    - showcase：**若传入 `shared_bg` 则复用**，否则 `render_showcase_bg(pack)` 生成一张干净渐变背景 → `compose_phone`(直立，PIL) → `render_final`。
  - 新增 `render_showcase_bg(pack)`：以 `showcase.background.prompt_hint` + App 截图为参考生成干净背景（无人像，故不喂 person），`_fit_cover` 到画布。
  - `render_final` 复用现状（每帧各自 slogan/instruction）。
  - `run_full` 改为遍历 frames、对 showcase 帧**只生成一次共享背景**再复用，返回 `{"frames": [ {底图_bg, 底图_phone, 成品}, ... ]}`。
  - （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q`）

- [3] **renderer.py**：确认 showcase 直立手机走 `compose_phone`/`phone_cfg_to_app_box`（已存在，core 机身框），必要时补一个「居中、底部锚定、占画布高比例」的默认 phone_cfg。`compose_ai_phone`（hero 用）保持不动。无新几何则本步仅是参数默认，不改函数。

- [4] **server.py 出一套**：`_run_batch` 从「跑 count 个随机变体」改为「跑一套 = len(frames) 帧」。
  - 同一 `batch_ts` 下，`run_no` = 帧序号（1..N），每帧落 `outputs/<pack_id>_<ts>_<run_no>/`，gallery 天然把一套排成一行（无需改 `_scan_gallery`/前端）。
  - showcase 共享背景在 `_run_batch` 内**生成一次**、传给各 showcase 帧，省 AI 额度。
  - 单帧失败仍落 `.error.txt` 不炸整套（沿用现有语义）。
  - `count` 语义：改为「跑几套」（默认 1）；每套 N 帧，run_no 用 `set*100+frame` 或分组键区分（择一，见验收）。第一版可先固定 count 表示套数、暂只支持 1 套简化。
  - （验收：起 server `POST /generate {pack_id:"dating",count:1}` 后，`/gallery` 返回该 batch 含 4 个 run，run_no 1..4；hero 帧有人像、showcase 帧无人像且手机正面直立）

- [5] **测试**：`tests/test_pipeline.py` 增
  - `test_iter_frames_expands_set`：dating 展开成 4 帧、type 顺序 hero,showcase,showcase,showcase。
  - `test_iter_frames_legacy_single`：meetup（无 frames）回退 1 个 hero 帧。
  - `test_run_frame_showcase_reuses_shared_bg`：mock 背景/贴屏，断言 showcase 帧传入 shared_bg 时**不再调**背景生成。
  - `test_run_frame_hero_uses_ai_phone` / `test_run_frame_showcase_uses_compose_phone`：分派正确（mock 掉 AI）。
  - 保留现有 28 用例全绿。
  - （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q`）

## 验收标准

- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q` 全绿（含新增帧化用例）。
- 无回归（直接上游）：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py` —— 该文件已覆盖 pipeline/renderer/ai_client 的 demo 侧调用；demo 与主工具隔离，不牵动 `tests/` 主套件。
- 起 server 对 dating 生成一套：`/gallery` 该批次含 4 个 run（run_no 1..4）；肉眼确认第 1 张人像海报、第 2-4 张无人像+正面直立手机+各自文案，且 2-4 张背景一致（共享）。
- meetup 生成行为零漂移（仍单张 hero）。

## 拆分说明（可选，若一次会话嫌大）

可按依赖拆两步：**141a** = schema + pipeline 帧化 + 测试（步骤 1/2/3/5，不动 server，用单测验收）；**141b** = server 出一套 + 前端联跑（步骤 4）。141b depends_on 141a。

## 执行摘要

已实现「一套 4 张」（1 hero 人像海报 + 3 showcase 纯UI展示）：

- **schema**（`packs/dating.json`）：新增 `frames` 数组（type: hero/showcase）+ 顶层 `showcase.background.prompt_hint`；顶层 `phone`/`decor_and_text` 保留为 hero 缺省兼 load_pack 校验。占位截图 `dating_2/3/4.png` 暂复制自 dating_1，待换真实功能页。
- **pipeline.py**：新增 `iter_frames`（展开规范化帧，无 frames 回退单 hero）、`_frame_pack`（帧覆盖回 pack 视图，不改现有分步函数签名）、`render_showcase_bg`（无人像干净渐变背景，只喂 App 截图作参考）、`run_frame`（按 type 分派：hero→人像背景+ai贴屏，showcase→干净背景+直立 PIL 贴屏 compose_phone）；`run_full` 改为遍历 frames、**showcase 帧共用一张背景**（省 AI），返回 `{"frames":[...]}`。`_SHOWCASE_PHONE_DEFAULT` = 直立居中底锚。
- **server.py**：`_run_batch` 从「count 变体」改为「count 套×N 帧」，同套同分组键、run_no=帧序号（gallery 天然排成一行），showcase 背景每套生成一次；count 语义=套数，夹 1..4。`_scan_gallery`/前端未改。
- **测试**：`test_pipeline.py` 增 5 例（iter_frames 展开/回退、run_frame hero/showcase 分派、run_full 共享背景），共 33 passed。

**未做/待办**：真实 dating_2/3/4 功能页截图需用户替换；未起 server 实跑（消耗 API 额度，待用户确认）；`run_and_persist`（未被调用的旧单图助手）保留未改。
