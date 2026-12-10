---
id: logo-02-bridge-contract
title: 为 chatgpt-image 提供无飞书 Logo bridge 协议
depends_on: [logo-01-runtime-config]
max_retries: 3
---

## 背景 / 目标

现有 `chatgpt-image/logo_workflow.py` 的 CLI 绑定飞书表、独立 session 目录和标准输出。新增一个薄 bridge，复用其 Logo 与启动图核心能力，同时以 JSON 文件协议被主项目安全调用，不复制工作流代码。

## 具体改动点

- [1] 在 `/Users/hql/Personal_project/Lanlin_Project/chatgpt-image` 新增 `logo_bridge.py`：接受 `--request`、`--events`、`--result` 三个绝对路径参数；严格校验 request schema，返回非零退出码前尽量写出结构化失败 result。禁止读取或回写任一飞书表。
- [2] 在 `logo_workflow.py` 抽出无飞书、可编程调用的生成入口：输入显式的 `{project_id, variant, app_name, description, logo_requirement, theme, mode}`，复用既有提示词库、Logo 生成与 `_run_splash_generation`；保留旧 `generate` / `batch generate` CLI 行为不变。外部调用不得依赖全局 `_feishu`，也不得调用飞书同步函数。
- [3] 定义并实现 JSONL 事件协议：`job_started`、`item_started`、`stage`、`item_completed`、`job_completed`、`job_cancelled`；每条带 schema version、时间和 job_id，失败带 `{code,message,retryable}`。定义最终 manifest，逐项回传 project_id、variant、阶段状态、真实文件路径、主题、实际 prompt 与可安全持久化的生成元数据。
- [4] 让 bridge 的输出 session 位于请求文件同级的受控 job 目录或由 request 显式指定的受控 work_dir；不得写进当前工作目录，也不得覆盖已有 job。为每个 `project_id + variant` 保留稳定映射，避免同名 App 的产物错配。
- [5] 在 `chatgpt-image` 新增 bridge 单元测试（使用 mock 图片生成器，不调用模型或飞书），覆盖成功、Logo 阶段失败、启动图阶段失败、非法 schema、重复 App 名和 manifest/事件格式；在其 README 或 workflow guide 补充 bridge 使用示例。（验收：在 chatgpt-image 虚拟环境执行新增的指定测试文件。）

## 验收标准

- 在 chatgpt-image 仓库使用 mock 运行 bridge：成功时退出码 0，`events.jsonl` 含开始、阶段、完成事件，`result.json` 可解析且每项映射正确。
- mock Logo 失败与 mock 启动图失败均不阻塞其他 item，失败项含明确且可重试性正确的 error。
- 原有 `python logo_workflow.py --help` 与 `python logo_workflow.py batch --help` 可运行，证明旧 CLI 入口未被移除。

## 执行摘要
All plan steps are complete and verified. This was a resumed run — the implementation was already in place from a prior session. I confirmed every acceptance criterion holds.

## 执行摘要

在相邻的 `chatgpt-image` 仓库完整实现了无飞书、JSON 文件协议的 Logo bridge，复用既有 Logo/启动图核心能力，不复制工作流代码、不读写任何飞书表。

改动文件（chatgpt-image 仓库，均为未提交状态）：

- **`logo_bridge.py`**（新增）：`--request/--events/--result` 三绝对路径参数；严格 `validate_request` schema 校验（schema_version、job_id、items 必填字段、variant 正整数、theme/mode 白名单、(project_id,variant) 去重）；失败前尽量写出结构化 result；退出码 0/2/3。`resolve_work_dir` 用 request.work_dir 或 request 文件同级目录，`_item_slug` 按 `project_id__vN` 稳定映射避免同名 App 错配，`_ensure_within` 防目录穿越，已存在且非空的 item 目录标记 `work_dir_conflict` 拒绝覆盖。JSONL 事件（job_started/item_started/stage/item_completed/job_completed/job_cancelled）每条带 schema_version+ts+job_id，失败带 `{code,message,retryable}`。
- **`logo_workflow.py`**（改动）：抽出 `generate_logo_programmatic` / `generate_splash_programmatic` / `_build_programmatic_logo_prompt` 三个无飞书可编程入口，复用既有词库/风格库与 `_run_splash_generation`（`sync_feishu=False`），不依赖全局 `_feishu`。旧 `generate`/`batch` CLI 未动。
- **`tests/test_logo_bridge.py`**（新增）：mock 图片生成器，覆盖成功、Logo 失败、启动图失败、非法 schema、重复 App 名、重复 (project_id,variant)、manifest/事件格式、无飞书导入（AST 检查）。
- **`docs/logo-workflow-guide.md`** / **`docs/code-map.md`**（改动）：新增 bridge 使用示例与协议说明。

验收结果：

- `.venv/bin/python -m unittest tests.test_logo_bridge` → **Ran 13 tests, OK**。成功用例退出码 0、events.jsonl 含开始/阶段/完成事件、result.json 可解析且每项映射正确；mock Logo 失败与启动图失败均只标记本 item、不阻塞其它 item、error 与 retryable 正确。
- `python logo_workflow.py --help` 与 `python logo_workflow.py batch --help` 均正常运行，旧 CLI 入口未被移除。
- `git diff --check` 无空白错误。
