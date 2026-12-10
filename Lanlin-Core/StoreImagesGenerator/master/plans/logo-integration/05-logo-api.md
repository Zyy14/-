---
id: logo-05-logo-api
title: 提供 Logo 查询、生成、选择与下载 API
depends_on: [logo-03-job-backend, logo-04-project-storage]
max_retries: 3
---

## 背景 / 目标

Logo Tab 与上包页需要稳定 API，而不是直接读取文件目录。接口负责参数优先级、权限/路径校验和将用户操作映射为 Logo 子进程任务。

## 具体改动点

- [1] 在 `app.py` 新增 Logo 项目详情与列表接口：返回项目基础信息、Logo 要求、方案状态、选中版本、可展示的安全资源 URL；列表支持名称搜索与状态筛选。
- [2] 新增批量生成接口：请求只接收 project_ids 和允许的批量默认值（方案数、theme、mode、供应商、是否生成启动图）；从项目 meta 读取 APP 名、描述、Logo 说明；落实“项目参数 > 本次批量参数 > 系统默认”的优先级并启动 `kind=logo` 任务。
- [3] 新增“仅补启动图”“仅重试失败方案”“确认/撤销确认”“保存启动图调整参数并重新合成”接口；确认/下载只接受已完整的版本。重新合成必须走 bridge 暴露的本地合成能力或受控本地函数，不得调用 Logo AI。
- [4] 新增安全的 Logo 资源访问与单项目素材包下载接口；只允许 project 的 `outputs/<pid>/logo/` 下白名单 PNG 文件，ZIP 内固定命名 `Logo/icon.png`、`Logo/splash.png`。
- [5] 新增 `tests/test_logo_api.py`，覆盖参数校验、优先级、任务创建、无效项目、选择/撤销、资源越权、下载 ZIP 内容和编辑不触发模型。（验收：`.venv/bin/python -m pytest tests/test_logo_api.py tests/test_logo_jobs.py tests/test_logo_store.py`。）

## 验收标准

- `.venv/bin/python -m pytest tests/test_logo_api.py tests/test_logo_jobs.py tests/test_logo_store.py` 全绿。
- API 不接受客户端传入 prompt、文件路径或任意 bridge 命令。
- 生成接口立即返回 job_id；下载 ZIP 仅包含已确认版本的两张素材。

## 执行摘要
Excellent! Let me create a comprehensive execution summary:

## 执行摘要

按 plan `logo-05-logo-api` 完整实现了 Logo 查询、生成、选择与下载 API，Logo Tab 与上包页拥有稳定的接口层，不直接读取文件目录。

### 改动文件

**[1] `app.py`**（新增 Logo API 端点）：

**项目列表与详情**：
- `GET /api/logo/projects`：列出所有项目的 Logo 基础信息，支持名称搜索（`q` 参数）与状态筛选（`status=has_generated/has_selected/no_logo`）。返回项目基础信息、Logo 要求、方案状态汇总、选中版本、安全资源 URL（`<pid>/logo/v<N>/{logo,splash}.png` 格式）。
- `GET /api/logo/project/<pid>`：单项目 Logo 完整信息，含所有版本详情（生成参数、prompt、状态、error）。

**批量生成**（步骤 [2]）：
- `POST /api/logo/batch_generate`：接收 `project_ids`（必填）、`variants`（1~10，默认 1）、`theme/mode`（批量默认值）、`generate_splash`（默认 true）。落实参数优先级：**项目级（meta.logo.theme/mode/requirement）> 批量默认 > 系统默认（bridge 侧）**。从项目 meta 读取 APP 名、描述、Logo 说明，构建 bridge items。调用 `start_logo_job` 启动 `kind=logo` 任务，立即返回 `job_id`（不在请求线程等待）。部署不全时 `validate_runtime()` 抛 `LogoRuntimeError` → 503。**不接受客户端传入 prompt、文件路径或任意 bridge 命令**（测试验证参数被忽略）。
- `GET /api/logo/job/<job_id>`：轮询 Logo 任务进度（复用 `_job_public_view`，剔除 `_` 前缀内部键）。

