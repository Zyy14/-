# 脚本用法总览

> 项目中所有可执行脚本的**一站式参考**。
> 两个主工作流（logo / store-listing）已有独立详细文档，本文只列速查并链接。
> 其余脚本（beauty / refresh / main / analyze_logos）在本文档内完整描述。

---

## 速查表

| 脚本 | 一句话 | 运行示例 | 详细文档 |
|------|--------|---------|---------|
| `logo_workflow.py` | LOGO 批量生成 + 审核 + 启动图 | `python logo_workflow.py generate --count 20` | → [logo-workflow-guide.md](logo-workflow-guide.md) |
| `store_listing_workflow.py` | Google Play 上架图 + 商店图 | `python store_listing_workflow.py generate --screenshots input/ --app-name "MyApp"` | → [store-listing-workflow-guide.md](store-listing-workflow-guide.md) |
| `beauty_workflow.py` | 美女图标准化工作流 | `python beauty_workflow.py generate --input-dir input/` | 本文档 § beauty |
| `main.py` | 飞书机器人（长连接） | `python main.py` | 本文档 § main |
| `refresh.py` | 浏览器自动两重登录 | `python refresh.py --headless` | 本文档 § refresh |
| `scripts/analyze_logos.py` | 离线参考图分析 → 词库（**全量重建**） | `python scripts/analyze_logos.py --theme fruit --build-library` | 本文档 § analyze_logos |
| `scripts/analyze_new_refer.py` | 已有主题**增量加图**（不覆盖精编词库） | `python scripts/analyze_new_refer.py --theme cartoon --dir logo4` | [theme-setup-guide.md](theme-setup-guide.md) § 增量加图 |

---

## beauty_workflow.py — 美女图标准化工作流

基于参考图 + 主题 prompt 模板，生成标准化美女素材图。支持按主题生成或按 App 描述自动匹配场景。

### 子命令一览

```
python beauty_workflow.py {generate,generate-from-app,approve,list,config}
```

### generate — 按主题批量生成

```bash
python beauty_workflow.py generate \
  --input-dir input/       # 或 --input-file single.png
  --theme coffee           # 可选，主题 ID
  --custom-prompt "..."    # 可选，覆盖主题 prompt
  --raw-prompt "..."       # 可选，完全自定义（不加 base）
  --extra "额外修饰词"      # 可选
  --provider openai_images_edits   # 可选，默认 openai_images_edits
  --n 3                    # 每张原图生成变体数量（1-10，默认 1）
```

`--input-dir` 与 `--input-file` 二选一。
`--theme` / `--custom-prompt` / `--raw-prompt` 三选一（按优先级递减覆盖）。

### generate-from-app — 按 App 描述自动生成

```bash
python beauty_workflow.py generate-from-app \
  --input-dir input/ \
  --app-description "一款社交聊天 App，主打年轻女性用户" \
  --num-scenes 3          # 候选场景数量，随机选 1 个（默认 3）
  --extra "..."           # 可选
  --provider openai_images_edits
  --n 2
```

工作流：调用 `AppSceneGenerator` 生成多个场景描述 → 随机选一个 → 组合 prompt → 生图。

### approve — 审核标记

```bash
python beauty_workflow.py approve --session 20260604_120000 --ids 1,3,5
python beauty_workflow.py approve --session 20260604_120000 --ids all
```

将指定图片标记为 approved，其 prompt 自动写入反馈词库。

### list — 列出所有 session

```bash
python beauty_workflow.py list
```

### config — 配置管理

```bash
python beauty_workflow.py config show              # 查看当前配置
python beauty_workflow.py config set-base           # 设置基础 prompt
python beauty_workflow.py config add-theme          # 添加新主题
python beauty_workflow.py config edit-theme         # 编辑已有主题
```

### 数据目录

```
beauty_workflow/
├── prompt_templates.json      # 主题 prompt 模板（config 命令管理）
└── feedback_library.json      # 动态反馈词库（approve 自动写入）

output/beauty_sessions/        # 生成结果（每 session 一个目录）
```

---

## main.py — 飞书机器人

通过飞书 WebSocket 长连接接收消息，解析指令后调用图片生成。

