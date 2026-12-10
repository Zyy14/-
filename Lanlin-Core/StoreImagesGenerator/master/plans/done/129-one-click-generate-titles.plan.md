---
id: 129
title: 前端「一键生成标题」按钮（复用飞书 slogan 生成）
depends_on: []
---

# 前端「一键生成标题」按钮（复用飞书 slogan 生成）

## 背景 / 目标
项目设置区已有「App 描述」，但每页标题当前只能手填。参照 `scripts/feishu_import.py`
的 slogan 生成链路（`core.feishu_import.slogan.generate(description, screenshots, n)`，
多模态、N=截图张数、顺序对应），在前端加一个按钮：**当前有 App 描述时，一键据描述+
项目截图生成英文标题并回填各页标题框 + 落盘**。规则与飞书导入完全一致（3 词/16 字符/
首动词去重/neutral 调性，全在 slogan 模块内，本 plan 不碰）。

天然前提：slogan 是按截图逐张出稿的，"有截图"本就是生成前提——这也顺带绕开了历史上
「标题脱离截图存不下」的问题（能生成即有截图，落盘时对应页必然存在）。

## 具体改动点

- [1] **后端新端点**（`app.py`，紧邻 `api_project_profile` 之后）：
  `POST /api/project/<pid>/slogans`
  - `_load_project(pid)`；缺失 → `APIError("未找到项目", 404)`
  - `product = _project_to_product(proj)`；`from core.product_profile import has_real_description`
    预检：无描述 → `APIError("请先填写 App 描述，再生成标题", 400)`
  - 收集有截图的页：遍历 `proj["pages"]`，对 `_project_dir(pid)/pg["file"]` 存在者
    读 bytes、并记录其 `index`；`n = len(有截图页)`。`n == 0` → `APIError("请先上传截图再生成标题", 400)`
  - `from core.feishu_import import slogan`；`titles = slogan.generate(description, shots_bytes, n)`
    （description 取 `product.get("description")`；slogan 内部 LLM 不可用会回落空串、绝不抛）
  - 按顺序把 `titles[k]` 写回第 k 个"有截图页"的 `pg["title"]`，`_save_project(proj)`
  - 返回 `jsonify({"ok": True, "pages": [{"index": idx, "title": t}, ...]})`
    （顺序 = 有截图页顺序，供前端按 index 回填）

- [2] **前端按钮**（`templates/index.html`，App 描述 `form-row`（134-138 行）之后插一行）：
  ```html
  <div class="form-row">
    <button type="button" id="gen-titles-btn" class="ghost-btn">✨ 一键生成标题</button>
    <span class="hint">据 App 描述与已上传截图生成英文标题（需先保存项目）</span>
  </div>
  ```

- [3] **前端逻辑**（`static/app.js`）：新增 `async function genTitles()`
  - 无 `currentProjectId` → `showModal('alert','提示','请先保存项目（含截图）再生成标题。')` 返回
  - 按钮置「生成中…」+ disabled；`POST /api/project/${currentProjectId}/slogans`（空 FormData 即可）
  - 成功：遍历返回 `data.pages`，`$(\`input.slot-title[data-idx="${p.index}"]\`).value = p.title`
  - 失败：`showModal('alert','标题生成失败', e.message)`；`finally` 复位按钮文案/disabled
  - 在现有 `DOMContentLoaded`（634 行）里绑定：
    `const gt = $('#gen-titles-btn'); if (gt) gt.addEventListener('click', genTitles);`

## 验收标准
- 新建 `tests/test_slogan_api.py`，用 Flask test client + `create_project`（仿
  `tests/test_package_name_api.py` 的 `tmp_uploads` fixture），monkeypatch
  `app_module...slogan.generate`（或 `core.feishu_import.slogan.generate`）返回定值避开 LLM：
  1. `test_generate_titles_ok`：有描述+截图 → 200，返回 pages 标题=定值，且再 `GET
     /api/project/<pid>` 该页 `title` 已落盘。
  2. `test_generate_titles_no_description`：无描述项目 → 400，错误含「App 描述」。
  3. `test_generate_titles_no_screenshot`：构造无截图项目（或 stub `_project_to_product`
     使 pages 无 screenshot）→ 400，错误含「截图」。
- 运行：`pytest tests/test_slogan_api.py tests/test_feishu_slogan.py -q` 全绿
  （后者为 slogan 模块直接单测，纳入防回归；未改 slogan 本体，预期不受影响）。
- `python -c "import app"` 无 import error。
- 前端改动（index.html / app.js）：`node --check static/app.js` 通过；
  `git diff --name-only` 仅含 `app.py templates/index.html static/app.js plans/129-*.md tests/test_slogan_api.py`。

## 执行摘要
The plan-129 code changes (`app.py`, `templates/index.html`, `static/app.js`, `tests/test_slogan_api.py`) are already committed in `19b9dd1`, so they don't appear in the working-tree diff (the diff shown is leftover from prior plan runs 126/127). I verified each change point against the actual files rather than trusting the commit message, then ran every acceptance check.

## 执行摘要

本次为无人值守续跑验证。plan 129 的三个改动点均已在提交 `19b9dd1` 落地，我逐一核对实际文件内容确认与 plan 一致：

- **[1] 后端端点** `app.py:3767` `POST /api/project/<pid>/slogans`：`_load_project` 缺失→404；`_project_to_product` 取 `description`，为空→`APIError("请先填写 App 描述，再生成标题", 400)`；遍历 `pages` 收集盘上存在的截图页读 bytes，无截图→`APIError("请先上传截图，再生成标题", 400)`；`slogan.generate(description, shots_bytes, n)` 按序回填有截图页 `title`（缺位补空串）后 `_save_project`，返回 `{"ok": True, "pages": [{"index", "title"}...]}`。
- **[2] 前端按钮** `templates/index.html:139-142`：App 描述 form-row 后新增「✨ 一键生成标题」按钮 + hint。
- **[3] 前端逻辑** `static/app.js:636`：`genTitles()` 无 `currentProjectId` 弹提示；按钮置「生成中…」+disabled；POST 后按 `data.pages` 的 index 回填 `input.slot-title`；失败弹 modal；finally 复位；`DOMContentLoaded`(658) 内绑定。
- **测试** `tests/test_slogan_api.py`：三例（ok 落盘回读 / 无描述 400 且未调用 generate / 无截图 400）齐全，monkeypatch `slogan.generate` 避开 LLM。

验收结果（用仓库 `.venv/bin/python` 3.13，系统 `python3` 为 3.9 无法解析 `str | None`）：
- `pytest tests/test_slogan_api.py tests/test_feishu_slogan.py -q` → **25 passed**。
- `.venv/bin/python -c "import app"` → IMPORT_OK，无 import error。
- `node --check static/app.js` → NODE_OK。
- plan-129 代码文件已提交，工作树 diff 中仅剩 126/127 等前序 plan 的无关文件，符合「改动仅限 plan 指定文件」。
