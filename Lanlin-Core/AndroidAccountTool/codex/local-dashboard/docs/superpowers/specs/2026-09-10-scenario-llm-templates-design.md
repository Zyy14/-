# 场景化 LLM 邮件模板系统 — 设计文档

> **日期**: 2026-09-10
> **状态**: 已确认，待实施
> **影响模块**: `android_dashboard` 的转发检测子系统

## 1. 背景与动机

当前的转发检测模板系统存在以下问题：

- **只有 1 个内置模板**（`日常安排`），风格为办公通知类，不自然
- **变量仅 4 个**（`check_token`、`task_id`、`sent_at`、`sent_at_local`），邮件内容几乎固定
- **无进阶机制**：每次发送独立选模板，不记录账号历史
- **匹配依赖 6 位随机码**（如 `FC3XY7`），在正文中非常突兀

目标：将模板系统改造为**场景化、LLM 驱动、自然语句匹配**的邮件生成系统。

## 2. 核心决策

| # | 决策 | 选择 |
|---|------|------|
| 1 | 模板主题 | 交友/生活等社交场景，废弃办公通知风格 |
| 2 | 进阶方式 | 阶段式 prompt：每场景分 stage，系统按账号进度自动选 |
| 3 | 可变元素 | LLM 全量生成主题+正文，模板变为场景 prompt |
| 4 | 匹配方式 | 自然匹配句（系统生成唯一句子，LLM 融入正文） |
| 5 | LLM Provider | 可配置，默认 DeepSeek |
| 6 | 旧模板处理 | 完全废弃，新系统替代 |
| 7 | 语言 | **邮件内容和匹配句用英语**，Dashboard UI 和场景名称保持中文 |

## 3. 系统架构

```
┌───────────────────────────────────────────────────────────┐
│                    场景化 LLM 邮件系统                       │
├───────────┬──────────────┬──────────────┬─────────────────┤
│  场景管理  │  LLM 生成引擎  │  匹配句系统   │  进阶追踪       │
│           │              │              │                 │
│ Scenario  │ Provider抽象  │ 句模板+变量池  │ 账号×场景→阶段  │
│  Stage    │ Prompt组装    │ 唯一性生成    │ 自动推进        │
│  CRUD     │ 输出解析+验证  │ 精确+模糊匹配  │ 场景轮换       │
│  UI管理   │ 错误降级      │ Header辅助    │                │
├───────────┴──────────────┴──────────────┴─────────────────┤
│                    发送与检测流水线                          │
│  选场景+阶段 → 生成匹配句 → LLM生成邮件 → SMTP发送          │
│  → IMAP监听 → 匹配句搜索 → 匹配成功/超时                    │
├───────────────────────────────────────────────────────────┤
│                    数据层 (SQLite)                          │
│  forward_scenarios / forward_scenario_stages               │
│  forward_match_phrases / forward_account_progress          │
│  forward_check_runs / forward_check_items (改造)            │
└───────────────────────────────────────────────────────────┘
```

### 3.1 端到端流水线

```
用户创建任务 (UI / 定时)
        │
        ▼
  选择场景+阶段 (按账号进度自动选，或手动指定)
        │
        ▼
  生成匹配句 (从句模板+变量池随机填充，确保唯一)
        │
        ▼
  组装 LLM Prompt (场景的 system_prompt + user_prompt + 匹配句约束)
        │
        ▼
  调用 LLM 生成完整邮件 (主题 + 正文)
        │
        ▼
  验证输出 (匹配句存在？长度合规？格式正确？)
        │
        ▼
  快照保存 (scenario_slug, stage, match_phrase, subject, body, llm_provider, prompt)
        │
        ▼
  SMTP 发送
        │
        ▼
  IMAP 监听 → 在转发邮件正文中搜索匹配句 → 匹配成功/延迟/超时
        │
        ▼
  推进账号进度 (current_stage += 1，或标记场景完成)
```

## 4. 数据模型

### 4.1 新增表

```sql
-- 场景表
CREATE TABLE forward_scenarios (
    slug        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT '交友',
    description TEXT NOT NULL DEFAULT '',
    enabled     INTEGER NOT NULL DEFAULT 1,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 阶段表
CREATE TABLE forward_scenario_stages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_slug   TEXT NOT NULL REFERENCES forward_scenarios(slug),
    stage           INTEGER NOT NULL,
    stage_name      TEXT NOT NULL,
    system_prompt   TEXT NOT NULL,
    user_prompt     TEXT NOT NULL,
    constraints_json TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(scenario_slug, stage)
);

-- 账号进度表
CREATE TABLE forward_account_progress (
    target_email    TEXT NOT NULL,
    scenario_slug   TEXT NOT NULL REFERENCES forward_scenarios(slug),
    current_stage   INTEGER NOT NULL DEFAULT 1,
    completed       INTEGER NOT NULL DEFAULT 0,
    last_sent_at    TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (target_email, scenario_slug)
);

-- 匹配句模板表
CREATE TABLE forward_match_phrases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    category        TEXT NOT NULL,
    phrase_template TEXT NOT NULL,
    variables_json  TEXT NOT NULL DEFAULT '{}',
    enabled         INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
```