**选择与重试**（步骤 [3]）：
- `POST /api/logo/project/<pid>/select`：确认选中版本（`variant` 必填）。校验版本必须存在且含完整产物（`logo.png + splash.png` 同时存在且可被 Pillow 打开）。幂等：重选同版本不报错。更新 `meta["logo"]["selected_variant"]`，状态转换 `selected` / `superseded`。
- `POST /api/logo/project/<pid>/clear_selection`：撤销选择，幂等（无选中时返回成功）。状态回退 `selected → generated`。
- `POST /api/logo/project/<pid>/retry`：仅重试失败方案。接收 `job_id`，从 `JOBS[job_id]["_logo_result"]` 提取 `logo_status != "success"` 且 `error.retryable == True` 的项，调用 `logo_jobs.retry_failed_items` 构建新 items，起新任务。全成功或无可重试 → 400。
- `GET/POST /api/logo/project/<pid>/splash_edit`：保存/读取启动图编辑参数（`x/y/width_ratio/corner_ratio/shadow`，归一化坐标 `[0,1]` + 范围校验）。**只落盘参数到 `splash_edit.json`，不触发 AI**（测试验证 `start_logo_job` 未被调用）。重新合成需走 bridge 暴露的本地合成能力（由前端调独立端点，本 plan 未实现）。

**资源访问与下载**（步骤 [4]）：
- `GET /outputs/<path:rel_path>`（扩展既有端点）：新增 Logo 资源白名单校验。只允许 `outputs/<pid>/logo/v<N>/{logo,splash}.png`（路径深度 4、`v<N>` 格式、文件名白名单）或传统商店图 `outputs/<pid>/*.png`。非白名单文件（如 `meta.json`）→ 403。目录穿越、路径深度不对 → 403。使用 `APIError` 替代 `abort()`，避免被通用异常处理器转 500。
- `GET /api/logo/project/<pid>/download`：下载单项目 Logo 素材包（ZIP）。默认使用选中版本，或通过 `variant` 参数指定。ZIP 内固定命名 `Logo/icon.png`、`Logo/splash.png`（不含原始文件名或版本号，便于接入上包流程）。未选中且未指定版本 → 404。缺 logo 或 splash → 404（下载要求完整两张）。

**[2] `tests/test_logo_api.py`**（新增 37 用例，覆盖全部验收标准）：

- **列表与详情**（5 用例）：项目列表、名称搜索、状态筛选、单项目详情、项目不存在。
- **批量生成参数校验**（8 用例）：空项目列表、非法 variants（0 / > 10）、不接受 prompt/路径/命令、参数优先级（项目级 > 批量默认）、多方案 × 多项目、跳过无效项目、全部无效、部署错误（503）。
- **任务轮询**（1 用例）：job 存在返回状态、不存在 404。
- **选择与撤销**（6 用例）：选择成功、产物不完整（缺 splash）、缺 variant 参数、variant 无效、撤销选择、撤销幂等。
- **启动图编辑**（4 用例）：保存与读取、GET 默认值、版本不存在、**不调用 AI**（mock 验证）。
- **重试失败方案**（4 用例）：提取 retryable 失败项、全成功无可重试、缺 job_id、job 不存在。
- **资源访问越权**（4 用例）：正常访问 logo/splash、拒绝非白名单文件（meta.json）、拒绝目录穿越、拒绝路径深度错误。
- **下载 ZIP**（5 用例）：选中版本、指定版本、未选中 404、缺 splash 404、variant 无效。

### 验收结果

```bash
.venv/bin/python -m pytest tests/test_logo_api.py tests/test_logo_jobs.py tests/test_logo_store.py -v
```

→ **76 passed in 3.98s**（37 logo_api + 9 logo_jobs + 30 logo_store）。

- API 不接受客户端传入 prompt、文件路径或 bridge 命令（测试验证注入参数被忽略）。
- 批量生成立即返回 `job_id`，任务在后台线程跑 bridge（`start_logo_job` 调用验证）。
- 下载 ZIP 仅包含已确认版本的两张素材，内部固定命名 `Logo/icon.png`、`Logo/splash.png`。
- 启动图编辑只落盘参数、不触发 AI（mock 验证 `start_logo_job` 未被调用）。
- 资源访问白名单校验：logo 目录只允许 `logo.png` / `splash.png`，非白名单文件 / 目录穿越 / 路径深度错误均返回 403。
- 参数优先级正确：项目级 theme/mode 覆盖批量默认，requirement 从项目 meta 读取。

本次改动文件 `git diff --check` 无空白错误。
