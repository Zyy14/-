# Plan Runner：需求拆解 → Claude Code 顺序自动执行 → 飞书播报 设计文档

日期：2026-06-18
状态：待审阅

## 1. 背景与目标

当前项目积累了大量待开发需求。希望有一个独立的编排脚本，把「人机协作拆解出的一批可执行 plan」交给 Claude Code（headless）逐个自动执行：一个 plan 完成后自动接下一个，直到全部完成；每个 plan 的开始 / 完成 / 异常都通过飞书通知；出现异常时能自动恢复（重试、断点续跑、带上下文恢复）。

本脚本是纯编排层，与项目的图像生成业务**零耦合**。

### 非目标（YAGNI）

- 不做并行执行（plan 顺序跑，逻辑简单、便于恢复）。
- 不做 Web UI / 守护进程（命令行单次运行，可被外部 cron / 手动重跑）。
- 脚本本身**不负责拆解需求**——拆解由对话中的人机协作 + 项目 skill 完成。

## 2. 总体架构

三个核心部件 + 一条调用链。

### 调用链

```
你给需求
  → /superpowers:brainstorming      出 design 文档
  → /split-plans  (项目本地 skill)   按模板把 design 切成 plans/NN-slug.md + 自检
  → python scripts/plan_runner.py run  顺序执行 + 飞书播报 + 重试/断点续跑
```

### 核心部件

1. **Plan 仓库**（`plans/` 目录）——每个 plan 一个 markdown 文件 `NN-slug.md`，序号 `NN` 决定执行顺序。
2. **状态机**（`plans/.state.json`）——记录每个 plan 的状态、重试次数、时间、日志路径、最后错误。断点续跑与上下文恢复的唯一依据。
3. **执行器 + 通知器**（`scripts/plan_runner.py`）——选取 → 构造 prompt → headless 执行 → 判定 → 重试/续跑 → 飞书播报。

## 3. Plan 文件格式

每个 plan 是 `plans/NN-slug.md`，序号 `NN`（两位，01/02/…）决定执行顺序。

```markdown
---
id: 02-add-feishu-notifier
title: 实现飞书 webhook 通知模块
depends_on: [01-scaffold]      # 前置 plan 的 id 列表，可为空 []
max_retries: 3                 # 覆盖全局默认，可省
---

## 背景 / 目标
（为什么做这件事，一两句）

## 具体改动点
- 改 scripts/xxx.py：……
- 新增 ……

## 验收标准
- `.venv/bin/python -m pytest tests/test_xxx.py` 全绿
- 运行 xxx 能看到 ……

## 执行摘要
（由 Claude 回写，初始留空）
```

### 拆分规则（硬约束，写进 `plans/_RULES.md`）

粒度规则：

- **可独立执行**：除 `depends_on` 声明的前置外，不依赖其它未完成 plan 的中间状态。
- **单次会话可完成**：估算一次 Claude 会话能做完，过大则继续拆。
- **顺序依赖用序号 + `depends_on` 表达**：后面的可依赖前面已完成的产物。

结构规则：

- 头部 YAML frontmatter 字段齐全（`id` / `title` / `depends_on`，`max_retries` 可选）。
- 正文必须含三段：**背景 / 目标**、**具体改动点**、**验收标准**。
- 验收标准必须**可被 Claude 自检**（有明确的测试命令或可观察输出）。
- 末尾保留 **执行摘要** 空段，供 Claude 回写。

## 4. 成功 / 失败判定

`claude -p` 退出码为 0 不代表任务真做对了，因此采用**双重判定**：

1. **退出码**：非 0 直接判失败。
2. **完成标记契约**：喂给 Claude 的 prompt 末尾追加约定指令——「全部完成且按验收标准自检通过后，在回写执行摘要的最后单独输出一行 `===PLAN_DONE===`；若未完成或验收不通过，输出一行 `===PLAN_FAILED===` 并说明原因」。脚本扫描 Claude 的 stdout 查找该标记。
3. 退出码 0 **且** 命中 `===PLAN_DONE===` → 成功；其余情况 → 失败，进入重试。

这样 plan 的验收标准会真正被 Claude 拿来自检，而非空走一遍。

## 5. 执行与恢复流程

主循环 `scripts/plan_runner.py run`：

