# 飞书导入与 slogan 生成工作流 — 设计文档

## 背景 / 目标

当前把飞书上的产品信息导入本地项目，靠人工：在飞书看文档、抄产品名和描述、下载截图、在 Web 端逐个建项目、再手敲每张图的标题文案。流程繁琐且易错。

本设计实现一个**本地 CLI 脚本**，一键完成：

1. 读飞书**多维表格（bitable）**，每行 = 一个产品；
2. 顺每行的「APP文档」链接读飞书云文档（docx）正文，按固定结构提取**产品名**与**App 描述**；
3. 下载每行「截图」附件（按表中顺序）；
4. 据 App 描述 + 全部截图，用 Gemini **多模态**一次生成 N 条英文页面文案（N = 截图张数），落到每页 `title`；
5. 复用现有落盘逻辑在本地建项目（`uploads/<pid>/` + `meta.json` + 截图）；
6. 本地台账去重，已导入的行跳过。

飞书侧**只读**。

## 关键决策（已与用户确认）

| 决策点 | 结论 |
| --- | --- |
| 飞书文档形态 | 多维表格 bitable，一行一产品 |
| 截图存储 | bitable 附件字段 |
| 产品名/描述来源 | 不是 bitable 列，而是「APP文档」列（飞书云文档链接）指向的 docx 正文 |
| 提取规则 | docx **标题的第一个单词** = APP 名；**第一段正文** = App 描述（固定结构解析，不用 LLM） |
| slogan 落点 | 直接写进 `pages[].title`，**slogan 即 title**，不新开字段、不另存原始记录 |
| slogan 语言 | 英文 |
| slogan 生成方式 | 独立 Gemini 调用（多模态：描述文字 + 全部截图），不蹭 `derive_profile` |
| 去重 | 本地台账记录已导入的 bitable `record_id` |
| 落盘对接 | **方案 A**：把建项目逻辑从 `app.py` 抽到 `core/project_store.py`，`app.py` 与脚本共用 |
| 尺度（社交向/中性向） | 模块顶部静态常量写死，改代码切换，不做 CLI 参数 |
| 重试兜底 | 字符/字数重试耗尽时用最接近的一版 + 日志告警，**继续导入**（不阻塞） |

## 模块划分

```
scripts/feishu_import.py         ← CLI 入口：编排流水线 + 去重台账 + 控制台输出
   │
   ├── core/feishu_import/        ← 飞书导入子包
   │     ├── __init__.py
   │     ├── client.py            ← 飞书只读 I/O（鉴权 / bitable 读行 / docx 读正文 / 附件下载）
   │     ├── doc_parser.py        ← 纯函数：docx 正文 → {name, description}
   │     └── slogan.py            ← 描述 + 截图 → N 条英文文案（独立 Gemini 多模态调用）
   │
   └── core/project_store.py      ← 从 app.py 抽出的落盘逻辑（create/save/load project）
                                     留在 core 根：Web 端与脚本共用，与「飞书」无关
```

职责边界（每个单元可独立理解与测试）：

- **client.py** — 只懂飞书协议。输入 bitable 标识，输出「行列表 + 每行 docx 链接 + 附件字节」。不含业务语义。
- **doc_parser.py** — 纯函数，无 IO。输入 docx 结构化正文，按「标题首词 = 名、首段 = 描述」抽取。可单测。
- **slogan.py** — 输入描述 + 截图字节 + 张数，输出 `list[str]`。LLM 不可用/重试耗尽仍返回尽力结果（不抛、不阻塞）。
- **project_store.py** — 单一落盘真相源。`app.py` 与脚本共用，保证两端建出的项目结构一致。
- **feishu_import.py** — 编排 + 去重台账 + 控制台。无协议细节、无业务解析。

## 数据流

```
1. 鉴权          client.get_token()  →  tenant_access_token（缓存，过期前复用）
2. 读 bitable    client.list_records()  →  [{record_id, docx_url, attachments:[file_token...]}]
3. 去重过滤      读本地导入台账，跳过 record_id 已导入的行
4. 逐行处理（错误隔离，单行失败不中断整批）：
   a. client.read_docx(docx_url)        → 结构化正文
      doc_parser.extract(正文)          → {name, description}
   b. client.download_attachments(...)  → [bytes...]（按 bitable 顺序）
   c. slogan.generate(description, 截图字节[], N) → N 条文案
   d. project_store.create_project(name, 截图, titles=N条文案) → meta（含 pid）
   e. 把 record_id 记入导入台账
5. 汇总          控制台：新建 X / 跳过 Y / 失败 Z（含失败原因）
```

