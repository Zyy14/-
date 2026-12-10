---
id: 145-ai-headline-frontend-toggle
title: 生成面板加 headline_mode 开关 + 风格选择，app.py 透传到 generate_single
depends_on: [143-ai-headline-orchestrator-step-c-fork]
max_retries: 3
---

## 背景 / 目标

给生成面板加 `headline_mode` 开关（pil 默认 | ai_artword）+ 艺术字风格选择，把用户选择透传到
`generate_single(headline_mode=..., title_style_id=...)`（143 已加入参）。前端照抄贴纸风格选择
（`sticker_style`）那套 UI/透传链路。

## 具体改动点

- [1] `app.py` 生成端点：解析请求里的 `headline_mode`（缺省 `"pil"`，非法值回落 pil）与
  `title_style`（缺省 None），照抄现有 `sticker_style_id` 的解析+透传写法（app.py:2367 一带），
  透传到 `generate_single(...)` / 批量调度入口。若有暴露风格列表的需要，参照贴纸风格接口返回
  `title_gen.valid_style_ids()`（可选，前端也可写死风格 id）。
- [2] `static/app.js`：生成面板加「AI 艺术字标题」开关（默认关=pil）；开启时显示风格下拉
  （选项来自后端或写死），把 `headline_mode`/`title_style` 塞进生成请求体。照抄贴纸风格
  控件的 DOM/事件/请求拼装写法。
- [3] `static/style.css`（如需要）：新控件样式对齐现有面板控件，不引入新设计语言。
- [4] 自检（纯前端 + app.py 仅透传参数）：
  - `node --check static/app.js` 通过。
  - `git diff --stat` 确认改动仅限 `app.py` / `static/app.js` /（可选）`static/style.css`。
  - 前端可观察行为：面板出现开关，默认关；开启后请求体带 `headline_mode=ai_artword` + `title_style`。
  （验收：`node --check static/app.js`）

## 验收标准
<!-- 纯前端 + app.py 仅透传参数：按 _RULES.md「纯前端/无对应单测」规则，不挂裸全量 pytest。 -->
- `node --check static/app.js` 无语法错误
- `git diff` 仅涉及 `app.py`、`static/app.js`、`static/style.css`（无其它文件误改）
- 前端行为自检：开关默认关（走 pil，行为与现状一致）；开启后生成请求体携带
  `headline_mode=ai_artword` 与所选 `title_style`
- 若 `app.py` 生成端点有对应端点测试（用 `grep -rln "def generate_single\|/api/generate\|sticker_style" tests/`
  反查命中），则一并跑该端点测试确认透传未破坏现有端点

## 执行摘要
Plan 145 完成，验收通过。

## 做了什么

给生成面板加了「AI 艺术字标题」开关 + 风格下拉，并把选择透传到 143 已就绪的 `generate_single(headline_mode=, title_style_id=)`。改动仅 3 个文件：

**`app.py`** — 照抄 `sticker_style_id` 写法解析两个字段：`headline_mode` 只认 `"ai_artword"`，缺省/空/非法一律归一 `"pil"`；`title_style` 空 → None（交 `resolve_title_style` 回落库 default）。新增 `GET /api/title_styles` 返回风格列表（首项为库 default）。

**`static/app.js`** — `loadTitleStyles()` 往高级设置面板注入复选框 + 风格下拉（插在动作按钮前，幂等，风格库为空时整块不渲染），helper `selectedHeadlineMode()` / `selectedTitleStyle()` 接进请求体。

**`static/style.css`** — 8 行，复用 `.controls label` 的现有字号与排布。

## 一处超出 plan 原文的必要补充

plan 只列了 `/api/generate`，但前端主按钮「🚀 生成商店图」实际走 **`/api/batch_generate`**。只改单图端点会让开关在主路径上静默无效，所以批量端点也做了同款归一 + 透传（参数存 job 的 `_headline_mode`/`_title_style`，缺键 → None → 归一 pil，落盘恢复的旧任务零漂移）。标题维度按 143 的约定不进逐套随机，全批统一。

## 验收结果

- `node --check static/app.js` 通过
- `git diff` 本 plan 的 hunk 仅落在这 3 个文件（`core/orchestrator.py` 等是 143/144 的既有未提交改动）
- 前端行为：用 jsdom 加载真实 `templates/index.html` 片段 + 真实 `app.js` 函数，断言注入位置、默认关、默认 `headline_mode='pil'` 且不下传风格、开启后 `'ai_artword'` + 默认选中库 default、重复调用幂等 —— 全通过
- 端到端透传：stub `generate_single` 后真打两个端点，「默认 → pil/None」「显式 → 原样带风格」「非法 → pil」全部正确
- 端点测试（grep 反查命中 6 文件全纳入）：57 passed；`test_batch_generate.py` 38 passed / 1 failed；另跑 `test_title_gen.py` + `test_recompose.py` 75 passed

唯一失败项 `test_batch_generate_pairs_extend_and_receive_across_pages` 是归档清单内的预先失败（`app.py:794` `_pick_variant_styles` 的 `list.remove`），我的 hunk 全在签名透传、`_run_job`/`_run_batch_job` 与三个端点，没有一处落在该函数附近。

jsdom 装在 `/tmp` 临时目录，验证后连同临时脚本一并删除，项目依赖未动。