### 4.2 已有表变更

```sql
-- forward_check_items 新增列
ALTER TABLE forward_check_items ADD COLUMN scenario_slug TEXT;
ALTER TABLE forward_check_items ADD COLUMN scenario_stage INTEGER;
ALTER TABLE forward_check_items ADD COLUMN match_phrase TEXT;
ALTER TABLE forward_check_items ADD COLUMN llm_provider TEXT;
ALTER TABLE forward_check_items ADD COLUMN llm_model TEXT;
ALTER TABLE forward_check_items ADD COLUMN generation_prompt TEXT;

-- forward_check_runs: template_mode 取值变更
-- 旧值: "rotate" / "random" / "manual"
-- 新值: "auto" / "scenario_fixed" / "scenario_stage_fixed"
```

### 4.3 保留不变

- `forward_check_items` 上的快照字段 `template_name`、`message_subject`、`message_body` 保留，继续写入 LLM 生成的内容
- `forward_mail_templates` 表保留（历史数据），不再写入新记录

### 4.4 Python 模型

```python
@dataclass
class Scenario:
    slug: str           # "老朋友" — 人类可读主键
    name: str
    category: str       # "交友"
    description: str
    enabled: bool
    sort_order: int
    stages: list[ScenarioStage]

@dataclass
class ScenarioStage:
    scenario_slug: str
    stage: int          # 1, 2, 3
    stage_name: str     # "打招呼"
    system_prompt: str
    user_prompt: str
    constraints: dict   # {"max_length": 150, "tone": "warm"}

@dataclass
class AccountProgress:
    target_email: str
    scenario_slug: str
    current_stage: int
    completed: bool
    last_sent_at: str | None

@dataclass
class MatchPhraseTemplate:
    id: int
    category: str
    phrase_template: str  # "上次{activity}已经是{time_expr}的事了"
    variables: dict       # {"activity": ["爬山","吃火锅",...], ...}
    enabled: bool
```

## 5. LLM 服务层

### 5.1 Provider 抽象

```python
class LLMProvider(Protocol):
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str: ...

# 实现（均为同步，在 daemon thread 中调用，与现有 SMTP 发送一致）
class DeepSeekProvider(LLMProvider): ...   # 默认，使用 httpx 同步客户端
class OpenAIProvider(LLMProvider): ...     # OpenAI 兼容接口
class AnthropicProvider(LLMProvider): ...  # Claude
```

> **同步设计说明**：现有 `ForwardTaskService.run()` 在 daemon thread 中同步执行 SMTP 发送。LLM 调用同样以同步方式在该线程中运行，使用 `httpx.Client`（非 async），保持架构一致性。

### 5.2 配置 (`.env`)

```ini
LLM_PROVIDER=deepseek
LLM_API_KEY=sk-xxx
LLM_MODEL=deepseek-chat
LLM_BASE_URL=                    # 可选，自定义 endpoint
LLM_TEMPERATURE=0.8              # 可选
LLM_MAX_TOKENS=500               # 可选
```

### 5.3 生成管线

1. **组装 prompt**：`stage.system_prompt` + `stage.user_prompt` + 匹配句约束 + 输出格式指令
2. **调用 LLM**：`provider.generate(system_prompt, user_prompt)`
3. **解析输出**：正则提取 `主题:` 和 `正文:` 部分
4. **验证**：匹配句存在于正文中、长度合规
5. **修复**：匹配句缺失则追加到末尾；格式异常则整体作为正文，用 `stage_name` 作主题

### 5.4 Prompt 中的匹配句约束

在 user_prompt 末尾自动追加：

```
---
重要：你必须在邮件正文中自然地包含以下这句话（一字不改）：
"{match_phrase}"
这句话要自然融入上下文，不要突兀。

输出格式：
主题: <邮件主题>
正文: <邮件正文>
```

### 5.5 错误处理

| 场景 | 处理 |
|------|------|
| LLM API 超时/失败 | 重试 1 次，仍失败 → item 标记 `generate_failed` |
| 匹配句未出现在生成内容中 | 在正文末尾追加匹配句 |
| 输出格式异常 | 整个输出作为正文，`stage_name` 作主题 |
| 内容过长 | 截断到 `constraints.max_length` |
| API key 未配置 | 启动时检查，缺失则禁用场景功能并告警 |

