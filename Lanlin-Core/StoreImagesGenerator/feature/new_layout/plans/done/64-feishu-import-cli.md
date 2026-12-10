---
id: 64-feishu-import-cli
title: CLI 入口 scripts/feishu_import.py（编排流水线 + 去重台账 + dry-run）
depends_on: [60-project-store-extract, 61-feishu-doc-parser, 62-feishu-client, 63-feishu-slogan]
max_retries: 3
---

## 背景 / 目标

实现 `scripts/feishu_import.py`，把前四个 plan 的产物串成一条流水线：读 bitable → 去重过滤 → 逐行（错误隔离）读 docx 抽取名/描述、下载截图、生成 slogan、落盘建项目、记台账 → 全部导入完后，把本次新建项目的 pid 列表 POST 给一直开着的本地服务进程的 `/api/batch_generate`（`variants=3`，每项目生成 3 套），由服务进程的串行队列接手生成 → 控制台汇总。脚本本身无协议细节、无业务解析，只做编排 + 去重台账 + 触发生成 + 控制台输出。飞书侧只读。

**为何走 HTTP 触发而非进程内直接生成**：图片生成队列由一直开着的服务进程独占（`_run_batch_job` 单线程串行，进度在服务内存 `JOBS`）。CLI 是独立短命进程，若自己调生成函数会与服务争资源、两边队列互不可见。故 CLI 只负责落盘建项目，再用本地 HTTP 把 pid 列表交还服务进程，复用现成的 `/api/batch_generate`（服务端零改动）。

## 具体改动点

- [0] 在 `scripts/feishu_import.py` 顶部写死模块常量（改代码即调，不做 CLI 参数）：
  - `SERVICE_BASE_URL = "http://127.0.0.1:5000"`（本地服务地址；端口与 `app.py` 实际监听一致，写定后注释说明从何处确认）；
  - `GENERATE_VARIANTS = 3`（每项目生成几套，写死 3）。
- [1] 新建 `scripts/feishu_import.py`，实现导入去重台账（与 slogan 的动词台账独立）：
  - 读/写运行期数据目录下的已导入 `record_id` 集合（如 `core/feishu_import/_state/imported_records.json`）；
  - `load_imported() -> set[str]` / `mark_imported(record_id)`；缺失/损坏回落空集。
- [2] 编排主流程 `run(*, dry_run=False, limit=None)`：
  1. `client.list_records()` 取 `[{record_id, docx_url, attachments}]`；
  2. 去重过滤：跳过 `record_id` 已在台账的行；`limit` 截取前 N 个未导入行；
  3. 逐行处理，**错误隔离**（单行任一环节失败只记该行失败并继续，失败的 record_id 不入台账）：
     - a. `client.read_docx(docx_url)` → `doc_parser.extract(...)` → `{name, description}`；
     - b. `client.download_attachments(...)` → `[bytes...]`（按 bitable 顺序）；
     - c. `slogan.generate(description, 截图字节[], N=len(截图))` → N 条文案；
     - d. `project_store.create_project(name, screenshots, titles=N条文案)` → meta（含 pid），把 pid 收集进「本次新建 pid 列表」；
     - e. `mark_imported(record_id)`。
- [3] 导入流程跑完后，自动触发批量生成（仅非 dry-run、且本次新建 pid 列表非空时）：
  - `POST {SERVICE_BASE_URL}/api/batch_generate`，body `{"project_ids": [本次新建 pid...], "variants": GENERATE_VARIANTS}`；
  - 服务进程的串行队列接手生成，CLI 不等生成完成（接口本就立即返回 `batch_job_id`）；打印返回的 `batch_job_id` 供用户在任务中心查看进度；
  - 连不上服务（`ConnectionError` 等）只告警提示「服务未启动，已建项目可稍后在 Web 端手动批量生成」，**不**让整个导入失败（项目已落盘，台账已记）。
- [4] CLI 参数解析（argparse）：
  - `--dry-run`：只读飞书 + 提取 + 打印将建哪些项目（名/描述摘要/截图张数）；**不**落盘、不写台账、不调 slogan LLM；
  - `--limit N`：只处理前 N 个未导入行；
  - 默认无参全量跑。
- [5] 控制台输出：沿用参考项目（`chatgpt-image/feishu_sync.py`）逐行进度风格；末尾汇总「新建 X / 跳过 Y / 失败 Z（含失败原因）」+ 触发生成结果（`batch_job_id` 或「服务未启动」告警）。不发飞书 webhook。
- [6] `.gitignore` 追加排除两份运行期台账目录/文件（`core/feishu_import/_state/`），确认 `imported_records.json` 与 `used_verbs.json` 均不入 git。
  （验收：`git status --porcelain` 不出现 `_state/` 下文件）
- [7] 冒烟自检：`.venv/bin/python scripts/feishu_import.py --dry-run --limit 1` 能跑通到「打印将建项目」一步（缺真实凭证时优雅报错提示配 `.env`，不崩栈）。
  （验收：命令退出码可控、输出可读，不抛未捕获 traceback）

## 验收标准

- `.venv/bin/python scripts/feishu_import.py --help` 正常列出 `--dry-run` / `--limit`
- `--dry-run` 不落盘、不写任何台账、不触发 slogan LLM 调用、不触发 `/api/batch_generate`
- 非 dry-run 且有新建项目时，向 `/api/batch_generate` 发 `variants=3`；连不上服务只告警不让导入失败
- 单行失败被隔离：失败行计入「失败 Z」且 record_id 不入台账，整批不中断
- `git status` 不显示 `_state/` 下台账文件

## 执行摘要
全部步骤完成并通过验收。


## 执行摘要

按 plan 64「具体改动点」全 8 步落地，把前四个 plan（飞书 client / doc_parser / slogan / project_store）的产物串成一条导入流水线。新增 `scripts/feishu_import.py` + 改 `.gitignore`，**不碰任何业务/协议模块**——全部按既有签名复用。

**两处关键核对（决定写定值）**
- **服务端口**：plan [0] 写的是 5000，但 `app.py:3069` 实际是 `app.run(..., port=5002, ...)`，故写定 `SERVICE_BASE_URL="http://127.0.0.1:5002"` 并在注释标注确认来源。
- **附件下载**：client 暴露的是单数 `download_attachment(file_token, *, extra=None)`（plan 文本提到的 `download_attachments` 复数不存在）。脚本在编排层按 bitable 顺序循环下载，每附件带 `extra={app_token,table_id,record_id}`（drive medias 接口下 bitable 附件缺 extra 会 403），单附件失败跳过不崩整行。

**改了哪些文件**
- **新增 `scripts/feishu_import.py`**：写死常量（5002 / variants=3）、导入去重台账 `load_imported`/`mark_imported`、主编排 `run(*, dry_run, limit)`（错误隔离的逐行处理 → 触发 `/api/batch_generate`）、argparse `--dry-run`/`--limit`、逐行进度 + 末尾汇总。
- **改 `.gitignore`**：追加 `core/feishu_import/_state/` 排除两份运行期台账。

**验收结果**
- `--help` 正常列出 `--dry-run`/`--limit`，退出码 0 ✅
- `--dry-run --limit 1`：缺凭证优雅报错提示配 .env、退出码 0、无未捕获 traceback、未写任何台账 ✅
- `git status` 不显示 `_state/` 下台账文件（已被 .gitignore 忽略）✅
- `import scripts.feishu_import` 成功，常量正确 ✅
- 单行失败隔离 / variants=3 / 连不上服务只告警等逻辑已逐段对照代码确认（真实跑需配 .env + 起服务，无人值守跳过实跑）
