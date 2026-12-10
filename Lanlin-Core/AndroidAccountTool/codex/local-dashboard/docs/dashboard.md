# Android 账号生产看板

本地看板是 Android 账号生产数据的只读管理后台。飞书仍是业务主数据；SQLite 保存本地
用户、会话、审计、同步历史、当前成功快照和迁移预览。当前版本不修改飞书记录。

## 初始化与启动

安装完成后，直接运行 `android-account-dashboard` 即可使用默认参数启动看板（数据库为
`local_data/dashboard.sqlite3`，监听 `0.0.0.0:8765`）。

从项目根目录安装开发环境：

```bash
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

首次创建管理员。密码只在终端安全提示中输入两次，不进入参数、环境变量或日志：

```bash
android-account-dashboard init-admin \
  --username admin \
  --db local_data/dashboard.sqlite3
```

已有用户忘记密码时，不能读取旧密码；可通过终端提示重设。重设后该用户的已有登录会话会
立即失效：

```bash
android-account-dashboard reset-password \
  --username admin \
  --db local_data/dashboard.sqlite3
```

初始化完成后，macOS 可以直接在 Finder 中双击项目根目录的
`start_dashboard.command`。脚本会使用项目 `.venv` 和
`local_data/dashboard.sqlite3` 启动服务，等待服务就绪后自动打开
<http://127.0.0.1:8765>。默认监听所有网卡，因此同一局域网的其他设备可通过
`http://本机局域网IP:8765` 访问。终端窗口需要保持打开，按 `Ctrl+C` 停止服务；如果服务已经
运行，再次双击只会打开现有页面。

脚本不会创建管理员、导入测试数据、自动同步或修改飞书。需要临时切换数据库或端口时，
可以从终端运行：

```bash
DASHBOARD_DB=local_data/dashboard_final_qa.sqlite3 ./start_dashboard.command
DASHBOARD_PORT=8877 ./start_dashboard.command
```

设置 `DASHBOARD_OPEN_BROWSER=0` 可以只启动服务而不自动打开浏览器。

如果默认数据库来自旧看板原型，首次启动会自动归档旧的用户和同步任务表，并将最后一份
旧快照导入新版当前快照。旧快照不会删除。旧版 SHA-256 密码不会迁入新版登录系统，首次
升级后需要执行一次 `init-admin` 创建新版管理员。

可先导入仓库中的完整虚构快照，再启动看板：

```bash
android-account-dashboard import-snapshot \
  examples/data/dashboard_snapshot.example.json \
  --db local_data/dashboard.sqlite3

android-account-dashboard serve \
  --db local_data/dashboard.sqlite3 \
  --host 0.0.0.0 \
  --port 8765
```

本机浏览器访问 <http://127.0.0.1:8765>；局域网设备访问
`http://本机局域网IP:8765`。也可以在启动时用 `serve --snapshot PATH` 导入一份脱敏
快照。重复使用该参数会新增一个本地快照版本。

## 页面与口径

- 总览：可用邮箱、邮箱缺口、准备阻塞、注册、白包、协议和资源库存。
- 账号：按 `谷歌开发者账号池子.创建月份` 聚合，展示五项注册前置与下一步。
- 邮箱：只有第一天和第二天都通过才是正式可用；旧可用但缺少证据的是历史可用。
- IP：最多尝试两个邮箱；首个通过或绑定正式账号后不再复用。
- 卡资源：信用卡和手机卡均不自动释放。
- 质量：展示五类迁移判断和逐条原因，不执行迁移。
- 系统：本地用户、审计和数据来源；Python 任务入口当前为“暂未开放”。

账号进入开发者注册前必须同时具备有效完整料子、正式可用且养号完成的邮箱、有效绑定
IP、有效信用卡和非空 `新安卓料子池.域名`。官网完成度、白包和协议不阻塞注册；协议和
发布资料会阻塞白包提审。

## 手动同步

所有登录用户都可以在总览点击“同步数据”。系统一次只运行一个全量同步，使用
`src/feishu/FeishuClient` 按字段允许列表只读拉取。新版本完整写入并通过校验后，才会
原子替换当前快照；失败时页面继续使用上一成功版本。

同步需要本地 `.env` 中的 `FEISHU_APP_ID` 和 `FEISHU_APP_SECRET`。系统不做定时
或启动自动同步，也没有 CLI 同步参数。

## 用户与权限

所有页面都要求本地账号登录，无自助注册，也不使用飞书登录。

| 能力 | 管理员 | 运营人员 |
| --- | ---: | ---: |
| 查看业务页面与质量预览 | 是 | 是 |
| 触发手动只读同步 | 是 | 是 |
| 下载迁移确认 CSV | 是 | 否 |
| 查看和导出审计 | 是 | 否 |
| 创建、停用用户与重置密码 | 是 | 否 |

密码使用 Argon2id 保存。用户停用或密码重置后，已有会话立即失效。正式部署必须通过
HTTPS 反向代理，并设置 `DASHBOARD_COOKIE_SECURE=1`。直接开放 `0.0.0.0` 仅适合受信任
的局域网，并应在操作系统防火墙中限制端口来源。

## 迁移预览

基于当前成功快照生成 HTML 汇总和 UTF-8 BOM 确认 CSV：

```bash
android-account-dashboard migration-preview \
  --db local_data/dashboard.sqlite3 \
  --output-dir local_data/android_dashboard/migrations/review-001
```

输出为 `preview.html` 和 `confirmation.csv`。分类固定为：`可自动映射`、
`无法匹配`、`重复关联`、`IP超限`、`状态冲突`。CSV 的
`confirmed_action` 默认为空，供人工确认；以 `=`、`+`、`-` 或 `@` 开头的
单元格会被中和，避免电子表格公式注入。

该命令只写本地文件和 SQLite 预览记录，不修改飞书。后续飞书字段调整和历史数据迁移
需要单独计划、业务确认和管理员显式执行。

## 数据安全

同步在请求飞书时就使用字段允许列表。密码、2FA、备用码、卡片详情、API Key、Token 和
Webhook 不得进入 SQLite 快照、页面、迁移文件、审计详情或测试夹具。机器人通知只能发送
数量摘要。

`.env`、SQLite、`local_data/` 和真实快照不可提交 Git。示例文件只使用虚构账号、
`.invalid` 域名和文档保留 IP 网段。

## SQLite 备份与迁机

SQLite 中的用户、审计、同步和迁移记录必须迁移；飞书只读快照可以重新同步重建。

运行中备份时使用 SQLite 在线备份，不要只复制主数据库文件：

```bash
sqlite3 local_data/dashboard.sqlite3 \
  ".backup 'local_data/dashboard-backup.sqlite3'"
```

迁机流程：

1. 停止旧主机看板，完成一次在线备份并记录用户、审计和迁移批次数量。
2. 将备份文件和目标主机的本地密钥配置安全传输到新主机。
3. 用备份文件作为新主机的 `DASHBOARD_DB`，执行任一看板命令自动应用结构迁移。
4. 启动后核对用户、审计和迁移数量，再由登录用户手动执行一次飞书全量同步。
5. 验收通过后再开放新主机访问。

本项目只支持单主机 SQLite。不要让两台主机同时写同一个数据库；需要多实例时应迁移到
PostgreSQL，而不是共享 SQLite 文件。

## 当前限制

- 不提供任何飞书创建、更新、删除或历史迁移执行入口。
- 不自动同步，不配置定时任务。
- Python 脚本页面不显示命令、参数、计划或运行按钮。
- 不读取或展示敏感凭据字段。
- 写操作会在后续版本按完整业务模块逐个交付。
