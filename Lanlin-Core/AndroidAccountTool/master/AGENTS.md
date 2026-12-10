# AI 开发说明

本文件是 `AndroidAccountTool` 的代码代理上下文。执行任务前先阅读本文件；项目命令及用途见 `docs/commands.md`，地址清洗完整使用说明见 `src/address_cleaner/README.md`，目录说明见 `docs/project_structure.md`。

## 项目定位

这是一个 Python 3.9+ 项目，采用 `src/` 布局，当前包含三个相互独立但共用工具链的模块：

- `src/address_cleaner/`：调用 Google Maps Geocoding API，批量清洗 `.xlsx`、`.csv`、`.tsv` 地址。
- `src/feishu/`：飞书开放平台多维表格、电子表格和群机器人客户端。
- `src/android_account/`：获取“安卓火箭”多维表格元数据，并按 JSON 规则只读校验业务记录、生成 HTML 报告和可选的机器人摘要。

项目发行名仍是 `google-address-cleaner`，不要因为名称而删除或重命名 Android 账号、飞书模块。

## 常用命令

默认从项目根目录运行，并优先使用项目已有的 `.venv`：

```bash
source .venv/bin/activate
pip install -e '.[dev]'
pytest
```

命令入口由 `pyproject.toml` 定义：

```bash
clean-google-addresses input.xlsx output.xlsx
feishu-probe
android-account-metadata
android-account-validate --no-notify
android-account-ops tables
android-account-register-progress
android-account-check-ip-duplicates --file new_ips.csv
android-account-generate-introductions --list-only
```

`android-account-validate` 默认会先刷新飞书表结构，并根据配置发送摘要；离线使用已有快照时加 `--no-refresh-metadata`，不发送机器人时加 `--no-notify`。遇到错误时先用 `--no-notify` 验证本地逻辑。

完整用途、参数、读写行为和示例统一维护在 `docs/commands.md`。

## 命令文档同步要求

- 新增、删除或重命名 `[project.scripts]` 命令时，必须在同一次改动中更新 `docs/commands.md` 的命令总览和详细说明。
- 新增或修改子命令、参数、默认值、筛选规则、输出格式或远端读写行为时，必须同步更新 CLI `--help` 和 `docs/commands.md`。
- 命令示例只能使用占位值或虚构数据，禁止写入真实账号、邮箱、IP、密码、API key、webhook 或业务记录。
- 完成命令相关改动前，至少运行对应的 `--help` 和受影响测试，并检查文档描述与实际行为一致。

## 代码边界与行为约定

- 地址清洗的候选截断和层级标签由 `address_cleaner.address` 负责；API、限速、重试和响应解析由 `address_cleaner.google` 负责；SQLite 缓存由 `address_cleaner.cache` 负责；表格读写由 `address_cleaner.tabular` 负责。只有 `OK` 和 `ZERO_RESULTS` 会缓存，网络、配额或鉴权失败不可缓存。
- 地址清洗遇到完整地址的有效结果立即停止；`partial_match` 使用 Google 返回的标准地址和层级；只有 `ZERO_RESULTS` 才继续尝试更短候选。修改这些语义时必须更新对应测试。
- 飞书 HTTP 访问统一通过 `FeishuClient`/`FeishuBot`，不要在业务模块中重复实现鉴权、分页或 webhook 请求。测试使用 fake opener，不访问真实 Google/飞书服务。
- Android 校验规则来自 `config/android_account_validation.json`，元数据快照写入 `local_data/android_account/metadata.json`，报告写入 `local_data/android_account/validation_report.html`。校验默认只读远端记录，不应擅自新增、修改或删除飞书数据。
- 飞书字段值可能是中文选项名、选项 ID、文本、列表或字典；修改条件匹配、空值判断或规范化逻辑时，保持对这些形态的兼容，并优先补充单元测试。
- 报告可以包含主字段值用于定位问题，但机器人通知只能发送数量摘要，不能发送账号、邮箱、密码、IP、备用码等敏感明细。

## 配置与数据安全

- `.env`、`config/feishu_bots.local.json`、SQLite 缓存和 `local_data/` 都是本地或敏感数据，禁止提交、打印或复制到测试夹具。参考配置放在 `examples/config/`。
- 不要在源码、文档、测试或提交信息中写入 API key、飞书 app secret、webhook、账号密码或真实业务记录。
- 需要调用外部 API 时先确认用户意图和目标；单元测试必须使用 stub/fake。修改远端数据前必须获得明确请求。
- 生成文件放入 `local_data/` 或用户指定输出路径，不要把报告、缓存和真实表格放到仓库根目录。

## Android 校验工作流

逐表业务规则的确认进度和下一张待确认表记录在 `docs/validation_progress.md`。当前已确认 2/18 张表，下一张是 `新安卓料子池`。新增或调整规则时：

1. 先读取并理解现有 JSON 规则和元数据结构。
2. 修改 `config/android_account_validation.json`，同时更新 `docs/validation_progress.md` 中的规则和进度。
3. 为条件、空值、重复和敏感字段行为补充或修改 `tests/test_android_account_validation.py`。
4. 使用 `android-account-validate --no-notify` 生成本地报告；只有用户要求时才发送机器人摘要。

## 修改和验证原则

- 保持现有 Python 风格、类型标注和中文业务字段名；避免无关重构和大范围格式化。
- 先阅读相关模块和测试，再做最小改动。新增公共行为要同步 CLI、`docs/commands.md` 和测试。
- 完成后至少运行受影响测试；涉及多个模块或配置解析时运行完整 `pytest`。
- 检查 `git diff` 和 `git status`，保留用户已有改动，不要使用破坏性 Git 命令覆盖它们。

## 自动提交与推送

用户要求：每次改动完成并通过验证后，自动提交并推送到云端（`origin` 当前分支），无需再询问。

- 只 `git add` 本次任务改动的文件，不要用 `git add -A`/`git add .`；不提交用户其他未完成的改动。
- 提交前确认不含敏感或本地数据（`.env`、`*.local.json`、`.bitbrowser_api_key`、`local_data/`、缓存、日志、截图等）；发现可疑文件先停下告知用户。
- 提交信息沿用仓库风格（如 `feat(模块): 中文说明`），不写入账号、密码、IP 等敏感内容。
- 推送被拒时先 `git pull --rebase` 再推；有冲突或仍失败则停下告知用户。禁止 `--force`、`reset --hard` 等破坏性操作。
- 验证未通过（测试失败、脚本报错）时不推送，先告知用户。
