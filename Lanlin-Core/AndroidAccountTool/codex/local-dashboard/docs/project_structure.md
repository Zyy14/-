# 项目目录说明

更新时间：2026-09-02

## 根目录

根目录只保留项目入口和工具链文件：

- `README.md`：项目使用说明。
- `pyproject.toml`：Python 包、依赖和命令入口。
- `.env`：本地密钥配置，不提交 Git。
- `.gitignore`：本地数据和构建产物忽略规则。

## 目录职责

### `src/`

应用源代码：

- `src/address_cleaner/`：Google 地址清洗。
- `src/feishu/`：飞书开放平台和机器人客户端。
- `src/android_account/`：Android 账号生产表元数据、校验、报告和只读操作。
- `src/android_account/operations/`：Android 账号表操作模块；集中处理表定位、记录分页、筛选、脱敏输出和业务脚本。
- `src/android_dashboard/`：本地生产看板、认证、只读同步、业务投影、迁移预览和页面。
- `src/android_dashboard/migrations/`：看板 SQLite 结构迁移，随代码按顺序执行。
- `src/android_dashboard/projections/`：邮箱、IP、账号准备和卡资源的独立业务投影。
- `src/android_dashboard/routes/`：认证、手动同步、业务页面和系统页面路由。
- `src/codeup/`：阿里云云效 Codeup 代码库成员批量管理命令和客户端。

本地入口：

- `start_dashboard.command`：macOS 双击启动看板，默认使用正式本地 SQLite，不自动同步。

### `config/`

应用实际读取的配置：

- `android_account_validation.json`：Android 账号表校验规则，可提交。
- `feishu_bots.local.json`：本地机器人 Webhook，不提交。

机器人配置示例在 `examples/config/feishu_bots.example.json`。

### `docs/`

项目维护文档：

- `commands.md`：项目全部 CLI 命令的用途、参数、读写行为和示例。
- `validation_progress.md`：逐表业务规则确认进度。
- `dashboard_plan.md`：Android 账号生产看板、表结构调整、数据迁移和权限设计讨论稿。
- `dashboard.md`：本地看板初始化、权限、同步、安全、备份和迁机说明。
- `superpowers/specs/`、`superpowers/plans/`：经确认的看板规格与实施计划。
- `project_structure.md`：本目录说明。

### `examples/`

不参与自动测试的参考文件：

- `examples/config/.env.example`：环境变量示例。
- `examples/config/feishu_bots.example.json`：多机器人渠道配置示例。
- `examples/data/address_input.csv`：地址清洗输入样例。
- `examples/data/address_output.csv`：对应的输出样例。
- `examples/data/dashboard_snapshot.example.json`：完整虚构的看板关系与状态快照。

### `tests/`

自动化测试。运行：

```bash
pytest
```

### `scripts/`

一次性迁移和运维脚本，不作为核心应用入口。

### `local_data/`

本地运行数据，不提交 Git：

- `local_data/android_account/metadata.json`：飞书表结构快照。
- `local_data/android_account/validation_report.html`：校验报告。
- `local_data/cache/`：SQLite 请求缓存。
- `local_data/dashboard.sqlite3`：看板用户、会话、审计、同步和当前快照。
- `local_data/android_dashboard/migrations/`：迁移 HTML/CSV 预览产物。

## 常用命令

全部命令、参数和数据写入行为见 `docs/commands.md`。本节只保留高频示例。

刷新飞书表结构：

```bash
android-account-metadata
```

校验并通知默认机器人：

```bash
android-account-validate
```

校验但不通知机器人：

```bash
android-account-validate --no-notify

# 读取子表（默认脱敏）
android-account-ops tables
android-account-ops records --table "谷歌账号信息表" --limit 20
android-account-ops records --table "谷歌账号信息表" --where "账号状态=可用"
android-account-ops record --table "谷歌账号信息表" --record-id recxxxx

# 只有确实需要查看敏感字段时才显式开启
android-account-ops --include-sensitive record --table "谷歌账号信息表" --record-id recxxxx

# 预览并新增注册进度（要求邮箱进度存在且整体状态非异常）
# 默认只预览，不写入远端
android-account-register-progress
# 确认后实际创建记录
android-account-register-progress --apply

# 检查新增 IP 是否与已有 IP 重复（只读）
android-account-check-ip-duplicates --ip 1.2.3.4 --ip 5.6.7.8 --new-status 可用
# 文件每行一个 IP；也支持 CSV/TSV 第二列填写可用状态
android-account-check-ip-duplicates --file new_ips.csv
```

启动本地看板：

```bash
android-account-dashboard init-admin --username admin
android-account-dashboard serve
```

清洗地址：

```bash
clean-google-addresses input.xlsx output.xlsx
```

## 路径约定

- 命令默认从项目根目录运行。
- 敏感配置只放 `.env` 或 `config/*.local.json`。
- 可再生成的数据放 `local_data/`，不要放根目录。
- 示例文件放 `examples/`，业务维护文档放 `docs/`。

## 从旧目录迁移

本次整理后的主要路径变化：

| 旧路径 | 新路径 |
| --- | --- |
| `android_account_validation.json` | `config/android_account_validation.json` |
| `feishu_bots.json` | `config/feishu_bots.local.json` |
| `feishu_bots.example.json` | `examples/config/feishu_bots.example.json` |
| `.env.example` | `examples/config/.env.example` |
| `test.csv` | `examples/data/address_input.csv` |
| `test_result.csv` | `examples/data/address_output.csv` |
| `address_cache.sqlite3` | `local_data/cache/address_cache.sqlite3` |
| `single_call_cache.sqlite3` | `local_data/cache/single_call_cache.sqlite3` |
