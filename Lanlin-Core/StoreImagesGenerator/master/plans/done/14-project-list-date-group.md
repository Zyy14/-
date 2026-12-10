---
id: 14-project-list-date-group
title: 左侧项目列表按创建日分组（本地时区、可折叠、标题带数量、普通/多选一致）
depends_on: []
max_retries: 3
---

## 背景 / 目标

左侧「项目/产品列表」（`#project-list`）当前是扁平列表，按 `created` 倒序平铺，项目变多后难以按时间定位。

目标：纯前端把列表按「日」分组——每个日期一个可折叠分组，标题显示纯绝对日期 `YYYY-MM-DD` 与当天项目数量，普通模式与多选模式渲染结构一致。零后端改动，`/api/projects` 契约不变。

设计依据见 `docs/superpowers/specs/2026-06-26-项目列表日期分组-design.md`。

## 具体改动点

- [1] `static/app.js` 新增纯函数 `groupProjectsByDay(list)`：对每项用**本地时区**把 `created`（Unix 秒，浮点）格式化为 `YYYY-MM-DD` 分组键（基于 `new Date(created*1000)` 取 `getFullYear/getMonth/getDate` 零填充，**不用 UTC**）；返回有序数组 `[{date, count, items}, ...]`，组间按日期字符串倒序、组内沿用输入原序；`created` 缺失或非有限数的项目归入 `未知日期` 组并排在最末。（验收：浏览器控制台跑步骤 5 的断言片段，全部为 `true`）

- [2] `static/app.js` 抽出 `renderProjectItem(p)`：把现有 `renderProjectList` 内「单个项目 `<li>` 构建」原样搬出为独立函数，返回构建好的 `<li>` 元素。普通模式：`.product-item`（+ active 态）、项目名 + 截图数、删除按钮（确认弹窗 + `/api/project/<id>/delete` + 重载逻辑不变）、`click` → `selectProject(p.id)`；多选模式：`.product-item.multi`（+ checked 态）、复选框 + 项目名/截图数、点整行切换勾选并 `updateBatchGenerateBtn()`。两模式判定沿用现有 `multiMode`，逻辑零行为改变。

- [3] `static/app.js` 重写 `renderProjectList(list)`：先 `lastProjects = list` 并保留现有 `batchSelected` 剪枝（按 `ids` 过滤已不存在项目）；`const groups = groupProjectsByDay(list)`；清空 `#project-list` 后逐组创建 `<li class="date-group">`，内含 `.date-group-header`（折叠箭头 + 日期文本 + `(count)` 数量）与 `<ul class="date-group-items">`；组标题绑 `click` 切换该 `.date-group` 的 `collapsed` 类；组内 `appendChild(renderProjectItem(p))`。默认全展开、不持久化折叠态（重渲染即恢复）。

- [4] `static/style.css` 新增日期组样式：`.date-group` 去除卡片样式（仅作容器）；`.date-group-header` 用 `--muted` 色小标题、字号约 12px、`cursor:pointer`、含箭头+日期+数量、留少量内边距；`.date-group-items` `list-style:none; display:flex; flex-direction:column; gap:8px`；`.date-group.collapsed .date-group-items { display:none }`，箭头随折叠态切换字符或旋转。

- [5] 浏览器手动验收（项目无 JS 测试框架，规格已定以手动为准）：
  - 控制台断言 `groupProjectsByDay`（粘贴运行，期望全部打印 `true`）：
    ```js
    (() => {
      const d = (y,m,day,h=12) => new Date(y,m-1,day,h).getTime()/1000;
      const list = [
        {id:'a', created:d(2026,6,26,10)},
        {id:'b', created:d(2026,6,26,9)},
        {id:'c', created:d(2026,6,25,23)},
        {id:'x'}, // 无 created
      ];
      const g = groupProjectsByDay(list);
      console.log('组数=3:', g.length === 3);
      console.log('首组为最新日:', g[0].date === '2026-06-26');
      console.log('首组计数=2:', g[0].count === 2 && g[0].items.length === 2);
      console.log('组内保序(a在b前):', g[0].items[0].id === 'a' && g[0].items[1].id === 'b');
      console.log('次组为25日:', g[1].date === '2026-06-25');
      console.log('未知日期组在末尾:', g[g.length-1].date === '未知日期');
    })();
    ```
  - 普通模式：左侧列表出现 `2026-06-26 (N)` 等日期标题，下挂当天项目；点标题可折叠/展开；点项目仍能打开编辑、删除按钮仍工作。
  - 多选模式（开启批量）：同样按日期分组，复选框勾选、`批量生成选中 (N)` 计数正常。
  - 缺 `created` 的项目落入「未知日期」组且在最末。

## 验收标准
- 控制台断言片段（步骤 5）全部打印 `true`。
- 普通模式：日期分组标题（`YYYY-MM-DD (N)`）正确、组间最新日在前、可折叠；点开项目编辑与删除项目功能不回归。
- 多选模式：分组结构一致，勾选与批量生成按钮计数正常。
- 缺失/非法 `created` 的项目归入「未知日期」组并排在最末。
- 纯前端改动，`/api/projects` 与其他接口不变；`.venv/bin/python -m pytest` 既有用例不受影响（无相关后端改动）。

## 执行摘要
plan 14 已完整实现并通过验收。纯前端改动 2 个文件，零后端改动。

- `static/app.js`：新增 `groupProjectsByDay`（本地时区按日分组、已知日期倒序、未知日期组排末）、抽出 `renderProjectItem`、重写 `renderProjectList` 为按日折叠分组。
- `static/style.css`：新增 `.date-group*` 系列样式。

验收：步骤 5 的 6 条控制台断言全部 `true`；`node --check` 通过；`pytest` 513 passed 无后端回归。
