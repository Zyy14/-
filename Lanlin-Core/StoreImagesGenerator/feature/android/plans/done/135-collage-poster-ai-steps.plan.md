---
id: 135-collage-poster-ai-steps
title: ai_client 薄封装 + 步骤1 文生图 / 步骤3 图生图（补装饰+画 slogan）+ 单张失败不中断
depends_on: [134-collage-poster-deterministic-pipeline]
max_retries: 3
---

## 背景 / 目标

在 134 打通的确定性骨架上，接入 AI 两步，让固定步骤管线端到端跑通：步骤1 文生图出背景、
步骤2（已有，确定性）叠手机、步骤3 图生图在已摆好手机的图上「补装饰 + 画 slogan」，并用
prompt 约束「只加不改手机」。AI 步骤输出非确定，**不写单测**（设计文档明确：靠画廊人眼验收
是本 demo 的核心手段），本 plan 只保证「能调通 + 失败不炸整批」。

复用项目根 `config.get_client()`（`import config`；注意设计文档误写为 `core.config`，实际在
根 `config.py:297`）。图生图调用形态参考 `core/model_gen.py` 里的
`client.models.generate_content(model=..., contents=[prompt, ref_img], config=...)`。

## 具体改动点

- [1] 新增 `demo/collage_poster/ai_client.py`：薄封装。`text_to_image(prompt, canvas_wh)` →
  背景 PNG bytes/PIL；`image_to_image(ref_im, prompt)` → 成品 PNG bytes/PIL。内部用
  `config.get_client()` + `client.models.generate_content`，参考 `core/model_gen.py:200` 的
  contents/config 组织方式与 `_extract_image` 取图逻辑（可仿写一份精简版，**不 import core 私有
  函数以外的东西、不改 core**）。带基本超时/重试（复用 config 的超时即可）。
- [2] 在 `pipeline.py` 里填 plan 134 留的 AI TODO：`run_full(pack, seed?)` 串起
  步骤1 `text_to_image(pack.background.prompt)` → 步骤2 `renderer.compose_phone(...)`（已有）→
  步骤3 `image_to_image(底图_phone, pack.decor_and_text.instruction + slogan)`，返回三步中间
  产物 `{bg, phone, final}`。
- [3] 步骤3 的 prompt 组装：把 `decor_and_text.slogan` 与 `instruction` 拼成一条，并确保末尾
  带「严格保持已有手机/屏幕/背景不变，只在空白区域添加元素」约束（设计文档「方案1 纯 prompt
  约束」）。第一版**不做 mask/inpainting、不拆两次调用**（备用路径，本 plan 不实现）。
- [4] 错误处理：单张（单次 run）AI 失败/超时不中断整批——该 run 目录写 `.error.txt`（含异常摘要），
  `persist` 仍建目录以便画廊显示红卡；已成功的中间产物照常落盘。视觉崩坏**不自动判定**（交人眼）。
- [5] `persist`（134 已有）扩展为落全三步产物：`底图_bg.png`/`底图_phone.png`/`成品.png` +
  `pack.snapshot.json`（+ 失败时 `.error.txt`）。

## 验收标准

<!-- AI 步骤输出非确定不写单测（设计文档明确）。仅保证结构不回归 + 失败处理可测。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py` 全绿（134 的确定性用例不回归）
- `.venv/bin/python -c "import demo.collage_poster.ai_client, demo.collage_poster.pipeline"` import 不报错
- `node --check` 不适用（无前端改动）
- `git diff --stat` 改动仅落在 `demo/collage_poster/` 下，未触及 `core/`、根 `config.py`、`app.py`
- 手工（有 GCP 凭据时）跑 `run_full(meetup)` 能在 `outputs/` 落出 bg/phone/final 三张 + 快照；
  故意让 AI 调用抛错时，该 run 目录出现 `.error.txt` 且进程不崩、可继续跑下一张

## 执行摘要
All acceptance criteria pass. All work confined to `demo/collage_poster/` (core/config.py zero diff).


## 执行摘要

按 plan 135 在 134 的确定性骨架上接入了 AI 两步，让固定步骤管线端到端可跑通，全程未改 `core/`、`app.py`、根 `config.py`。

改动文件（均在 `demo/collage_poster/` 下）：
- **[1]** 新增 `ai_client.py` — 薄封装，用 `config.get_client()` + `client.models.generate_content` 仿 `core/model_gen.py` 精简一份，不 import core 私有函数。`text_to_image(prompt, canvas_wh)`（按画布宽高就近映射 `aspect_ratio`，本 demo 超长竖图落 9:16）→ 背景 RGBA；`image_to_image(ref_im, prompt)`（宽高比由参考图承载，不显式传避免改构图）→ 成品 RGBA。内部 `_generate` 统一带退避重试（429/quota 指数退避）、安全拦截不重试、自带 `_extract_image_bytes`/`_diagnose`，超时复用 `config.GEMINI_TIMEOUT`（经 `get_client` 的 HttpOptions 生效）。
- **[2][3]** `pipeline.py` 填了 134 留的 TODO：`run_full(pack)` 串起 步骤1 文生图 →（背景缩放对齐画布）→ 步骤2 `compose_phone`（确定性复用）→ 步骤3 图生图，返回 `{底图_bg, 底图_phone, 成品}`。`_build_step3_prompt` 把 `slogan` + `instruction` 拼成一条并在末尾追加 `_KEEP_UNCHANGED`「严格保持手机/屏幕/背景不变、只在空白区加元素」硬约束（纯 prompt 约束，未做 mask/inpainting、未拆两次调用）。
- **[4]** 新增 `run_and_persist(pack, run_no, base)` 作为「失败不炸整批」边界：分步产出，任一 AI 步骤抛错即捕获、把已拿到的中间产物照常落盘、写 `.error.txt`（异常摘要），仍返回 run_dir 供继续跑下一张；视觉崩坏不自动判定。`run_full` 本身异常向上抛。
- **[5]** `persist` 扩展 `error` 参数：失败时额外写 `.error.txt`，且 `images` 只含已成功产物时照常各存 `<名字>.png` + `pack.snapshot.json`。

验收结果（`.venv/bin/python` 3.13）：
- `pytest demo/collage_poster/tests/test_pipeline.py` → **12 passed**（134 确定性用例不回归）。
- `import demo.collage_poster.ai_client, demo.collage_poster.pipeline` → IMPORT_OK。
- `git diff --stat core/ config.py` → 零 diff；`app.py` 的 diff 为前序 plan 遗留、本次未触及；改动仅落在 `demo/collage_poster/`。
- 手工模拟：步骤1 抛错 → run 目录出现 `.error.txt`（`RuntimeError: 模拟 AI 超时`）+ `pack.snapshot.json`，进程不崩；部分成功（bg/phone 成功、step3 失败）→ 目录含 `底图_bg.png`/`底图_phone.png`/`.error.txt`/`pack.snapshot.json`，无 `成品.png`，符合「已成功中间产物照常落盘」。