1. **加载**：扫 `plans/*.md`（忽略下划线开头的 `_TEMPLATE.md` / `_RULES.md`），跑 lint，读 `.state.json`（不存在则初始化，全部 `pending`）。
2. **lint 校验**：每个 plan 检查 frontmatter 字段齐全、三段标题都在、`depends_on` 指向的 plan 真实存在。任一不过 → 报错退出，不执行（结构性错误早暴露）。粒度合理性不在 lint 范围，靠拆分流程人工保障。
3. **选取**：按序号取第一个状态为 `pending` 或 `failed`、且 `depends_on` 全部 `done` 的 plan。
4. **构造 prompt**：plan 正文 + 已完成 plan 的「执行摘要」拼成上下文 + 末尾追加完成标记契约。
5. **执行**：`claude -p` headless 运行，stdout/stderr 全量写 `plans/logs/NN-slug.<时间戳>.log`。
6. **判定**：按第 4 节规则判 `done` 或失败。`done` 时把 Claude 输出中的执行摘要回写进 plan 文件的「执行摘要」段。
7. **失败重试**：同一 plan 退避重试（5s / 30s / 120s …），最多 `max_retries`（默认 3）次。
8. **耗尽处理**：重试耗尽仍失败 → 标 `failed`，**停止整条流水线**，发飞书告警等人介入（用户未选择「跳过失败继续后续」）。
9. **断点续跑**：每步实时落 `.state.json`。脚本被中断后重跑时，`running` 视为未完成、回退为待跑；`done` 跳过；从断点继续。
10. 全部 `done` → 发完成汇总，退出 0。

### 状态文件 `.state.json` 字段（每个 plan）

- `status`：`pending` / `running` / `done` / `failed`
- `attempts`：已尝试次数
- `started_at` / `finished_at`：ISO 时间戳
- `last_log`：最近一次日志文件路径
- `last_error`：最近一次失败的错误摘要（末尾若干行）

## 6. 飞书通知

通过群机器人 **自定义 Webhook** 发送（零凭证）。`FEISHU_WEBHOOK_URL` 放 `.env`，不写死、不进 git。

四类消息：

- **开始**：`▶️ [Plan 02/08] 实现飞书通知模块 开始执行`
- **完成**：`✅ [Plan 02/08] 完成，用时 3m12s`
- **异常**：`❌ [Plan 02/08] 第 3 次重试仍失败，流水线已暂停。错误：<末尾几行>　日志：<路径>`
- **全部完成**：`🎉 全部 8 个 plan 已完成，总用时 …`

发送失败不应中断主流程（通知是旁路）：网络异常时记日志、继续执行。

## 7. 模板遵循机制：项目本地 skill `/split-plans`

`writing-plans` 产出的是其自有格式，没有 frontmatter / 序号切分 / 完成标记契约，与 runner 要吃的格式不对齐。因此做一个**项目本地 skill `/split-plans`**（`writing-plans` 的项目专用变体），封装第 3 节的拆分规则与模板：

- 输入：brainstorming 产出的 design 文档。
- 行为：按 `_TEMPLATE.md` 把 design 切成一批 `plans/NN-slug.md`，逐条对照 `_RULES.md` 自检，落盘前先口头列出「拆成哪几个 plan、各自一句话目标、依赖关系」给用户过目。
- 产出：可被 `plan_runner.py` 直接执行的 plan 文件集合。

拆分规则落地的三层保障：模板 `_TEMPLATE.md` + 规则 `_RULES.md` + 三步拆分流程（列提纲 → 确认 → 落盘自检）+ 脚本启动 lint。结构规则由模板 + lint 自动保障；粒度规则由拆分流程 + checklist 人工保障。

## 8. 目录结构

```
scripts/
  plan_runner.py          # 编排脚本（run / lint / status 子命令）
plans/
  _TEMPLATE.md            # plan 模板
  _RULES.md               # 拆分规则 checklist
  01-xxx.md               # 实际 plan（人机协作产出）
  02-yyy.md
  .state.json             # 状态机（git 忽略）
  logs/                   # 每次执行的 claude 输出日志（git 忽略）
.claude/skills/split-plans/  # 项目本地 skill（或 commands/）
.env                      # FEISHU_WEBHOOK_URL（不进 git）
```

## 9. 依赖与约束

- Python，复用项目现有 `.venv`。飞书推送用标准库 `urllib`（避免新增依赖）或已有的 `requests`（若项目已装）。
- 依赖本机 `claude` CLI（已确认安装于 `~/.nvm/.../bin/claude`）。
- `.state.json`、`plans/logs/` 加入 `.gitignore`。

## 10. 测试策略

- **lint 校验**：构造合法 / 缺字段 / 依赖错乱的 plan 文件，断言 lint 结果。
- **判定逻辑**：mock claude 的退出码 + stdout（含 / 不含完成标记），断言成功/失败判定。
- **状态机与续跑**：构造中断后的 `.state.json`，断言 `running` 回退、`done` 跳过、从断点继续。
- **飞书通知**：mock webhook，断言四类消息在对应时机被触发，且发送失败不中断主流程。
- 真实 `claude -p` 调用在单测中 mock，不实跑（避免耗时和不确定性）。

