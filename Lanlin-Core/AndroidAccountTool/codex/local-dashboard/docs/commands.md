# 项目命令说明

更新时间：2026-09-16

本文档集中记录项目对外提供的命令、用途、主要参数和数据写入行为。命令入口以
`pyproject.toml` 的 `[project.scripts]` 为准，完整参数以 `<命令> --help` 为准。

## 安装与运行约定

默认从项目根目录运行，并优先使用项目已有的 `.venv`：

```bash
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

如果旧版 `pip` 不支持基于 `pyproject.toml` 的可编辑安装，先执行：

```bash
.venv/bin/python3 -m pip install --upgrade pip
.venv/bin/python3 -m pip install -e '.[dev]'
```

查看任意命令的完整参数：

```bash
<命令> --help
```

## 环境变量

本地配置写入 `.env`，参考模板为 `examples/config/.env.example`。不要把真实密钥写入
本文档、源码或测试。

| 变量 | 用途 |
| --- | --- |
| `GOOGLE_MAPS_API_KEY` | Google Maps Geocoding API 密钥 |
| `FEISHU_APP_ID` | 飞书自建应用 ID |
| `FEISHU_APP_SECRET` | 飞书自建应用密钥 |
| `FEISHU_WEBHOOK` / `FEISHU_SECRET` | 默认飞书机器人配置，可选 |
| `OPENAI_BASE_URL` | 兼容 OpenAI Responses API 的服务地址 |
| `OPENAI_API_KEY` | 开发者介绍生成所用的 API Key |
| `OPENAI_MODEL` | 生成模型，当前使用 `gpt-5.6-sol` |
| `DASHBOARD_DB` | 看板 SQLite 路径，默认 `local_data/dashboard.sqlite3` |
| `DASHBOARD_FEISHU_SOURCE` | 看板手动同步使用的飞书 Wiki 链接或 token |
| `DASHBOARD_SESSION_HOURS` | 本地登录会话时长，默认 `12` 小时 |
| `DASHBOARD_COOKIE_SECURE` | HTTPS 部署时设为 `1` |
| `DASHBOARD_HOST` / `DASHBOARD_PORT` | 一键启动脚本的监听地址和端口，默认 `0.0.0.0:8765`（允许局域网访问） |
| `DASHBOARD_OPEN_BROWSER` | 一键启动脚本是否自动打开浏览器；设为 `0` 时关闭 |
| `CODEUP_ORGANIZATION_ID` | 云效企业 ID；可由命令参数覆盖 |
| `CODEUP_USER_ID` | 默认添加的阿里云账号 ID；可由 `--user-id` 覆盖 |
| `CODEUP_ACCESS_TOKEN` | Codeup 个人访问令牌，只在实际执行时需要 |
| `CODEUP_ENDPOINT` | Codeup API 地址，可选；默认使用杭州端点 |

## 命令总览

| 命令 | 用途 | 默认写入行为 |
| --- | --- | --- |
| `clean-google-addresses` | 调用 Google Maps 批量清洗地址 | 写输出表格和本地 SQLite 缓存 |
| `feishu-probe` | 检查飞书鉴权并只读预览表格 | 不写飞书 |
| `android-account-metadata` | 刷新 Android 账号多维表格结构 | 只写本地元数据快照 |
| `android-account-validate` | 按 JSON 规则校验 Android 账号记录 | 写本地 HTML 报告；可能发送机器人摘要 |
| `android-account-ops` | 脱敏读取 Android 账号子表和记录 | 不写飞书 |
| `android-account-register-progress` | 预览或新增“注册进度”记录 | 默认预览；`--apply` 写飞书 |
| `android-account-sync-registration-status` | 根据注册进度同步仍为“待处理”的账号状态 | 默认预览；`--apply` 写飞书 |
| `android-account-sync-google-info` | 从邮箱进度表回填谷歌账号信息表和 Gmail 池子的字段 | 默认预览；`--apply` 写飞书 |
| `android-account-check-ip-duplicates` | 检查新增 IP 内部及其与已有 IP 的重复 | 不写飞书 |
| `android-account-generate-introductions` | 生成差异化开发者申请介绍 | 默认写本地缓存；`--apply` 写飞书 |
| `android-account-dashboard` | 管理本地只读 Android 账号生产看板 | 写本地 SQLite/预览文件，不写飞书 |
| `codeup-add-member` | 将一个阿里云账号批量加入多个 Codeup 代码库 | 默认预览；`--apply` 修改 Codeup 成员 |

## `codeup-add-member`

将一个阿里云账号 ID（Codeup API 中的 `aliyunPk`）添加为多个代码库的成员。代码库参数可以直接使用
云效/Codeup 浏览器地址，脚本会从地址中解析企业 ID 和数字代码库 ID；也兼容直接传数字代码库 ID。
默认权限是
开发者（`30`）。命令默认只预览；只有显式传入 `--apply` 才会逐个调用 Codeup API。某个
代码库失败时会继续处理后续代码库，最后输出成功和失败数量，并在存在失败时返回状态码
`1`。

```bash
# 预览，不需要令牌，也不访问 Codeup
codeup-add-member --user-id <aliyun_account_id> \
  'https://devops.aliyun.com/organization/<organization_id>/repository/<repository_id>'