## 6. 匹配句系统

### 6.1 生成方式

系统预先生成唯一自然句子，而非由 LLM 生成（确保可控性）。

**句模板示例**：

```
交友场景:
  - "上次{activity}已经是{time_expr}的事了"
  - "我记得你之前说过喜欢{interest}，最近还在{verb}吗"
  - "那天{location}的事你还记得吗"
  - "{time_expr}那会儿我们还聊过{topic}"

生活场景:
  - "这个{day_expr}我突然想起来这件事"
  - "{season}到了，想起之前一起{activity}的时候"
  - "之前{location}那家{place_type}你还记得吗"
```

**变量池示例**：

```json
{
  "activity": ["爬山", "吃火锅", "看电影", "逛街", "打球", "聚餐", ...],
  "time_expr": ["去年夏天", "前年冬天", "上个月", "年初的时候", ...],
  "interest": ["摄影", "跑步", "做饭", "弹吉他", ...],
  "location": ["那个公园", "老城区", "学校旁边", ...],
  "season": ["春天", "夏天", "入秋", "快过年", ...]
}
```

### 6.2 唯一性保证

```python
def generate_match_phrase(category: str, existing_phrases: set[str]) -> str:
    for _ in range(100):
        template = random.choice(get_templates_by_category(category))
        phrase = fill_template(template)
        if phrase not in existing_phrases:
            return phrase
    raise RuntimeError("无法生成唯一匹配句")
```

变量池组合数（活动 20 × 时间 15 × 地点 20 × 模板 10+）远超并发发送量。

### 6.3 匹配检测

```python
def find_matching_item(email_body: str, pending_items: list[CheckItem]) -> CheckItem | None:
    for item in pending_items:
        if item.match_phrase and fuzzy_match(item.match_phrase, email_body):
            return item
    return None

def fuzzy_match(phrase: str, body: str) -> bool:
    if phrase in body:
        return True
    normalized_phrase = re.sub(r'\s+', '', phrase)
    normalized_body = re.sub(r'\s+', '', body)
    return normalized_phrase in normalized_body
```

### 6.4 Header 辅助匹配

保留 `X-Forward-Check-Hash` header，值为匹配句的 MD5 前 12 位，作为快速匹配通道。匹配优先级：

1. Header hash 匹配（快速）
2. 正文匹配句搜索（兜底）

## 7. 场景选择与进阶逻辑

### 7.1 为目标邮箱选择下一封

```
查询 forward_account_progress WHERE target_email = ?
    │
    ├─ 有未完成的场景 → 选它，用 current_stage
    ├─ 全部已完成 → 重置最早完成的场景，继续（见下方说明）
    └─ 从未发送 → 选 sort_order 最小的启用场景，stage 1
```

**场景重置规则**：当所有场景均已完成时，按 `forward_account_progress.updated_at` 升序排列（即最久之前完成的排前面），重置第一个场景的 `completed=0, current_stage=1`。由于 LLM 每次生成不同内容，即使重走相同场景+阶段，邮件内容也不会重复。

### 7.2 Run 级别模式

| 模式 | 说明 |
|------|------|
| `auto` (默认) | 每个目标邮箱按各自进度自动选场景+阶段 |
| `scenario_fixed` | 指定场景 slug，阶段按各自进度 |
| `scenario_stage_fixed` | 指定场景+阶段，所有目标相同（测试用） |

### 7.3 进度推进

- 只有 SMTP 发送成功才推进阶段
- `stage < max_stage` → `current_stage += 1`
- `stage >= max_stage` → `completed = True`
- 场景全部完成 → 下次自动选新场景或重置最早完成的

## 8. 初始场景内容

| 分类 | slug | 描述 | 阶段 |
|------|------|------|------|
| 交友 | `老朋友` | 多年不联系的老朋友 | 打招呼 → 聊近况 → 约见面 |
| 交友 | `网友` | 网上认识的朋友 | 初次聊天 → 分享趣事 → 约线下 |
| 交友 | `同事` | 前同事联络 | 问候 → 聊工作变动 → 推荐机会 |
| 交友 | `同学` | 老同学联系 | 怀旧 → 聊现状 → 约聚会 |
| 生活 | `旅行分享` | 分享旅行见闻 | 出发通知 → 途中见闻 → 回来总结 |
| 生活 | `兴趣交流` | 共同爱好交流 | 推荐 → 讨论 → 约一起 |

