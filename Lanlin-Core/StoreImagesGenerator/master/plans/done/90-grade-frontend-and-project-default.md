---
id: 90-grade-frontend-and-project-default
title: 前端级别下拉（批量面板）+ 项目默认级别持久化（meta.grade）
depends_on: [89-batch-pipeline-grade-integration]
max_retries: 3
---

## 背景 / 目标
把级别暴露到前端：批量面板加「级别」下拉（数据来自 `/api/grades`，与 model_spec 下拉
同款渲染），选中值并入 batch 生成 payload；项目设置处加「默认级别」字段，编辑后写入
项目 `meta["grade"]`。缺省（老项目无该字段）→ 后端 `get_grade(None)` 回落 "8"，存量
项目行为不变。

## 具体改动点
- [1] 改 `templates/index.html`：在 upload 面板下拉区（约 158-164 行「模特/模特引擎/
  边框样式」附近）新增「级别」下拉 `<select class="grade-select" data-panel="upload">
  </select>`，与其它维度同款结构。
- [2] 改 `static/app.js`：仿 `loadModelBackends`（约 269 行）新增 `loadGrades()`——
  fetch `/api/grades`，填充所有 `.grade-select`（`items = data.grades || []`；catch
  回落 `[{id:'8', label:'8级 — 每页外放（现状）'}]`；存 `window._GRADES`）。仿
  `selectedModelBackend`（约 148 行）新增 `selectedGrade()` 读 upload 面板值。在文件
  底部 `loadModelBackends();`（约 4124 行）旁调用 `loadGrades();`。
- [3] 改 `static/app.js` 批量生成 payload：找到发 `/api/batch_generate` 的请求体
  （含 `model_spec: selectedModelSpec()` 的那处，约 2632 / 3288 行），新增
  `grade: selectedGrade()`。确认最终打到 `/api/batch_generate` 的 payload 带 `grade`。
- [4] 项目默认级别持久化：改 `app.py` `/api/project/<pid>/profile` 的 POST 手动覆盖段
  （约 3321-3334 行），在处理表单字段处新增：`if "grade" in request.form:
  proj["grade"] = (request.form.get("grade") or "").strip() or None`（写入项目 meta
  顶层 `grade`，与 profile 平级；空值存 None，读时 `get_grade(None)` 回落 8）。GET
  分支无需改（meta 已含 grade 时随项目 JSON 返回）。
- [5] 前端项目设置区暴露「默认级别」：在项目画像/设置编辑处（`static/app.js` 中提交
  `/api/project/<pid>/profile` 的表单，约 507 行 `saveProfile` 附近）加一个「默认级别」
  下拉（同样用 `window._GRADES` 渲染），初值取项目当前 `meta.grade`（GET 项目时回读，
  缺省选 "8"），保存时把 `grade` 并入 profile POST 的 FormData。
  （若现有项目设置 UI 无合适挂点，则在项目卡/详情区就近加一个 `.project-grade-select`
  并复用同一提交流程；以能持久化到 `meta.grade` 为准。）
- [6] 手动验证脚本/核对（无需真生成）：
  （验收：`.venv/bin/python -c "import app; c=app.app.test_client(); r=c.get('/api/grades'); print(r.get_json())"`
  输出含 5/6/7/8；再核对 `grep -n "grade" static/app.js templates/index.html` 命中
  下拉渲染、selectedGrade、batch payload、项目设置四处）

## 验收标准
- `.venv/bin/python -c "import app; c=app.app.test_client(); print(c.get('/api/grades').get_json())"`
  返回四级
- 代码核对：`static/app.js` 存在 `loadGrades` / `selectedGrade`，batch payload 含
  `grade`；`app.py` profile POST 写入 `proj["grade"]`
- 手动跑一次批量生成请求（或 test client POST `/api/batch_generate` 带 `grade:"6"`）
  → job 内部 `_grade=="6"`（可在 JOBS 中断言或日志核对）

## 执行摘要
按 plan 90 全部落地，把人像策略级别接到前端两处并持久化项目默认级别。

改了 3 个文件：
- `templates/index.html`：批量面板加「级别」下拉、项目设置区 `#profile-panel` 头部加「默认级别」下拉。
- `static/app.js`：新增 `loadGrades()` / `selectedGrade()` / `saveProjectGrade()`；批量 payload 带 `grade`；`fillUploadForm` 回读 `proj.grade` 初始化；init 段调 `loadGrades()`。
- `app.py`：profile POST 写 `proj["grade"]`（空值存 None，回落 8）。

验收全过：`/api/grades` 返回四级；`node --check` 通过；grep 核对四处命中；test client 实跑 profile POST `grade=6` → `meta.grade=="6"`、空值→None；`pytest test_batch_generate + test_batch_grade` 24 passed（含 batch `grade:"6"` → job `_grade=="6"`），无回归。