# Codeup 短地址也可以直接使用
codeup-add-member --user-id <aliyun_account_id> \
  'https://codeup.aliyun.com/<organization_id>/<repository_path>'

# 从文件读取代码库 ID（每行一个）
codeup-add-member --user-id <aliyun_account_id> \
  --projects-file examples/data/codeup_repository_ids.example.txt

# 确认后实际添加；令牌放在本地 .env 或当前终端环境变量中
codeup-add-member --apply --user-id <aliyun_account_id> 100001 100002
```

参数：

- `REPOSITORY_URL`：一个或多个 Codeup 代码库地址；支持云效详情页地址和
  `https://codeup.aliyun.com/<organization_id>/<repository_path>` 短地址。短地址在
  `--apply` 时会先通过 Codeup 查询数字代码库 ID。也支持直接传数字 ID；也可重复使用
  `--repository-id`（别名 `--project-id`）。
- `--projects-file`：每行一个代码库地址或 ID，空行和以 `#` 开头的行会忽略；可重复指定。
- `--user-id`（别名 `--userid`）：单个阿里云账号 ID；未指定时读取 `CODEUP_USER_ID`。
- `--organization-id`：手工指定云效企业 ID；不指定时优先从代码库地址解析，再读取 `CODEUP_ORGANIZATION_ID`。
- `--access-level`：`20`=浏览者、`30`=开发者、`40`=管理员；默认 `30`。
- `--access-token-env`：令牌环境变量名；默认 `CODEUP_ACCESS_TOKEN`。令牌不支持直接作为
  命令参数传入，避免进入 shell 历史。
- `--endpoint`：API 地址；默认读取 `CODEUP_ENDPOINT`，否则使用
  `https://openapi-rdc.aliyuncs.com`。
- `--timeout`：单个请求超时秒数，默认 `30`。
- `--apply`：实际修改 Codeup；不指定时仅输出 JSON 预览。

## `android-account-dashboard`

该入口使用五个子命令。所有子命令都支持 `--db PATH`，默认数据库是
`local_data/dashboard.sqlite3`。管理员密码只能通过终端安全提示输入，不支持密码参数
或密码环境变量。

直接运行 `android-account-dashboard`（不带子命令）等价于使用默认参数启动看板：监听
`0.0.0.0:8765`，数据库为 `local_data/dashboard.sqlite3`。

macOS 本地使用时也可以在 Finder 中双击项目根目录的
`start_dashboard.command`。该脚本等价于使用默认数据库和地址执行 `serve`，服务就绪后
自动打开浏览器；它不会自动同步或修改飞书。旧原型数据库首次启动时会归档冲突的旧表并
导入最后一份旧快照，旧版密码不会迁移为新版登录凭据。

```bash
# 初始化第一个本地管理员
android-account-dashboard init-admin --username admin

# 忘记已有本地账号密码时，通过终端安全提示重设
android-account-dashboard reset-password --username admin

# 导入脱敏的本地快照
android-account-dashboard import-snapshot \
  examples/data/dashboard_snapshot.example.json

# 启动看板
android-account-dashboard serve --host 0.0.0.0 --port 8765

# 启动前导入快照
android-account-dashboard serve \
  --snapshot examples/data/dashboard_snapshot.example.json

# 根据当前成功快照生成只读迁移预览
android-account-dashboard migration-preview \
  --output-dir local_data/android_dashboard/migrations/review-001
```

子命令：

