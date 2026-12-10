---
id: 146
title: 结果页即时调整——标题类型（普通/艺术字风格）可切换 + 截图编辑器显示真实艺术字
depends_on: [145]
---

## 背景 / 目标

`headline_mode`（pil / ai_artword）与 `title_style_id` 目前在**生成时**由加权池逐套定死、写进
meta，结果页无法改。两个待办：

1. 即时调整栏加「标题类型」下拉（普通标题 + 各艺术字风格），让用户在结果页二选一切换。
2. 「调整截图」编辑器里的 ✍ 文字标记，当图是艺术字时显示真正的艺术字图层（所见即所得），
   而非现在恒显示的 PIL 文字。

核心约束：`recompose_single` 是**纯 PIL 零 AI** 契约，只能贴回已缓存的 `__headline_ai.png`。
故切换代价不对称：
- 艺术字 → 普通标题：即时（PIL 重画）。
- 艺术字 → 当前已缓存的同风格：即时（重贴图层，recompose 已支持）。
- 普通 → 艺术字 / 换个未缓存风格：须现调 AI 生成一张 → **走异步 job**（仿「换模特」
  `_run_model_regen_job` / `/api/recompose/model_regen`），绝不破坏 recompose 零 AI 契约。

## 具体改动点

- [1] `core/orchestrator.py` `recompose_single`：新增可选 `params["headline_mode"]` 覆盖。
  仅当值为 `"pil"` 时生效——强制走 PIL 标题分支，**并把 `meta.headline_mode` 更新为 `"pil"`
  写回**（这是唯一会改标题四键的地方，故要在 meta.update 里显式列出 headline_mode='pil'，
  且此时不再天然保留旧的 ai_artword）。缺省（None/其它值）→ 完全维持现状（读 meta 分叉、
  四键靠 update 不列而保留）。这样「艺术字→普通」即时生效并持久。验收：`tests/test_recompose.py`
  加例——meta.headline_mode=ai_artword 的图带 params.headline_mode='pil' recompose 后
  meta 变 pil 且不再贴图层；不带该参数时四键仍保留、仍贴回图层（复用现有 fixture）。

- [2] `core/orchestrator.py` 新增 `regen_ai_headline(rel_path, product_id, title_style_id, model)`
  （允许调 AI，供 job 调用，**不放进 recompose_single**）：
  - 载入 meta + 校验图层（无 layers 直接返回错误）。
  - 若 `meta.headline_mode=="ai_artword"` 且 `meta.title_style_id==resolve_title_style(override)`
    且 `headline_ai_path` 存在 → 跳过生成（复用缓存图层），直接进第 4 步。
  - 否则：从持久图层重建输入——`bg_bytes = bg_path 读字节`、`screenshot_path = app_path`、
    `text_style_obj = get_text_style(meta.text_style_id)`（含 font_id 注入）、
    `palette_overrides = _apply_text_palette(..., existing=meta.text_palette, allow_derive=False)`、
    `title = meta.title`、`ai_theme = meta.ai_theme`、`client=config.get_client()` /
    `model_id=config.resolve_model(model)`。复用 `_try_ai_artword_headline` 的内部生成逻辑
    （反推主色→build prompt→generate_title_bytes→save_layer_bytes），拿到 `_headline_ai_meta`
    片段（title_style_id/main_color/headline_ai_layer）。硬失败（返回 None）→ 返回 error，
    **不改 meta**（保持原状，前端提示失败）。
  - 成功 → `meta.update` 四键（headline_mode='ai_artword' + 片段三键）并 save_meta。
  - 调 `recompose_single(rel_path, product_id, {})` 原位重画（此时读 meta.headline_mode==
    ai_artword → 纯 PIL 贴回刚缓存的图层）。返回 recompose 结果。
  - 注意：`_try_ai_artword_headline` 现在会直接把图层贴到传入的 tmp_out；为复用其「生成+落盘」
    而不贴图，抽出内部 `_generate_ai_headline_layer(...) -> dict|None`（只生成+落盘+返回片段，
    不 paste），让原 `_try_ai_artword_headline` 与新 `regen_ai_headline` 都调它。生成路径像素
    零漂移（只是把落盘逻辑抽函数）。验收：`tests/test_title_gen.py` / `tests/test_recompose.py`
    加例——stub `title_gen.generate_title_bytes` 返回假 PNG，regen 后 meta 四键写对 + 图层落盘 +
    产物含贴回像素；复用当前风格+图层在时不调 generate（用 `_no_ai_guards` 断言）。

- [3] `app.py` 新增 `_run_headline_regen_job(job_id, product, rel_path, title_style, model)`
  （仿 `_run_model_regen_job`）+ 端点 `POST /api/recompose/headline_regen`（JSON：product_id /
  rel_path / title_style / model）。越权校验同款（rel_path.startswith(pid) + _safe_output_path）。
  job 调 `generator.regen_ai_headline(...)`，结果含 rel_path + mtime（cache-buster）。
  前端轮询 `/api/job/<id>`。验收：`tests/test_recompose.py`（或复用既有 api 测试模式）——
  stub regen_ai_headline，打端点验 job 建立 + 参数透传 + 越权 403。

