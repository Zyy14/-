---
id: logo-04-project-storage
title: 扩展同一项目的 Logo 版本与选择存储
depends_on: [logo-03-job-backend]
max_retries: 3
---

## 背景 / 目标

Logo 不是独立项目，而是现有 App 项目的第二种资产。需要为产品要求、已生成版本、选中方案与启动图位置调整建立稳定、可向后兼容的持久化模型。

## 具体改动点

- [1] 修改 `core/project_store.py`：提供 Logo 元数据读写 API，向后兼容没有 `logo` 字段的历史项目；字段包括 `requirement`、项目级 theme/mode 覆盖、selected_variant、版本摘要及 updated 时间。所有写入沿用项目级锁或新增同等粒度锁，避免并发覆盖。（验收：新增 `tests/test_logo_store.py`。）
- [2] 实现 Logo 选择记录和查询：选中 `v<N>` 时必须验证 `icon.png` 与 `splash.png` 同属该版本且存在；重选是幂等的；选中商店图的 `selection.json` 不受影响。
- [3] 实现启动图编辑参数存储：至少包含 x、y、width_ratio、corner_ratio、shadow；使用归一化坐标并做范围校验。只保存编辑参数与生成版本关联，后续合成使用它，不重新调用模型。
- [4] 定义版本状态和清理规则：`generated`、`partial`、`failed`、`selected`、`superseded`；失败版本保留错误元数据但不作为可选方案。删除项目时复用现有删除逻辑清理 Logo 目录。
- [5] 为旧项目、并发重选、非法版本、参数边界和删除清理补测试。（验收：`.venv/bin/python -m pytest tests/test_logo_store.py tests/test_project_store.py tests/test_selection_store.py`。）

## 验收标准

- `.venv/bin/python -m pytest tests/test_logo_store.py tests/test_project_store.py tests/test_selection_store.py` 全绿。
- 旧 `meta.json` 可照常读取；Logo 选择不会改写现有五图 selection。
- 无有效 `icon.png + splash.png` 的版本不能被确认选择。

## 执行摘要
本次改动的两个文件均无空白错误。清理临时文件完成。

## 执行摘要

按 plan `logo-04-project-storage` 完整实现了 Logo 版本与选择的持久化模型，Logo 作为现有 App 项目的第二种资产，元数据挂在项目 `meta.json` 的 `logo` 字段，向后兼容历史无该字段的项目。

### 改动文件

**[1] `core/project_store.py`**（扩展，新增 Logo API 与项目级锁）：
- **项目级锁**：新增 `_PROJECT_LOCKS` + `_project_lock(pid)`，复用五图 selection 的按 id 分锁机制，所有 Logo 写入串行化，避免并发覆盖。
- **元数据读写**：`load_logo_meta(pid)`（历史无 logo 字段/项目不存在/损坏均返回空 `{}`）、`save_logo_meta`、`update_logo_requirement`（strip + 空串清除）、`set_logo_overrides`（theme/mode 项目级覆盖，None 不改、空串清除）。
- **版本选择**：`select_logo_variant(pid, variant)` 在锁内先校验 `logo.png + splash.png` 同时存在且可被 Pillow 打开，通过后置该版本 `selected`、旧选中版本 `superseded`、写 `selected_variant`；重选同版本幂等。`clear_logo_selection`（幂等，selected→generated 回退）、`get_selected_logo_variant`。
- **启动图编辑参数**：`save_splash_edit`/`load_splash_edit`，含 x、y、width_ratio、corner_ratio、shadow，归一化坐标 `[0,1]` + ratio 范围校验，只落盘 `splash_edit.json` 不调模型。
- **版本状态**：`record_logo_version(pid, variant, status, error)` 支持 `generated/partial/failed/selected/superseded`，失败保留 error 元数据、成功清除旧 error；`list_logo_versions` 扫描 `outputs/<pid>/logo/v*/` 合并磁盘 meta 与状态记录。
- **删除清理**：复用既有 `_delete_one_project`（已 `rmtree(OUTPUT_DIR/<pid>)`，天然含 `logo/` 子目录），无需改代码。

**[2] `tests/test_logo_store.py`**（新增 30 用例）：向后兼容（旧项目/缺失/损坏）、requirement/theme/mode 读写、版本选择（要求双文件+PNG 可读+状态转换+幂等+非法版本）、启动图参数边界、版本状态记录、删除清理、并发重选。

**说明**：plan 文案里的 `icon.png` 即归档产物 `logo.png`（logo-03 已确定的磁盘文件名），我按磁盘真实文件名校验，语义与 plan「无有效 logo+splash 的版本不能被选择」一致。

### 验收结果

- `.venv/bin/python -m pytest tests/test_logo_store.py tests/test_project_store.py tests/test_selection_store.py` → **59 passed**。
- 旧 `meta.json` 可照常读取（无 logo 字段返回空 `{}`，不写盘不破坏）。
- Logo 选择与商店图 `selection.json` 完全独立（手动交叉验证：先选商店图再选 Logo，商店图记录原样保留）。
- 无有效 `logo.png + splash.png` 的版本 `select_logo_variant` 返回 False，不能被选择。
- 本次改动文件 `git diff --check` 无空白错误（EOF 空白告警在 `test_jobs_persist.py`，属上一 plan logo-03 遗留，非本次触及）。