- `serve [--db PATH] [--host HOST] [--port PORT] [--snapshot PATH]`：启动 Web
  看板，默认监听 `0.0.0.0` 以允许局域网访问；仅本机访问时传
  `--host 127.0.0.1`。`--snapshot` 只导入本地 JSON，不访问飞书。
- `init-admin --username USER [--db PATH]`：提示输入并确认密码后创建管理员。
- `reset-password --username USER [--db PATH]`：提示输入并确认新密码，重置已有本地
  用户密码并使该用户所有现有登录会话失效；不显示或保存明文密码。
- `import-snapshot PATH [--db PATH]`：将脱敏 JSON 原子发布为当前本地快照。
- `migration-preview --output-dir PATH [--db PATH]`：生成
  `preview.html` 和带 BOM 的 `confirmation.csv`，并记录本地预览批次。

飞书同步只允许登录用户在页面手动触发；没有启动自动同步或 CLI 同步参数。同步只读取
字段允许列表，失败时保留上一成功快照。全部看板子命令都不会修改飞书。

### 转发检测与 LLM 配置（场景化邮件生成）

转发检测支持 LLM 驱动的场景化邮件生成。配置 `.env` 中的 LLM 变量后，发送模式选择
“自动进阶”时将使用 LLM 根据场景和阶段生成自然英语邮件。

环境变量：

- `LLM_PROVIDER` — deepseek / openai / anthropic（默认 deepseek）
- `LLM_API_KEY` — API 密钥（必须）
- `LLM_MODEL` — 模型名称（可选，各 provider 有默认值）
- `LLM_BASE_URL` — 自定义 endpoint（可选）

## `clean-google-addresses`

读取 `.xlsx`、`.csv` 或 `.tsv`，调用 Google Maps Geocoding API 清洗地址，并写入新的
表格文件。运行过程会使用本地 SQLite 缓存。

```bash
clean-google-addresses input.xlsx output.xlsx
clean-google-addresses input.csv output.csv --address-column 地址 --min-level district
```

常用参数：

- `--address-column`：地址列名，默认 `地址`。
- `--sheet-name`：Excel 工作表名。
- `--cache-file`：SQLite 缓存路径。
- `--api-key-env`：API Key 环境变量名，默认 `GOOGLE_MAPS_API_KEY`。
- `--language`、`--region`：Google 返回语言和区域偏好。
- `--qps`、`--timeout`、`--max-retries`：限速、超时和重试设置。
- `--save-every`：每处理多少行保存一次。
- `--min-level`：地址清洗允许降级到的最低层级。

## `feishu-probe`

只读检查飞书应用鉴权、多维表格或电子表格连接。

```bash
# 只检查应用鉴权
feishu-probe

# 列出多维表格中的子表
feishu-probe --bitable-app-token <app_token>

# 预览多维表格记录
feishu-probe --bitable-app-token <app_token> --table-id <table_id> --limit 5

# 读取电子表格范围
feishu-probe --spreadsheet-token <token> --range 'Sheet1!A1:Z10'
```

该命令预览记录时不会自动脱敏，不要把输出粘贴到日志、文档或测试中。

## `android-account-metadata`

从飞书 Wiki 中读取 Android 账号多维表格结构，并保存本地元数据快照。它不修改飞书。

```bash
android-account-metadata
android-account-metadata --source <wiki_link_or_token> --output local_data/android_account/metadata.json
```

默认输出：`local_data/android_account/metadata.json`。

## `android-account-validate`

根据 `config/android_account_validation.json` 校验远端记录并生成 HTML 报告。默认会刷新
元数据；规则配置了机器人渠道时，默认还会发送数量摘要。

```bash
# 推荐先不通知机器人
android-account-validate --no-notify

# 离线使用已有元数据快照
android-account-validate --no-refresh-metadata --no-notify

# error 级问题存在时返回非零状态
android-account-validate --no-notify --strict
```

常用参数：

- `--metadata`：元数据快照路径。
- `--rules`：校验规则路径。
- `--output`：HTML 报告路径。
- `--no-refresh-metadata`：不刷新飞书表结构。
- `--bot-channel`：指定本地机器人渠道。
- `--no-notify`：禁止发送机器人摘要。
- `--strict`：发现 error 级问题时返回状态码 `2`。

默认报告：`local_data/android_account/validation_report.html`。

## `android-account-ops`