每个场景的详细 prompt 在实施阶段编写，作为种子数据写入 migration。

## 9. UI 变更

### 9.1 场景管理页 (`/forwarding/scenarios`)

替换原有的 `/forwarding/templates`：

- 按分类分组展示所有场景
- 每个场景显示阶段列表、启用状态、统计数据
- 支持新建、编辑、启用/禁用、删除

### 9.2 场景编辑页

- 编辑场景元数据（名称、分类、描述）
- 管理阶段（新增、编辑、删除、排序）
- 每个阶段编辑 `system_prompt`、`user_prompt`、`constraints`
- **预览生成**按钮：调用 LLM 生成样例邮件，显示在弹窗中

### 9.3 任务创建对话框

模板选择区域替换为：

```
发送模式:
  ○ 自动进阶 — 根据每个账号的进度自动选择场景和阶段
  ○ 指定场景 [下拉选择] — 所有目标用同一场景，阶段按各自进度
  ○ 指定场景+阶段 [下拉×2] — 测试用
```

### 9.4 统计增强

在场景管理页底部展示按场景×阶段维度的统计：发送次数、转发成功率、平均延迟。

### 9.5 导航变更

`_nav.html` 中 `模板管理` → `场景管理`，指向 `/forwarding/scenarios`。

## 10. 迁移策略

| 组件 | 处理 |
|------|------|
| `forward_mail_templates` 表 | 保留（历史数据），不再写入 |
| `default_templates()` 函数 | 删除 |
| `MailTemplate` / `MailTemplateRecord` | 删除 |
| `MailTemplateRepository` CRUD | 删除写入方法，保留只读 |
| `render_template()` | 重写为 LLM 生成管线 |
| `template_mode` 值 | `rotate/random/manual` → `auto/scenario_fixed/scenario_stage_fixed` |
| `check_token` 字段 | 停止写入，`match_phrase` 取代 |
| 模板 UI 路由 | `/forwarding/templates` → `/forwarding/scenarios` |
| `forward_check_items.template_id` | 停止写入，历史值保留 |
| 快照字段 (`message_subject`, `message_body`) | 继续使用 |

### 10.1 向后兼容：旧 check_token 匹配

迁移部署后，可能仍有 `waiting` 状态的旧 items 使用 `check_token`（无 `match_phrase`）。匹配检测需要双路径兼容：

```python
def find_matching_item(email, pending_items):
    # 路径 1：新系统 — 匹配句搜索
    for item in pending_items:
        if item.match_phrase and fuzzy_match(item.match_phrase, email.body):
            return item
    
    # 路径 2：旧系统兼容 — token 提取（仅处理无 match_phrase 的旧 items）
    token = extract_token_from_email(email)
    if token:
        for item in pending_items:
            if not item.match_phrase and item.check_token == token:
                return item
    
    return None
```

旧 items 消化完毕（全部超时或匹配成功）后，路径 2 自然不再命中，无需手动移除。

## 11. 文件影响清单

| 文件/模块 | 变更类型 | 说明 |
|-----------|---------|------|
| `forwarding.py` | 重写 | `MailTemplate` → `Scenario/Stage`，生成管线 |
| `forward_service.py` | 改造 | 场景选择 + 匹配句 + LLM 调用 |
| `forward_repository.py` | 改造 | 场景 CRUD + 进度追踪 + 匹配句 |
| `routes/system.py` | 改造 | 场景管理路由 |
| `config.py` | 新增配置 | LLM 相关配置项 |
| `llm_provider.py` | **新增** | LLM Provider 抽象层 |
| `migrations/0011_scenario_templates.sql` | **新增** | Schema + 种子数据 |
| `templates/forwarding_scenarios.html` | **新增** | 场景管理页 |
| `templates/forwarding_scenario_edit.html` | **新增** | 场景编辑页 |
| `templates/_forwarding_task_dialog.html` | 改造 | 场景模式选择 |
| `templates/_nav.html` | 改造 | 导航链接 |
| `.env.example` | 新增配置 | LLM 配置示例 |
| `tests/dashboard/test_forwarding.py` | 改造 | 场景模型测试 |
| `tests/dashboard/test_forward_service.py` | 改造 | LLM 生成 + 匹配测试 |
| `tests/dashboard/test_forward_repository.py` | 改造 | 场景 CRUD 测试 |

## 12. 测试策略

- LLM 调用使用 stub/fake provider，返回预设内容，不调用真实 API
- 匹配句生成和唯一性检查的单元测试
- 场景进阶逻辑的单元测试（自动选择、阶段推进、场景轮换）
- 端到端流水线测试（生成 → 快照 → 匹配）
- UI 路由的集成测试
