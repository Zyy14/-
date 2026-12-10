# LOGO 工作流操作手册

## 典型工作流程

```
generate（批量生图）
    ↓
飞书表格审核，将满意的 LOGO 状态改为「已通过」
    ↓
approve --from-feishu（同步审核结果，记录优质 prompt）
    ↓
splash generate（以已选 LOGO 为参考图，生成启动图）
    ↓
飞书表格审核启动图
    ↓
splash approve --from-feishu（同步启动图审核结果）
```

> **新表 batch 流程**：`batch generate` 生图后会**自动为全部成功图标生成启动图**（无需单独触发
> `batch splash generate`），审核则走 `batch approve` / `batch splash approve`。详见
> [batch — 新表多主题批量生成](#batch--新表多主题批量生成)。

---

## 命令参考

### refresh — 自动打开网页并登录

```bash
python logo_workflow.py refresh [选项]
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--url URL` | `.env` 中的 `REFRESH_URL` | 目标网页 URL |
| `--username USER` | `.env` 中的 `REFRESH_USERNAME` | 登录用户名（第二重认证） |
| `--password PASS` | `.env` 中的 `REFRESH_PASSWORD` | 登录密码（第二重认证） |
| `--nginx-username USER` | `.env` 中的 `REFRESH_NGINX_USERNAME` | Nginx 认证用户名（第一重认证） |
| `--nginx-password PASS` | `.env` 中的 `REFRESH_NGINX_PASSWORD` | Nginx 认证密码（第一重认证） |
| `--headless` | `False` | 使用无头模式（不显示浏览器窗口） |
| `--timeout N` | `10` | 元素查找超时时间（秒） |

**两重登录说明：**

该网站有两重登录保护：
1. **第一重**：Nginx HTTP Basic Auth（浏览器弹窗认证）
2. **第二重**：网站登录表单（用户名+密码）

**示例：**

```bash
# 使用 .env 中配置的凭证（推荐）
python logo_workflow.py refresh

# 指定所有凭证
python logo_workflow.py refresh \
  --url https://8.163.48.140/ \
  --nginx-username nginx_user \
  --nginx-password nginx_pass \
  --username app_user \
  --password app_pass

# 使用无头模式
python logo_workflow.py refresh --headless
```

**配置方式：**

在 `.env` 文件中添加：

```env
REFRESH_URL=https://8.163.48.140/
# 第一重：Nginx 认证
REFRESH_NGINX_USERNAME=nginx_user
REFRESH_NGINX_PASSWORD=nginx_pass
# 第二重：网站登录
REFRESH_USERNAME=app_user
REFRESH_PASSWORD=app_pass
```

浏览器会保持打开状态，按 `Ctrl+C` 可关闭。

---

### generate — 批量生成 LOGO

```bash
python logo_workflow.py generate [选项]
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--count N` | `50` | 生成张数 |
| `--provider NAME` | `openai_official` | 图片生成供应商 |
| `--size WxH` | `1024x1024` | 图片尺寸 |
| `--mode MODE` | `direct` | 生成模式（见下表） |
| `--theme THEME` | `cartoon` | 词库主题（见下表） |

**生成模式：**

| 模式 | 说明 |
|------|------|
| `direct` | 直接使用词库中的 base_prompt 文字生图（默认） |
| `llm` | LLM 基于词库维度生成差异化 prompt（质量最高）；**cartoon 推荐用此模式**——direct 是字符串丸拼，combo 无法主导出图，易撞色、易照抄词库里的冷门主体 |
| `llm` | LLM 基于词库维度生成差异化 prompt（质量最高） |
| `img2img` | 随机选取 `refer/` 下的参考图 + 固定 prompt 进行图生图 |

**词库主题：**

| 主题 | 目录 | 说明 |
|------|------|------|
| `cartoon` | `logo_workflow/cartoon/` | 卡通 LOGO（默认） |
| `beauty` | `logo_workflow/beauty/` | 美女风格 |
| `fruit` | `logo_workflow/fruit/` | 水果主题 |
| `word` | `logo_workflow/word/` | 文字排版 |

每个主题有独立的 `styles.json`、`prompt_library.json`、`feedback_library.json`，以及独立的 `output/good_prompts_{theme}.json`。

**示例：**

```bash
# 生成 20 张，使用 openai_images 供应商
python logo_workflow.py generate --count 20 --provider openai_images

# 使用 img2img 模式生成 10 张
python logo_workflow.py generate --count 10 --mode img2img --provider openai_images_edits

# 生成 1024x1536 竖版
python logo_workflow.py generate --count 30 --size 1024x1536

# cartoon 主题推荐走 llm 模式（让 combo 主导、base 只当灵感，防撞色/防照抄冷门主体）
python logo_workflow.py generate --mode llm --theme cartoon --count 20 --provider openai_images
```

生成结果保存在 `output/logo_sessions/{session_id}/`，同时上传到飞书表格。

---

### approve — 标记已选 LOGO

```bash
python logo_workflow.py approve --session SESSION_ID [选项]
```

| 参数 | 说明 |
|------|------|
| `--session SESSION_ID` | 会话 ID，如 `20260521_120000`（必填） |
| `--ids 1,3,7` | 手动指定图片编号，逗号分隔 |
| `--from-feishu` | 从飞书表格读取「已通过」状态（与 `--ids` 二选一） |
| `--note TEXT` | 备注（可选） |

**示例：**

```bash
# 手动标记第 1、3、7 张
python logo_workflow.py approve --session 20260521_120000 --ids 1,3,7

# 从飞书同步（推荐）
python logo_workflow.py approve --session 20260521_120000 --from-feishu
```

approve 完成后：
- `session.json` 中对应 logo 的 `approved` 字段置为 `true`
- 优质 prompt 追加到 `output/good_prompts_{theme}.json`
- 动态反馈词库 `logo_workflow/{theme}/feedback_library.json` 更新

---

### sync-good — 批量核对所有会话，补齐 good_prompts

逐个会话跑 `approve --from-feishu` 很繁琐。`sync-good` 只调一次飞书全表读取，
扫描本地所有会话，按飞书「已通过」状态回填 `approved`，并把尚未记录的优质 prompt
**增量**补进对应主题的 `good_prompts_{theme}.json`（已记录的按 `gp_id` 去重，不重复写）。

```bash
python logo_workflow.py sync-good [选项]
```

| 参数 | 说明 |
|------|------|
| `--theme THEME` | 只处理指定主题（可选，默认处理所有主题） |
| `--no-distill` | 跳过风格蒸馏（避免大量 LLM 调用） |
| `--dry-run` | 只统计将新增多少条，不写任何文件 |

**示例：**

```bash
# 先预览将新增多少条（不写文件）
python logo_workflow.py sync-good --dry-run

# 正式补齐所有主题
python logo_workflow.py sync-good

# 只处理 beauty 主题，跳过蒸馏
python logo_workflow.py sync-good --theme beauty --no-distill
```

行为说明：
- 以飞书表格当前的「已通过」状态为准重新核对每个会话（img2img 模式不写 good_prompts）
- `good_prompts_{theme}.json` 增量补齐，已记录的 `gp_id` 不重复写
- 同步更新 `feedback_library.json`，并按主题触发蒸馏检查（同 approve）
- 重复执行幂等：已同步过的会再次扫描但新增 0 条
- 注意：飞书取消通过的 logo 不会从 good_prompts 中删除（只增不减）

---

### batch — 新表多主题批量生成

对接新表「设计批量生产记录表2.0」（DAO 为 `feishu_sync2.py`）。与旧表的差异：新表多一列
「主题」（C 列，人工填 cartoon/beauty/fruit/word），一次 `batch generate` 可跨多个主题批量出图。

新表列布局：A=logo说明 B=APPName **C=主题** D=logo图 E=状态 **F=产品文档** G=备注 H=mode I=session J=启动图说明 K=启动图 L=启动图状态 M=启动图备注。

```bash
python logo_workflow.py batch generate [--provider xxx] [--mode direct|llm|img2img]
```

| 参数 | 说明 |
|------|------|
| `--provider NAME` | 供应商（默认 `openai_official`） |
| `--mode MODE` | 生成模式（默认 `direct`）；cartoon 主题推荐 `llm`（combo 主导、防撞色/防照抄冷门主体） |

行为说明：
- 读新表全表，筛 B 列有 app_name、A/E 列为空（未生成过）的行
- 按 C 列「主题」分组，**每个主题各跑一个独立 session**（一主题一 session，使后续
  approve/sync-good 的单一 theme 逻辑无需改动）
- 主题为空或非法（不在 cartoon/beauty/fruit/word 白名单）的行会被跳过并在末尾汇总
- 每张图回填到对应行（D 列写图片，A/E/G:I 列写元数据），不覆盖 B/C 人工列与 F 产品文档列
- **生成图标后紧接着为本组全部成功图标生成启动图**（复用 `_run_splash_generation`）：
  此时飞书尚未审核，不看「已通过」状态，直接对所有非 failed 图标各出一张启动图，
  合成成品后回填新表 J–M 列。启动图供应商固定用 `openai_official`（走 `/images/edits`
  支持参考图），**不复用 `--provider`**（启动图固定使用图片编辑 provider）。
  只生成启动图，good_splash_prompts/审核记录等逻辑仍由 `batch splash approve` 负责
- 某个主题组失败不影响其余主题组继续

配套审核 / 同步（都加 `--sheet2` 走新表）：

```bash
# 从新表读「已通过」LOGO 写 good_prompts
python logo_workflow.py approve --session SESSION_ID --from-feishu --sheet2

# 核对新表全表，增量补齐 good_prompts
python logo_workflow.py sync-good --sheet2 [--theme xxx] [--no-distill] [--dry-run]
```

飞书机器人中对应指令：`/batch generate`、`/batch approve --session xxx`、
`/batch sync-good`、`/batch status`、`/batch splash generate --session xxx`、
`/batch splash approve --session xxx`。

新表流程：在 B 列填 app_name、C 列填主题，然后 `/batch generate` 即可。新表 token/id
默认值实测可用，如需切换可在 `.env` 设 `FEISHU_SHEET2_TOKEN` / `FEISHU_SHEET2_ID`。

#### batch splash — 新表启动图流程

新表已接入启动图流程（列 J–M）。**`batch generate` 已在生图后自动为全部成功图标生成启动图**
（见上文 batch 行为说明），因此常规流程不必再手动跑 `batch splash generate`。以下命令主要用于
**补齐/重跑**（例如个别图标启动图失败、或事后新增图标）：

```bash
# 以新表已通过 LOGO 为参考图补生成启动图（按 logo_id 去重，只补未出过的；回写 J–M 列）
python logo_workflow.py batch splash generate --session SESSION_ID [--count N] [--provider NAME]

# 标记满意的启动图（从新表读已通过状态，或手动指定序号）
python logo_workflow.py batch splash approve --session SESSION_ID --from-feishu
python logo_workflow.py batch splash approve --session SESSION_ID --ids 1,2 [--note TEXT]
```

`batch splash` 内部切到新表 DAO（`_use_sheet2()`）后复用 `splash generate` / `splash approve` 的同一套逻辑，两段式流程（纯背景 + 代码合成 logo）与 `splash generate` 完全一致，详见下文 [splash generate](#splash-generate--生成启动图)。成品同样存 `output/splash_sessions/{session_id}/`，并回写新表 J（说明）/K（图）/L（状态）/M（备注）列。

> **前置**：需在飞书新表手工加 J–M 四列表头（启动图说明 / 启动图 / 启动图状态 / 启动图备注）。代码只读写这些列，不会自动建列。
>
> 旧表 splash 流程（`splash generate` / `splash approve`，走 H–K 列）保持不变。

#### 产品文档字段（F 列，仅 beauty 生效）

新表 F 列「产品文档」可选填一个**飞书文档链接**（docx 或 wiki 均可），让 beauty 主题的
LOGO 按该 App 的实际产品主题定制道具、氛围与背景色（例如产品是「冥想 App」，剪影美女
手里就会拿冥想相关道具、氛围偏静谧）。

| 项目 | 说明 |
|------|------|
| 生效主题 | **仅 `beauty`**。fruit/word/cartoon 忽略此列，行为不变 |
| 填写内容 | 飞书 docx 或 wiki 文档 URL；正文由系统自动拉取并用 LLM 提炼一行英文主题摘要 |
| 留空 | 回退通用逻辑，走该主题默认的道具/氛围/背景色（与未接入前完全一致），**该行正常生成** |
| 取不到正文 | 链接无效 / 无权限 / 解析失败时 **剔除该行、不生成**（避免产出与产品主题不符的图）；日志打印被跳过的行数 |

**行为区分**：F 列留空表示"这行不需要定制"，走通用生成；F 列填了链接却读不到，视为"定制意图未满足"，宁可不出图也不产出与产品不符的通用图。两种情况的判定结果都会在运行日志里逐行打印（`📄 [app_name] ...`），读取失败的具体原因（无权限 / 链接无效 / 正文为空等）由 `feishu_sync2.read_doc_content` 记入 `logs/bot_*.log`。

**权限前置依赖**：拉取文档正文需要飞书开放平台应用具备文档读权限，否则该列始终取不到
正文、导致填了链接的行被跳过：

- `docx:document:readonly` — 读 docx 文档正文（raw_content）
- `wiki:wiki:readonly` — 读 wiki 节点（get_node → 关联的 docx，再取正文）

在飞书开放平台后台给应用勾选以上权限并发布版本后，F 列的产品文档链接才会生效。

---

### splash generate — 生成启动图

```bash
python logo_workflow.py splash generate --session SESSION_ID [选项]
```

| 参数 | 说明 |
|------|------|
| `--session SESSION_ID` | LOGO 会话 ID（必填） |
| `--count N` | 生成张数（默认为全部目标 LOGO） |
| `--provider NAME` | 供应商（默认 `openai_images_edits`） |

**生成范围**：优先取「已通过」LOGO；若该会话一张都还没通过，则回退为**全部非 failed 图标**都出启动图（不再报错退出），便于审核前先出图。已出过启动图的 LOGO 按 `logo_id` 去重跳过。此外，凡属于「已通过」LOGO 的启动图，其 prompt 会在生成阶段直接沉淀到 `good_splash_prompts_{theme}.json`（按 `gsp_id` 幂等去重），覆盖「先出图 → 后在飞书通过 LOGO → 重跑被去重跳过」的漏记场景；启动图成品审核（含反馈词库/蒸馏）仍由 `splash approve` 负责。

启动图成品尺寸为 `1125x2436`（竖屏），采用**「背景 + 代码合成 logo」**两段式流程：

1. **生成背景**：以已选 LOGO 为参考图**仅用于取色**，供应商生成一张渐变/星光/柔光背景（无角色、logo、UI），顶部约 30% 保持干净留白供叠 logo。背景内**由 AI 直接画入唯一一处艺术字 "Welcome"**（从画布顶部量起约画布高 40% 处居中，属于中上区域、不靠下；字体风格每次从 10 种风格池 `_SPLASH_WELCOME_STYLES` 随机——手写连笔/细衬线/圆润/泡泡/art-deco/柔光描边/几何/笔刷/手绘/极简，贴合整体调性、拼写正确），不再画其他文字。
2. **代码合成 logo**：把该 LOGO 叠加到背景上——水平居中、中心位于画布高约 25% 处（居中偏上）、宽度约占画布宽 30%，并加**圆角（半径约 logo 宽 18%，app 图标风）+ 柔和投影**，按 alpha 通道合成，输出 `1125x2436` PNG 成品（见 `_composite_logo_on_splash`）。

**示例：**

```bash
# 为所有已选 LOGO 生成启动图
python logo_workflow.py splash generate --session 20260521_120000

# 只生成前 3 张
python logo_workflow.py splash generate --session 20260521_120000 --count 3
```

生成结果保存在 `output/splash_sessions/{session_id}/`。

---

### splash approve — 标记已选启动图

```bash
python logo_workflow.py splash approve --session SESSION_ID [选项]
```

| 参数 | 说明 |
|------|------|
| `--session SESSION_ID` | 会话 ID（必填） |
| `--ids 1,2` | 手动指定启动图序号 |
| `--from-feishu` | 从飞书表格读取（与 `--ids` 二选一） |
| `--note TEXT` | 备注（可选） |

**示例：**

```bash
python logo_workflow.py splash approve --session 20260521_120000 --from-feishu
```

approve 完成后：
- 优质 prompt 追加到 `output/good_splash_prompts.json`
- 启动图反馈词库 `logo_workflow/{theme}/splash_feedback_library.json` 更新
- 触发 LLM 蒸馏，将风格洞察写入 `logo_workflow/{theme}/styles.json` 的 `distilled_splash_hint` 字段

---

### styles — 管理风格库

#### 列出所有风格

```bash
python logo_workflow.py styles list
```

#### 新增风格

```bash
python logo_workflow.py styles add \
  --id cyberpunk \
  --name 赛博朋克 \
  --keywords "neon, dark, futuristic, glitch, electric blue"
```

#### 启用 / 禁用风格

```bash
# 禁用某个风格（不参与生图）
python logo_workflow.py styles toggle --id cyberpunk --enabled false

# 重新启用
python logo_workflow.py styles toggle --id cyberpunk --enabled true
```

#### 查看历史优质 prompt

```bash
# 查看全部
python logo_workflow.py styles prompts

# 按风格过滤
python logo_workflow.py styles prompts --style flat_minimal
```

---

## 会话目录结构

```
output/
├── logo_sessions/
│   └── 20260521_120000/          # session_id = 生成时间戳
│       ├── session.json           # 会话元数据（所有 logo 信息）
│       ├── ChatBot-logo.png       # 带 app_name 时（--with-names / batch）
│       ├── logo_002.png           # 无 app_name 时（普通 generate）
│       └── ...
└── splash_sessions/
    └── 20260521_120000/           # 与 LOGO 会话共用 session_id
        ├── splash_session.json    # 启动图会话元数据
        ├── splash_001_logo_003.png
        └── ...
```

---

## LOGO 产物规则

落盘前由 `_finalize_logo_bytes` 统一后处理（见 `logo_workflow.py`）：

| 项目 | 规则 |
|------|------|
| 文件名（有 app_name） | `{AppName}-logo.png`，app_name 仅做文件系统非法字符清洗、空格转下划线；同 session 重名时追加 `_{logo_id}` 防覆盖 |
| 文件名（无 app_name） | `logo_{idx:03d}.png`（普通 generate 保持原样） |
| Alpha 通道 | 关闭。带透明的图先白底合成再转 RGB（透明区填白，不变黑） |
| 尺寸 | 强制 1024×1024（上游正常已是，非标尺寸 LANCZOS 兜底校正） |
| 体积 | 不限制。PNG 无损 optimize 重存，不再降色压缩（避免损耗画质） |

> 注意：session.json 里的 `id` 始终是 `logo_{idx:03d}`（approve / splash / good_prompts / 飞书匹配均依赖它），只有物理文件名 `file` 字段会随 app_name 变化。

---

## 常见问题

**Q：generate 报错"没有可用风格"**

检查 `logo_workflow/{theme}/styles.json` 是否为空，或所有风格的 `enabled` 都为 `false`。运行 `styles list --theme {theme}` 查看当前状态。

**Q：approve --from-feishu 没有同步到任何 LOGO**

确认飞书表格中对应行的状态列已改为「已通过」，且 `FEISHU_APP_ID` / `FEISHU_APP_SECRET` 配置正确。

**Q：还没通过任何 LOGO，可以先出启动图吗？**

可以。若该会话一张 LOGO 都没通过，`splash generate` 会自动回退为「全部非 failed 图标」都出启动图，不再报错退出。等之后在飞书通过了某些 LOGO 再重跑，其 prompt 会被沉淀到 `good_splash_prompts`；只有全部图标都失败/不存在时才会报 `该会话没有可用的图片`。

**Q：如何重新生成某个会话的启动图**

直接再次运行 `splash generate --session SESSION_ID`，已出过启动图的 LOGO 会被跳过（**按 `logo_id` 去重**），只为新增（新在飞书通过）的 LOGO 生成。每次运行都会先从飞书增量回读已通过 LOGO（以飞书为准），因此「先通过一张 → 再在飞书通过其余」后重跑也能把缺的补齐。

---

## logo_bridge.py — 无飞书 JSON 文件协议（供外部项目调用）

`logo_bridge.py` 是一个薄 bridge，复用本仓库的 Logo 与启动图核心能力，但**不绑定飞书**、
不复制工作流代码，以 JSON 文件协议被外部项目（如 StoreImagesGenerator）以子进程安全调用。

### 调用方式

```bash
python logo_bridge.py \
  --request /abs/path/request.json \
  --events  /abs/path/events.jsonl \
  --result  /abs/path/result.json
```

三个参数都必须是绝对路径。退出码：`0`=完成（含单项失败）、`2`=request 非法、`3`=内部错误。
失败前会尽量把结构化错误写进 result.json。

### request.json 示例

```json
{
  "schema_version": "1.0",
  "job_id": "job_20260811_001",
  "work_dir": "/abs/受控job目录",
  "provider": "openai_official",
  "size": "1024x1024",
  "items": [
    {
      "project_id": "proj_001",
      "variant": 1,
      "app_name": "MyApp",
      "description": "任务管理 App（可选）",
      "logo_requirement": "卡通猫吉祥物（可选）",
      "theme": "cartoon",
      "mode": "direct",
      "splash": true
    }
  ]
}
```

- 每个 `(project_id, variant)` 是一个 item，产物落在 `work_dir/{project_id}__v{variant}/`，
  目录名只由 project_id + variant 决定（不含 app_name），**避免同名 App 产物错配**。
- `work_dir` 缺省为 request 文件所在目录；**已存在且非空的 item 目录会被拒绝覆盖**（标记 skipped）。
- `mode`：`direct`（词库 prompt 直接拼，无网络）/ `llm`（LLM 生成变体，需网络）/ `img2img`（参考图）。
- `theme`：`cartoon` / `beauty` / `fruit` / `word`。

### events.jsonl 事件

每行一个 JSON，`type` 取值：`job_started`、`item_started`、`stage`
（`stage=logo_generating` / `splash_generating`）、`item_completed`、`job_completed`、`job_cancelled`。
每条都带 `schema_version` / `ts`（UTC）/ `job_id`；失败带 `error={code,message,retryable}`。

### result.json manifest

逐项回传 `project_id` / `variant` / `logo_status` / `splash_status` / `logo_path` /
`logo_prompt` / `splash_path` / `metadata`（可安全持久化的生成元数据）。单项失败带 `error`，
`retryable` 标注是否可重跑。

### 单元测试

```bash
.venv/bin/python -m unittest tests.test_logo_bridge -v
```

用 mock 图片生成器（不打模型、不接触飞书），覆盖成功、Logo 阶段失败、启动图阶段失败、
非法 schema、重复 (project_id, variant) 与同名 App、不覆盖已有 job、manifest / 事件格式。