### 启动

```bash
python main.py
```

**前置条件**：`.env` 中配置 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`IMAGE_API_KEY`。

### 支持的聊天指令

| 指令 | 说明 |
|------|------|
| `/img <描述>` | 文字生图（默认 1024x1024） |
| `/image <描述>` 或 `/图片 <描述>` | 同上 |
| `/img 1024x500 <描述>` | 指定尺寸生图 |
| `/help` 或 `/使用说明` | 查看帮助 |
| `/info` | 查看当前配置（供应商、模型） |
| `/logo generate [选项]` | 批量 LOGO 生成（同 CLI） |
| `/logo approve --session ID` | LOGO 审核同步 |
| `/logo sync-good [选项]` | 一次性核对所有 session，增量补齐 good_prompts（省去逐个 approve） |
| `/logo status [--session ID]` | 查看 session 进度 |
| `/splash generate --session ID` | 为已通过 LOGO 生成启动图 |
| `/splash approve --session ID` | 启动图审核同步 |

`/logo generate` 支持的选项：`--count N`、`--provider xxx`、`--mode direct|llm|img2img`、`--theme cartoon|beauty|fruit|word`、`--with-names`。

`/logo sync-good` 支持的选项：`--theme xxx`（默认所有主题）、`--no-distill`（跳过 LLM 蒸馏）、`--dry-run`（只预览不写）。

参考图生图：直接在飞书发一张图片 + 文字描述即可触发（消息类型为 post 时解析图片）。

---

## refresh.py — 浏览器自动两重登录

用 Selenium（Chrome）自动打开指定 URL，完成 Nginx Basic Auth（第一重）+ 表单登录（第二重）。常用于刷新需要认证的内部网页。

### 用法

```bash
python refresh.py [选项]
```

| 参数 | 默认 | 说明 |
|------|------|------|
| `--url` | `.env` 的 `REFRESH_URL` | 目标 URL |
| `--nginx-username` | `.env` | Nginx 认证用户名（第一重） |
| `--nginx-password` | `.env` | Nginx 认证密码（第一重） |
| `--username` | `.env` | 登录表单用户名（第二重） |
| `--password` | `.env` | 登录表单密码（第二重） |
| `--headless` | 否 | 无头模式 |
| `--timeout` | 10 | 元素查找超时（秒） |

典型用法：

```bash
# 无头模式，凭证从 .env 读取
python refresh.py --headless

# 手动指定 URL
python refresh.py --url https://admin.example.com --headless
```

---

## scripts/analyze_logos.py — 离线参考图分析

扫描 `refer/` 下的参考图，调用多模态 API 分析风格，生成 `prompt_library.json` 和 `styles.json`。

> 详细的主题初始化流程见 → [theme-setup-guide.md](theme-setup-guide.md)

### 用法

```bash
python scripts/analyze_logos.py [选项]
```

| 参数 | 默认 | 说明 |
|------|------|------|
| `--theme` | `cartoon` | 主题名称 |
| `--build-library` | 否 | 分析完成后自动生成词库和风格库 |
| `--only-build` | 否 | 跳过分析，从已有中间文件直接生成词库 |

### 典型场景

```bash
# 完整流程：分析 + 建词库
python scripts/analyze_logos.py --theme fruit --build-library

# 只重建词库（已有分析结果时）
python scripts/analyze_logos.py --theme fruit --only-build
```

### 输出文件

| 文件 | 说明 |
|------|------|
| `refer/logo_prompts_{theme}.json` | 中间产物（每张图的分析结果） |
| `logo_workflow/{theme}/prompt_library.json` | 提示词库（分类分组） |
| `logo_workflow/{theme}/styles.json` | 风格库（id + name + keywords） |

---

## 相关文档

- [代码地图](code-map.md) — 函数/类 → file:line 精准索引
- [架构文档](architecture.md) — 模块职责、数据流
- [LOGO 工作流详细参考](logo-workflow-guide.md)
- [上架图工作流详细参考](store-listing-workflow-guide.md)
- [供应商配置指南](provider-guide.md)
- [主题配置指南](theme-setup-guide.md)