**错误隔离**：单行任一环节失败（文档读不到、截图下载失败、落盘出错）只记该行失败并继续。失败的 `record_id` **不**记入台账，下次可重试。

## 模块细节

### core/project_store.py（从 app.py 抽取）

把以下逻辑从 `app.py` 搬出，`app.py` 改为 `from core.project_store import ...` 并保留原函数名（或薄封装），确保现有调用不变、测试不回归：

- `_project_dir(pid)` / `_load_project(pid)` / `_save_project(proj)` / `_list_projects()`
- `_create_project_from_plan(...)` 中与落盘相关的核心（建 pid、写 `meta.json`、写 `pages[]`、`BATCH_DEFAULT_PAGE_OVERRIDE`）抽成可被脚本直接调用的 `create_project(name, screenshots, titles, *, background=None)`。

新增对外函数（脚本使用）：

```python
def create_project(name: str,
                   screenshots: list[bytes | Path],
                   titles: list[str],
                   *, background: bytes | Path | None = None) -> dict:
    """落盘建一个上传项目，返回 meta（含 id）。
    - pid = uuid4().hex[:10]，与 Web 端一致
    - 截图按顺序存为 src_1..src_N（扩展名按内容/源推断）
    - 每页 overrides 用 BATCH_DEFAULT_PAGE_OVERRIDE（五项全关），与 Web 端一致
    - titles[i] 写入 pages[i].title（缺位留空串）
    """
```

`BATCH_DEFAULT_PAGE_OVERRIDE` 一并迁到 `project_store`（或在两边 import 同一处），避免常量漂移。

**验收**：抽取后跑现有测试套件（尤其涉及 `_create_project_from_plan` / `/api/upload` 的用例）全绿。

### core/feishu_import/client.py

复用参考项目（`chatgpt-image/feishu_sync.py`）的鉴权范式，但 API 换成 bitable + docx + drive：

- **鉴权**：`POST /auth/v3/tenant_access_token/internal`，`{app_id, app_secret}` → `tenant_access_token`，内存缓存到过期前 60s。凭证读 `FEISHU_APP_ID` / `FEISHU_APP_SECRET`（与现有 `.env` 一致）。
- **读 bitable 行**：`GET /bitable/v1/apps/{app_token}/tables/{table_id}/records`（分页 `page_token`）。从字段里取「APP文档」列（链接）与「截图」列（附件数组，每项含 `file_token` / `name`）。
- **读 docx 正文**：`GET /docx/v1/documents/{document_id}/blocks`（分页），得到块序列；从 docx 链接里解析 `document_id`。
- **下载附件**：bitable 附件需带 `extra`（指明所属 app/table/record）走 `GET /drive/v1/medias/{file_token}/download`，返回字节。
- 失败抛带上下文的异常，由编排层按行隔离。

`app_token` / `table_id` 来源：`.env` 配置（`FEISHU_BITABLE_APP_TOKEN` / `FEISHU_BITABLE_TABLE_ID`），或从用户给的 bitable URL 解析。`.env.example` 补充这两项。

### core/feishu_import/doc_parser.py（纯函数）

```python
def extract(blocks: list[dict]) -> dict:
    """docx 块序列 → {"name": str, "description": str}。
    - name        = 标题块文本的第一个空格分词（首个单词）
    - description = 第一段正文（首个非空段落块）的纯文本
    去除富文本样式，仅取文字；找不到对应块时该字段回落空串。
    """
```

无 IO，输入飞书 docx 的 blocks 结构，纯解析。可针对样例文档结构写单测。

### core/feishu_import/slogan.py

**签名**

```python
def generate(description: str, screenshots: list[bytes], n: int) -> list[str]:
    """据 App 描述 + 全部截图，生成 n 条英文页面文案（顺序与截图对应）。
    LLM 不可用或重试耗尽仍不达标 → 返回尽力结果（不抛、不阻塞）。"""
```

**模块顶部静态常量（写死，改代码即调）**

```python
SLOGAN_SCALE     = "neutral"   # "social"（隐晦社交向）| "neutral"（绝对中性向）
WORDS_PER_SLOGAN = 3           # 每条单词数
TARGET_CHARS     = 16          # 每条精确字符数（含空格）；None = 不锁字符数
MAX_RETRIES      = 3           # 字数/字符校验不达标时的重试上限
BANNED_WORDS     = {"save", "add", "share", "upload", ...}  # 封杀的低级工具词
VERBS_LEDGER     = <运行期数据目录>/used_verbs.json          # 跨运行动词台账
```

**Prompt 组装要点**（系统化用户那份详细要求）：