读取 Android 账号多维表格。默认对密码、邮箱、IP 等敏感字段脱敏，不修改飞书。

```bash
# 列出子表
android-account-ops tables

# 读取记录
android-account-ops records --table "谷歌账号信息表" --limit 20

# 按字段值筛选
android-account-ops records --table "谷歌账号信息表" --where "账号状态=可用"

# 读取单条记录
android-account-ops record --table "谷歌账号信息表" --record-id <record_id>
```

全局参数：

- `--metadata`：元数据快照路径。
- `--refresh-metadata`：读取前刷新元数据。
- `--include-sensitive`：显示敏感字段。仅在确有需要时使用，不要保存或转发输出。

全局参数需要写在子命令前，例如：

```bash
android-account-ops --include-sensitive record --table "谷歌账号信息表" --record-id <record_id>
```

## `android-account-register-progress`

从“谷歌开发者账号池子”选择待处理账号，要求邮箱引用不为空，并且“邮箱进度表”存在
对应记录且整体进度非异常。已在“注册进度”中的账号会跳过。新增记录的“前期准备”默认
为“未准备好”。

```bash
# 只输出候选和跳过数量，不写飞书
android-account-register-progress

# 确认预览后创建远端记录
android-account-register-progress --apply
```

参数：

- `--metadata`：元数据快照路径。
- `--refresh-metadata`：执行前刷新元数据。
- `--apply`：实际新增飞书记录。没有该参数时只预览。

## `android-account-sync-registration-status`

读取“注册进度.当前进度”和关联的“谷歌开发者账号池子”记录，只处理账号状态仍为
“待处理”的账号。命令默认只输出更新计划，不修改飞书；只有指定 `--apply` 才批量更新。

状态映射如下：

| 注册进度.当前进度 | 谷歌开发者账号池子.账号状态 |
| --- | --- |
| `未开始` | 不更新 |
| `完成开发者验证`、`完成官网验证`、`完成手机号验证`、`账号验证中` | `申请开发者中` |
| `已完成` | `已注册开发者` |
| `注册失败` | `申述阶段` |

关联缺失或不唯一、同一账号存在多条注册进度、未知进度、账号池记录不存在，以及账号状态
已经不是“待处理”的记录都会跳过并计数，不会覆盖人工维护的后续生命周期状态。

```bash
# 预览候选和跳过数量，不写飞书
android-account-sync-registration-status

# 确认预览后更新账号状态
android-account-sync-registration-status --apply
```

参数：

- `--metadata`：元数据快照路径。
- `--refresh-metadata`：执行前刷新元数据。
- `--apply`：实际更新“谷歌开发者账号池子.账号状态”。没有该参数时只预览。

## `android-account-sync-google-info`

从“邮箱进度表”回填“谷歌账号信息表”的截图/2FA/备用码/辅助邮箱，以及回填“Gmail池子”的新密码。
匹配链路：邮箱进度表.映射谷歌账号 → 谷歌开发者账号池子记录 ← 谷歌账号信息表.关联账号（同一条池子记录，
反向唯一匹配）← Gmail池子.关联Google账号（同一条谷歌账号信息表记录，反向唯一匹配）。任一环节找不到
唯一对应记录都会跳过并计数，不会猜测匹配。目标字段已经有值时不覆盖，只回填当前为空的字段；密码字段
同理，Gmail池子已有密码时跳过。

字段映射（同一个来源字段可以对应多个目标字段，例如“辅助邮箱”会同时回填两列）：

| 邮箱进度表 | 谷歌账号信息表 / Gmail池子 |
| --- | --- |
| 谷歌信息截图 | 谷歌账号信息表.谷歌后台账号详情截图 |
| 2fa | 谷歌账号信息表.2fa(双重验证) |
| 备用码 | 谷歌账号信息表.谷歌备用码 |
| 辅助邮箱 | 谷歌账号信息表.辅助邮箱信息 |
| 辅助邮箱 | 谷歌账号信息表.邮箱转发 |
| 新密码 | Gmail池子.密码 |

```bash
# 只预览，敏感字段值显示为占位符，不写飞书
android-account-sync-google-info

# 预览时显示将写入的真实字段值，便于写入前核对内容
android-account-sync-google-info --include-sensitive

# 确认预览后实际写入
android-account-sync-google-info --apply
```

参数：