- [4] `app.py` `/api/recompose` 端点透传 `headline_mode`：`data.get("headline_mode")` 为
  `"pil"` 时放进 params（其它值忽略，AI 切换走 job 端点而非此路由）。

- [5] `core/orchestrator.py` `render_headline_preview`：函数顶部加 AI 分支——
  `meta.headline_mode=="ai_artword"` 且 `headline_ai_path`（或 meta.headline_ai_layer 相对路径）
  存在时，读该图层、按 alpha bbox 裁切、镜像 `paste_ai_headline_layer` 的 fit-scale
  （`scale=min(1, W/lw, H/lh)`）算几何：`w_frac=scaled_crop_w/W`、`h_frac=scaled_crop_h/H`、
  `dx_frac/dy_frac = (裁切中心 - 图层中心)*scale / 画布边`（图层整体贴在几何中心，故裁切偏移即
  marker 偏移），返回 `{ok, has_title:True, data_url(裁切PNG), w_frac,h_frac,dx_frac,dy_frac}`。
  图层缺失/损坏 → fall through 到现有 PIL 渲染分支（不破坏普通标题）。前端 `openAppEditor` /
  `buildAppEditorModal` 已通用消费该 shape（textPreview），**无需前端改动**。验收：
  `tests/test_recompose.py` 加例——AI 图返回图层裁切图 + 几何合理（w/h_frac∈(0,1]）；
  PIL 图与老快照仍走 PIL 分支不变。

- [6] `static/app.js` `attachRecomposeBar`：加 `rc-headline` 下拉——首项 `普通标题`(value=`pil`)
  + `window._TITLE_STYLES`（loadTitleStyles 已拉，复用；空则只有「普通标题」项）各风格
  (value=style id, label 前缀「艺术字·」)。初值：`m.headline_mode=='ai_artword'` → 选中
  `m.title_style_id`（缺则第一项艺术字）；否则选 `pil`。change 路由：
  - `pil` → 走 `recomposeCard`（即时 PIL）。
  - 艺术字风格 id → 新 `submitHeadlineRegen(bar, card, styleId)`：POST
    `/api/recompose/headline_regen`，卡片加 `.recomposing` loading，轮询 job（仿 pollSwapJob），
    done 后原位刷新 img（cache-buster）。失败 showAlert 并把下拉复位。
  `recomposeCard` body 里：仅当 `rc-headline=='pil'` 时带 `headline_mode:'pil'`，否则不带该键
  （让后端读 meta 保持艺术字、其它编辑照常重贴图层）。验收：`node --check static/app.js` +
  人工浏览器（切普通即时变、切风格出 loading 后变、AI 图开「调整截图」marker 显示艺术字）。

## 验收标准

- `.venv/bin/python -m pytest tests/test_recompose.py tests/test_title_gen.py tests/test_breakout_recompose.py`
  全绿（在仓库根目录跑，见 [[pytest-invocation]]）。
- `node --check static/app.js` 通过。
- `git diff --stat` 仅限：`core/orchestrator.py`、`app.py`、`static/app.js`
  （若加 CSS loading 态则含 `static/style.css`）。
- 手动：结果页切「普通标题」即时生效；切某艺术字风格出 loading→变；再切回同风格即时（复用缓存）；
  AI 艺术字图点「🖼 调整截图」，✍ 标记显示真实艺术字图层且拖拽保存位置生效。

## 执行摘要

已全部实现并通过验收：

- 步骤 1（orchestrator）：`recompose_single` 加 `force_pil_headline`（仅认 `params.headline_mode=='pil'`）
  → 无视 meta 的 ai_artword 走 PIL，并在 meta.update 里显式落 `headline_mode='pil'` 持久化。
- 步骤 2（orchestrator）：抽出 `_generate_ai_headline_layer`（只生成+落盘不贴），原
  `_try_ai_artword_headline` 改为「调它 + 贴回」；新增公开 `regen_ai_headline`（允许调 AI，
  幂等复用缓存图层，从持久图层重建输入，硬失败不改 meta）。
- 步骤 3/4（app.py）：新增 `_run_headline_regen_job` + `POST /api/recompose/headline_regen`
  （越权校验同 model_regen）；`/api/recompose` 透传 `headline_mode='pil'`。
- 步骤 5（orchestrator）：`render_headline_preview` 顶部加 AI 分支
  `_render_ai_headline_preview`（返回图层裁切 PNG + fit-scale 几何），缺失/损坏回落 PIL。
- 步骤 6（app.js）：`attachRecomposeBar` 加 `rc-headline` 下拉；`submitHeadlineRegen` +
  `pollHeadlineRegenJob` 走异步 job；`recomposeCard` 仅选「普通标题」时带 `headline_mode:'pil'`。
- 补充：`core/__init__.py` / `generator.py` 再导出 `regen_ai_headline`（job 经 generator 调用）。

验收：`.venv/bin/python -m pytest tests/test_recompose.py tests/test_title_gen.py
tests/test_breakout_recompose.py` 全绿（含 8 个新增用例）；`node --check static/app.js` 通过；
diff 仅限 orchestrator/app.py/app.js/__init__/generator + 新增测试
（title_gen.py、test_batch_generate.py 的改动来自前置 plan，非本 plan）。