- **结构锁死**：每条恰好 `WORDS_PER_SLOGAN` 个英文单词，无多余介词/修饰词。
- **字符等宽**：连空格每条精确 `TARGET_CHARS` 字符。
- **抗干扰**：忽略截图上的占位假字（placeholder），文案 100% 基于产品文档的定位与功能。
- **动词去重**：每组首动词全新；注入 `used_verbs.json` 历史动词作为禁用首词；封杀 `BANNED_WORDS`，改用具场景感的高级动词。
- **叙事节奏**：前半数截图拔高立意（情绪价值/生活方式/圈层共鸣，脱离具体功能），后半数优雅结合 App 核心功能（N=4 即前 2 后 2；N 为奇数时前半向下取整，如 N=5 → 前 2 后 3）。
- **尺度切换**（按 `SLOGAN_SCALE` 选注入哪段策略）：
  - `social`：表面实用工具，字里行间擦边，暗示寻找同好/灵魂共鸣/日常羁绊；
  - `neutral`：彻底切断交友/匹配暗示，回归极简克制的高品质记录/效率工具定位，过审优先。

**多模态调用**（复用 `config.get_client()` + `derive_profile` 范式）

```python
client = config.get_client()
contents = [prompt_text] + [types.Part.from_bytes(data=img, mime_type="image/png")
                            for img in screenshots]
resp = client.models.generate_content(model="gemini-3.5-flash", contents=contents, config=...)
```

Gemini 单次调用可同时接收全部截图（4 张及以上），这也是「按顺序输出对应文案」所必需的。

**校验 + 重试回路**（保证字数/字符红线）

1. 读 `used_verbs.json` → 注入 prompt 作禁用首词。
2. 组 prompt（尺度段 + 前抽象后落地 + 封杀词 + 历史禁用动词）+ 多图，调一次 Gemini。
3. 代码逐条校验：单词数 == `WORDS_PER_SLOGAN`？字符数 == `TARGET_CHARS`？首词不在禁用/封杀表？
4. 有违规 → 带具体反馈（"第2条17字符需16"/"第3条用了 Save"）重试，至多 `MAX_RETRIES` 次。
5. 通过（或重试耗尽取最接近一版）后：把每条首动词追加进 `used_verbs.json`，返回。

### scripts/feishu_import.py（CLI 入口）

编排上面的数据流。**CLI 参数**：

- `--dry-run`：只读飞书 + 提取 + 打印将建哪些项目；不落盘、不写台账、不调 slogan LLM（省钱预览）。
- `--limit N`：只处理前 N 个未导入行（调试）。
- 默认无参：全量跑。

**控制台输出**：沿用参考项目风格，逐行打印进度；末尾汇总「新建 X / 跳过 Y / 失败 Z（含原因）」。**不**发飞书 webhook 通知（本地手动跑，控制台足够）。

## 跨运行状态（两份独立台账，均不入 git）

| 台账 | owner | 内容 | 作用 |
| --- | --- | --- | --- |
| 导入去重台账 | `feishu_import.py` | 已导入的 bitable `record_id` 集合 | 跳过重复导入 |
| 动词台账 `used_verbs.json` | `slogan.py` | 历史所有 slogan 的首动词 | 跨包/跨运行动词物理去重 |

存放于运行期数据目录（如 `core/feishu_import/_state/`），`.gitignore` 排除。

## 测试

- **doc_parser**：构造 docx blocks 样例（标题首词 / 首段 / 缺失块回落），断言 `extract` 输出。纯函数，无需 mock。
- **slogan 校验逻辑**：把「数单词/数字符/查禁用词」抽成纯函数单测（不调 LLM）；重试反馈文案的拼装也可单测。
- **project_store**：抽取后跑现有涉及建项目的测试套件，确认无回归；新增 `create_project` 的落盘单测（建到临时目录，断言 `meta.json` 结构与 `pages[].title`）。
- **client**：网络 I/O，单测里 mock `requests`/SDK 响应，验证分页与字段解析；真实联调走 `--dry-run` 手动验证。

## 配置（.env 新增）

```
# 飞书自建应用凭证（与现有 FEISHU_APP_ID/SECRET 复用）
FEISHU_APP_ID=...
FEISHU_APP_SECRET=...
# 多维表格定位
FEISHU_BITABLE_APP_TOKEN=...
FEISHU_BITABLE_TABLE_ID=...
```

飞书自建应用需开通权限：bitable 只读、docx 只读、drive 只读（下载附件）。

## 非目标（YAGNI）

- 不做回写飞书（只读）。
- 不做飞书 webhook 通知。
- 不把尺度/字数做成 CLI 参数或表格列（静态常量足够）。
- slogan 不单独存原始记录（slogan 即 title，单一来源）。
- 不做增量字段更新（已导入行整体跳过；需重导则手动清台账记录）。
