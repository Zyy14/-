---
id: logo-01-runtime-config
title: 配置 Logo 子进程运行时与部署前置条件
depends_on: []
max_retries: 3
---

## 背景 / 目标

Logo 生成能力留在相邻的 `chatgpt-image` 仓库运行，主项目只负责调度和归档。先建立可校验的部署配置与运行期目录，避免硬编码本机路径或在 Web 请求中发现配置错误。

## 具体改动点

- [1] 修改 `config.py`：新增 `LOGO_WORKFLOW_ROOT`、`LOGO_WORKFLOW_PYTHON`、`LOGO_JOB_DIR` 和 `LOGO_BRIDGE_TIMEOUT_SECONDS` 配置；仅在 Logo 功能实际调用时校验根目录、bridge 脚本和 Python 可执行文件，错误信息须给出部署修复方法。（验收：新增 `tests/test_logo_runtime.py`，覆盖默认目录、环境变量覆盖、缺失目录和不可执行 Python。）
- [2] 修改 `.env.example` 与 `README.md`：增加部署说明——同机 checkout `StoreImagesGenerator` 与 `chatgpt-image`、两个独立虚拟环境、各自模型凭证、绝对路径配置、服务账号对两个目录的读写权限；明确 `chatgpt-image` 不启动 Web 服务、不暴露端口。（验收：配置变量名、默认值和 `config.py` 一致。）
- [3] 新增 `core/logo_runtime.py`：提供无 Flask 依赖的 `validate_runtime()`、`job_dir(job_id)`、`build_bridge_command(...)`；命令必须是参数列表、禁止 `shell=True`，且 job_id 只能映射到受控的 `LOGO_JOB_DIR` 子目录。（验收：`.venv/bin/python -m pytest tests/test_logo_runtime.py`。）

## 验收标准

- `.venv/bin/python -m pytest tests/test_logo_runtime.py` 全绿。
- `LOGO_WORKFLOW_ROOT` 未配置或指向错误目录时，调用 `validate_runtime()` 返回可读的部署错误，不创建任务、不启动子进程。
- `git diff --check` 无空白错误。

## 执行摘要
All acceptance criteria pass.


## 执行摘要

按 plan `logo-01-runtime-config` 完整实现了 Logo 子进程运行时的部署配置与运行期工具，Logo 生成本身仍留在相邻 `chatgpt-image` 仓库，本项目只负责调度与归档。

改动文件：

- **`config.py`**：新增 `LOGO_WORKFLOW_ROOT`（默认同级 `../chatgpt-image`）、`LOGO_WORKFLOW_PYTHON`（默认 `<root>/.venv/bin/python`）、`LOGO_JOB_DIR`（默认 `<本仓库>/logo_jobs`）、`LOGO_BRIDGE_TIMEOUT_SECONDS`（默认 1800，非法值回退）。均为惰性配置，导入期不建目录、不校验。
- **`core/logo_runtime.py`**（新增，无 Flask 依赖）：
  - `validate_runtime()` — 仅在 Logo 被实际调用时按「根目录→bridge 脚本→python 存在→python 可执行」顺序校验，任一缺失抛 `LogoRuntimeError`，错误信息直接给出部署修复方法，不建任务/不起子进程。
  - `job_dir(job_id)` — job_id 白名单校验（字母/数字/下划线/连字符，禁 `..`、分隔符、绝对路径）+ resolve 后二次纵深防御，映射到 `LOGO_JOB_DIR` 受控子目录。
  - `build_bridge_command(...)` — 返回 `list[str]` 参数列表（禁 `shell=True`），三个 IO 路径转绝对路径。
- **`.env.example`**：新增 Logo 部署段，变量名/默认值与 `config.py` 一致。
- **`README.md`**：新增 § 一.6 部署说明（两仓库同机 checkout、两个独立虚拟环境、各自凭证、绝对路径、服务账号双目录读写权限、chatgpt-image 不起服务不暴露端口）。

验收结果：

- `.venv/bin/python -m pytest tests/test_logo_runtime.py` → **20 passed**（覆盖默认目录、环境变量覆盖、非法超时回退、缺失根目录/脚本/python、不可执行 python、job_dir 越权防护、bridge 命令参数列表）。
- 四个变量名在 `config.py` / `.env.example` / `README.md` 三处完全一致，默认值对齐。
- `git diff --check` 无空白错误。
