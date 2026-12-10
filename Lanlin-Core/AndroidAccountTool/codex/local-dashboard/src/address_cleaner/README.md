# Google 地图中国地址批量清洗

这个项目用 Google Maps Geocoding API 批量检查中国地址。完整地址无法识别时，程序会从门牌、村/社区、道路、街道/乡镇到区县逐级缩短，并保留 Google 能识别的最长候选。

项目同时包含飞书基础能力和 Android 账号生产表校验模块。目录职责及本地文件放置约定见 `docs/project_structure.md`。

## 安装

需要 Python 3.9 或更高版本，以及已启用 Geocoding API 的 Google Maps API Key。

```bash
python -m venv .venv
source .venv/bin/activate
pip install .
export GOOGLE_MAPS_API_KEY='你的 API Key'
```

命令会自动读取项目根目录的 `.env`，不需要手动执行 `source .env`。

## 使用

输入支持 `.xlsx`、`.csv` 和 `.tsv`，默认地址列名是 `地址`：

```bash
clean-google-addresses input.xlsx output.xlsx
```

指定地址列、工作表和请求速度：

```bash
clean-google-addresses input.xlsx output.xlsx \
  --address-column 收货地址 \
  --sheet-name Sheet1 \
  --qps 5
```

完整地址只要获得 Google 结果就会停止查询。非部分匹配保留输入地址；如果 Google 标记为 `partial_match`，则直接采用它返回的标准地址和识别层级。只有 `ZERO_RESULTS` 才会继续查询更短的候选地址。

常用参数：

- `--cache-file local_data/cache/address_cache.sqlite3`：缓存文件。相同候选只请求一次，程序中断后重跑会复用缓存。
- `--min-level district`：最低降级到区县。可选 `province`、`city`、`district`、`street`、`road`、`village`、`house_number`。
- `--save-every 20`：每处理多少行保存一次输出。
- `--api-key-env GOOGLE_MAPS_API_KEY`：API Key 所在的环境变量。

程序保留输入表的所有列，并追加这些列：

- `原始地址`
- `Google可识别地址`
- `识别到的层级`
- `是否完整识别`
- `Google是否返回结果`
- `Google标准地址`
- `Google识别层级`
- `纬度`、`经度`、`Place ID`
- `是否部分匹配`
- `原地址是否修改`
- `Google状态`、`错误信息`

`是否完整识别` 表示原始候选本身被接受；`Google识别层级` 来自 Google 的地址组件类型，`识别到的层级` 则是本工具对候选截断层级的判断。

## 飞书基础能力

`.env` 中配置飞书自建应用：

```dotenv
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx
```

飞书自建应用需要开通并发布相应权限：多维表格读取/写入、电子表格读取/写入，并把应用加入目标文档的可访问范围。群机器人 Webhook 不使用上述应用凭证。

只检查应用鉴权：

```bash
feishu-probe
```

读取多维表格或电子表格：

```bash
feishu-probe --bitable-app-token bascxxx
feishu-probe --bitable-app-token bascxxx --table-id tblxxx --limit 5
feishu-probe --spreadsheet-token shtxxx --range 'Sheet1!A1:Z10'
```

脚本中可直接复用：

```python
from feishu import FeishuClient

client = FeishuClient()  # 自动读取 .env
records = list(client.get_bitable_records("bascxxx", "tblxxx"))
client.update_bitable_records(
    "bascxxx",
    "tblxxx",
    [{"record_id": "recxxx", "fields": {"状态": "完成"}}],
)

values = client.get_sheet_values("shtxxx", ["Sheet1!A1:Z100"])
client.update_sheet_values("shtxxx", "Sheet1!A1:B2", [["列1", "列2"], [1, 2]])
```

群机器人支持默认 `.env` 配置和多渠道 `config/feishu_bots.local.json`。后者包含 Webhook，已加入 `.gitignore`；格式参考 `examples/config/feishu_bots.example.json`。

```python
from feishu import FeishuBot, load_bot_channels

for channel in load_bot_channels():
    if channel.is_active:
        FeishuBot.from_channel(channel).send_text("任务执行完成")
```

## Android 账号生产表

逐表校验规则的确认进度记录在 `docs/validation_progress.md`，后续继续调整时从该
文件中的“下一张待确认”恢复。

刷新“安卓火箭”多维表格的本地元数据：

```bash
android-account-metadata
```

默认输出到 `local_data/android_account/metadata.json`。文件只包含 Wiki 节点、
子表、字段和视图定义，不读取或保存业务记录。可在代码中加载快照：

```python
from android_account import load_metadata

metadata = load_metadata()
```

只读校验全部业务记录：

```bash
android-account-validate
```

规则位于 `config/android_account_validation.json`，默认检查所有主字段的空值和重复，
并为允许主字段重复的表改用业务字段或组合字段检查，确保所有子表都有重复性
校验。料子、Gmail、IP、邮箱流程、注册、售卖等表还会按业务状态检查关键字段
填写情况。完整度和重复度画像输出到
`local_data/android_account/validation_report.html`，可直接用浏览器打开，不会修改
飞书数据。每次校验前
会先刷新表结构，确保新增或改名字段进入画像；离线排查时可使用
`--no-refresh-metadata`。问题明细使用每张子表的主字段值定位，不展示飞书记录
ID；机器人通知仍只发送数量汇总，不发送主字段明细。

发送不含账号明细的校验摘要到指定飞书机器人：

```bash
android-account-validate --bot-channel 测试
```

也可以在 `config/android_account_validation.json` 的 `notification.channel` 中配置默认
渠道；当前默认发送到“测试”。之后每次校验完成会自动发送，临时跳过通知使用
`--no-notify`。

## API 与数据说明

Google Maps 在中国大陆的覆盖和坐标展示可能受产品可用性、数据质量、配额及服务条款影响。工具只把 Geocoding API 的响应作为识别依据，不保证地址真实存在。请在批量处理前确认 Google Maps Platform 的计费、缓存和数据存储条款符合你的使用场景。

## 测试

```bash
pip install '.[dev]'
pytest
```
