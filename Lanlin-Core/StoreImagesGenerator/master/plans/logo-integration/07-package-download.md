---
id: logo-07-package-download
title: 将已确认 Logo 融入上包检索与批量下载
depends_on: [logo-04-project-storage, logo-05-logo-api, logo-06-logo-tab-frontend]
max_retries: 3
---

## 背景 / 目标

提包人员继续使用现有上包页，但能识别 Logo 是否已确认并按需下载 Logo 素材包；不影响已有五图选择和下载语义。

## 具体改动点

- [1] 扩展上包列表数据与 API：每个项目返回商店图确认状态、Logo 确认状态和可下载资产类型；名称搜索保持现有行为，历史项目缺 Logo 数据时平稳回落。
- [2] 修改 `templates/index.html`、`static/app.js`、`static/style.css`：上包页增加“商店图 / Logo / 全部”筛选和 Logo 已确认徽标；批量下载操作按当前筛选生成正确的包，不把未确认/部分失败 Logo 加入。
- [3] 实现批量 Logo 下载 ZIP：每 App 一个目录，固定内容 `Logo/icon.png` 与 `Logo/splash.png`；同一批同时选择商店图和 Logo 时使用清晰的目录分组，避免现有 `en1.png` 文件名冲突。
- [4] 新增或扩展 `tests/test_uploader_api.py`、`tests/test_download_zip_variant.py` 与 `tests/test_logo_api.py`，覆盖 Logo-only、all、未确认过滤、同名项目安全命名及 ZIP 内容。（验收：`.venv/bin/python -m pytest tests/test_uploader_api.py tests/test_download_zip_variant.py tests/test_logo_api.py`。）
- [5] 更新 `README.md`：补充生产部署、Logo bridge 健康检查、常见故障（路径、权限、两个虚拟环境、模型凭证、bridge result 缺失）和提包操作说明。

## 验收标准

- `.venv/bin/python -m pytest tests/test_uploader_api.py tests/test_download_zip_variant.py tests/test_logo_api.py` 全绿。
- 上包页只为已确认且完整的 Logo 提供下载，现有商店图 ZIP 行为保持不变。
- README 包含从部署配置到 Logo 素材包下载的完整操作路径。

## 执行摘要
All steps complete and verified. Let me print the step markers and execution summary.


## 执行摘要

按 plan `logo-07-package-download` 完整实现了「将已确认 Logo 融入上包检索与批量下载」，提包人员可在现有上包页识别 Logo 确认状态并按需下载 Logo 素材包，且不改变现有五图选择与下载语义。

### 改动文件

**[1] `app.py`（上包 API 扩展 Logo 状态）**
- 新增 `_uploader_logo_variant(pid)`：返回该 App「已确认且完整」的 Logo 版本号（需已选中 + `logo.png`/`splash.png` 双素材齐全），否则 `None`。历史无 Logo、只生成未确认、部分失败缺素材均平稳回落。
- 新增 `_uploader_asset_flags(pid)`：汇总 `store_confirmed`/`logo_confirmed`/`logo_variant`/`assets`（`["store"]` 或 `["store","logo"]`）。
- `/api/uploader/list`、`/api/uploader/search` 每个 entry 合入上述字段。

**[3] `app.py`（批量下载支持资产类型）**
- `/api/uploader/download` 接收 `assets: store|logo|all`（默认 store）：store 保持历史行为（商店图铺 App 根、压 <1M）；logo 只收已确认完整 Logo，固定 `Logo/icon.png`+`Logo/splash.png`；all 时商店图进 `商店图/`、Logo 进 `Logo/` 分目录避免与 `1.jpg` 冲突。同名 App 沿用 `_2`/`_3` 序号，未确认 App 平稳跳过，全无素材 404。

**[2] 前端（纯复用后端端点）**
- `templates/index.html`：上包搜索栏加「商店图 / Logo / 全部」分段筛选按钮。
- `static/app.js`：新增 `uploaderAsset` 筛选态与 `uploaderAppsById` 映射；行内渲染 Logo 已确认徽标、logo 筛选下不可下载行禁用勾选并标灰；下载按当前筛选传 `assets` 且过滤未确认项；筛选切换重渲。
- `static/style.css`：分段按钮、`.logo-badge`、禁用行、`.uploader-na-hint` 样式。

**[4] 测试**
- `tests/test_uploader_api.py`（+11 用例，共 23）：list/search 的 Logo 标记、未选中/不完整不纳入、logo-only/all 下载结构、未确认过滤 404、默认 store 行为不变、非法 assets 400、同名安全命名。
- `tests/test_download_zip_variant.py`（+1，共 10）：`outputs/<pid>/logo/` 存在时商店图 ZIP 不混入 Logo 的回归。
- `tests/test_logo_api.py`（+6，共 43）：`_uploader_logo_variant`/`_uploader_asset_flags` 各分支。

**[5] `README.md`**：§6 补 Logo bridge 部署后健康检查（配置自检命令 + 端到端冒烟）与常见故障表（路径、超时、result 缺失、权限、部分失败）；新增 §5「上包页（提包）与素材包下载」，说明三种资产筛选、Logo 已确认徽标、同名安全命名与完整提包路径。

### 验收结果

- `.venv/bin/python -m pytest tests/test_uploader_api.py tests/test_download_zip_variant.py tests/test_logo_api.py` → **76 passed**。
- 上游回归 `tests/test_logo_store.py tests/test_selection_store.py` → **43 passed**（`select_logo_variant`/`_logo_version_dir` 相关无回归）。
- `node --check static/app.js` 通过、Jinja 模板解析通过、`git diff --check` 本次 8 文件无空白错误。
- 上包页只为已确认且完整的 Logo 提供下载；默认 store 下载行为与历史完全一致（`test_download_store_default_unchanged`、`test_download_zip_ignores_logo_dir` 验证）。