- `--metadata`：元数据快照路径。
- `--refresh-metadata`：执行前刷新元数据。
- `--include-sensitive`：预览中显示将写入的真实字段值；默认只显示占位符 `[将回填]`。
- `--apply`：实际写入“谷歌账号信息表”和“Gmail池子”。没有该参数时只预览。

本命令不发送机器人通知；默认预览仍会隐藏敏感字段的真实内容，避免误粘贴到日志或聊天。

## `android-account-check-ip-duplicates`

检查当前命令行或文件传入的 IP 列表自身是否重复，以及是否与“住宅IP管理池”已有记录重复。
每次运行都会从飞书实时读取“住宅IP管理池”记录，不使用本地 IP 缓存，也不会把之前运行的输入带入本次检查。
输出包含本次检查的 IP、重复 IP、未重复 IP，并对重复项标明已有记录和新增记录分别是可用、不可用还是未知状态。该命令不修改飞书。

```bash
# 直接传入多个 IP
android-account-check-ip-duplicates \
  --ip '1.2.3.4:7000:user:password' \
  --ip '5.6.7.8:7000:user:password' \
  --new-status 可用

# 从文件读取；可多次指定 --file
android-account-check-ip-duplicates --file new_ips.txt
android-account-check-ip-duplicates --file new_ips.csv
```

输入文件支持每行一个 IP；CSV/TSV 可在第二列填写该条新增 IP 的状态，第二列优先于
`--new-status`。比较时以 IP 地址为准，不以端口、用户名或密码区分。

## `android-account-generate-introductions`

为“注册进度”范围内、且“谷歌账号信息表 → 申请开发者时候的介绍”为空的账号生成介绍。
姓名从“新安卓料子池 → 人员信息”读取：中文姓名生成中文，英文姓名生成英文；姓名缺失、
多姓名或语言无法明确识别时跳过。姓名只用于判断语言，不要求出现在正文中；只有在放入句子
自然时才会使用，避免为了个性化而生硬插入或把姓名机械放在句末。开头会从问候、阅读感谢、
申请说明或直接申请目的等自然结构中选择，同一批次会避免使用过度相似的开头。中文开头会拒绝
议论文式、口号式、抽象或缺少申请语境的表达。文案还会加入简短的开发关注点、质量理念、
合规意识或维护责任，避免只罗列 Google Play 发布流程；不会把“正在学习”或“积累经验”
作为常规申请理由，没有可核实经历时也不会虚构工作经验或项目背景。

```bash
# 只查看哪些账号符合条件，不调用 AI
android-account-generate-introductions --list-only --limit 10

# 调用 AI 生成并输出预览，只写本地缓存，不写飞书
android-account-generate-introductions --limit 10

# 检查预览后，把已通过检查的内容写入飞书
android-account-generate-introductions --limit 10 --apply

# 忽略同账号的已通过缓存并重新生成
android-account-generate-introductions --limit 10 --regenerate
```

主要参数：

- `--config`：prompt、模型和多样性配置路径。
- `--cache`：本地生成缓存路径。
- `--limit`：本次最多处理数量，默认 `10`。
- `--list-only`：只列候选，不调用 AI、不写缓存、不写飞书。
- `--regenerate`：不复用该账号已有的合格缓存。
- `--apply`：将合格内容写入飞书；写入前会再次确认目标字段为空。

重复性会同时对比飞书已有介绍、本地历史缓存和当前批次，并综合检查全文措辞、短语重合、
开头、结尾、主题结构和写作风格。配置文件为
`config/android_account_introduction_generation.json`，缓存默认为
`local_data/android_account/introduction_generation_cache.json`。

## 测试命令

```bash
# 完整测试
pytest

# Android 账号相关测试
pytest tests/test_android_account_operations.py \
  tests/test_android_account_registration.py \
  tests/test_android_account_registration_status.py \
  tests/test_android_account_ip_duplicates.py \
  tests/test_android_account_introductions.py
```

单元测试使用 fake/stub，不应访问真实 Google、飞书或 AI 服务。

## 文档维护要求

新增、删除、重命名命令，或修改命令参数、默认行为、远端读写行为时，必须在同一次改动中：

1. 更新 `pyproject.toml` 中的命令入口（如果入口发生变化）。
2. 更新 CLI 的 `--help` 文案。
3. 更新本文档对应的命令总览、用途、参数和示例。
4. 更新相关测试，并确认示例不包含真实账号、密钥或业务记录。
