---
id: 133-frontend-per-project-live-refresh
title: 子项状态转 done/error 即刷项目列表+画廊，不等整批结束
depends_on: [130-jobs-persist-and-recovery, 131-task-pause-cancel-delete, 132-task-resume-and-skip-item]
max_retries: 3
---

# 前端：项目级即时刷新（生成中/完成不再等整批）

## 背景 / 目标
用户反馈：批量生成时，项目列表/画廊要等**整批**跑完才刷新出「生成完成」，单个项目跑完
看不到。根因（已定位）：后端 `items[].status` 早就是项目粒度实时更新的，短板在前端
`refreshTasks`（`static/app.js:4380`）——`loadProjects()` 只在 `running` 从 >0 归 0
（整批结束）时才触发一次。目标：检测到**任一子项从非终态→done/error 时立即刷新**对应
项目视图，做到「项目级生成完成即时可见」。

**纯前端改动**（复用既有 `/api/batch_jobs` 轮询数据，不触任何 Python 模块）。

## 现状（已核实）
- `refreshTasks`（`app.js:4350`）每 2s 拉 `/api/batch_jobs`，已算 `computeBusySlots`
  并在占用集签名变化时 `loadGallery()`（4373-4378），但**项目列表 `loadProjects()`
  只在 `_tasksPrevRunning>0 && running===0` 时触发一次**（4380-4383）。
- 每个 job 的 `items[]` 有 `key=pid`、`status`（queued/running/done/error，132 后+skipped）。
- `loadProjects()`（880）刷左侧列表；`loadGallery()`（当前项目画廊）已有。

## 具体改动点
- [1] 记录上一轮各子项状态快照，检测项目级终态跃迁（app.js `refreshTasks`）：
  - 模块级 `let _prevItemStatus = {};`（键 `jobId::pid` → status）。
  - 每轮遍历 `jobs[].items[]`，构造本轮 `curItemStatus`。
  - 若存在某 `jobId::pid` 从「非终态（queued/running/undefined）」→「终态（done/error/skipped）」，
    标记 `someProjectJustFinished = true`。
  - `_prevItemStatus = curItemStatus`。
- [2] 项目级完成即刷新（app.js `refreshTasks`，替换现有仅整批触发的逻辑）：
  - `if (someProjectJustFinished) { loadProjects(); if (currentProjectId || activeProduct()) loadGallery(); }`
  - **保留**原「running 归零 → loadProjects()」作兜底（整批收尾时再刷一次，确保最终一致）。
  - 与现有「占用集签名变化 → loadGallery」协调：两者都可能触发 loadGallery，用一个
    本轮 `galleryDirty` 标记合并，避免同一轮重复拉两次画廊。
- [3] 首轮防误报：`refreshTasks` 首次执行时 `_prevItemStatus` 为空，所有 done 项目会被
  当成「刚完成」→ 触发一次刷新。可接受（页面加载/刷新后刷一次项目列表本就无害），
  但为稳妥：首轮只填充 `_prevItemStatus` 快照、不触发 someProjectJustFinished
  （用 `_itemStatusInited` 标记区分首轮）。

## 边界与不做
- 不改后端：`items[].status` 的项目级实时性后端已具备（131/132 也在维护），本 plan 只让
  前端「看见」它。
- 不改轮询频率（仍 2s）：项目级刷新靠状态跃迁检测，不需要更密轮询。
- 暂停/取消/删除/续跑/跳过的**按钮 UI** 已分别在 131/132 落地；本 plan 只管「项目完成
  即时刷新项目列表与画廊」这一条展示逻辑，不重复做按钮。
- 不动 `computeBusySlots`/在途占位逻辑（那套已工作正常）。

## 验收标准
<!-- 纯前端改动（只改 static/app.js），按 _RULES.md：不写 pytest，用可观察行为 + node 语法门槛 + git diff 限定。 -->
- `node --check static/app.js` 通过（语法门槛）。
- `git diff --stat` 确认改动**仅限 `static/app.js`**（如需微调样式可含 `static/style.css`）。
- 可观察行为（手动，或在 PR 描述中记录）：
  1. 发起一个含 ≥2 个项目的批量任务，第一个项目跑完（任务卡该项目行变 ✓）时，
     左侧项目列表对应日期组的「已完成 x/y」与该项目状态**立即**更新，无需等整批结束。
  2. 当前正查看的项目若是刚完成的那个，其画廊立即刷出新图。
  3. 整批全部完成后，项目列表再兜底刷新一次，最终状态正确（无遗漏、无重复拉取导致的闪烁）。
  4. 页面刷新/重开后首轮轮询不会因「首轮快照为空」误触发无意义的整列表刷新
     （`_itemStatusInited` 生效）。

## 执行摘要
plan 133 已完整实现并自检通过。

改动仅限 `static/app.js` 的 `refreshTasks`：新增子项状态快照与终态跃迁检测（`_prevItemStatus`/`_itemStatusInited`），任一子项从非终态转为 done/error/skipped 即立即刷项目列表与当前项目画廊；用 `galleryDirty` 标记合并占用集变化、项目级完成、整批收尾三处的画廊刷新为每轮至多一次；首轮只填充快照不误触发。保留原「running 归零 → loadProjects()」兜底。

验收：`node --check static/app.js` 通过；`git diff --stat` 确认本 plan 改动仅在 `static/app.js`。
