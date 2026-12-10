# Plan Runner 使用文档

`scripts/plan_runner.py` 是一个独立的编排器：把一队人工编写的 plan 文件依次交给 Claude Code 无人值守执行，带飞书播报和自动恢复（重试、断点续跑、上下文接力）。它与本仓库的图片生成代码完全解耦，只依赖标准库和本地的 `claude` CLI。

适用场景：你把一份需求/设计拆成若干步骤，希望机器一步步自动做完，做完一步播报一步，中途失败能自动重试、能从断点接着跑。

---

## 一、核心概念

- **Plan 文件**：一个 `plans/NN-slug.md`，描述「做一件事」。`NN` 是两位零填充序号（决定执行顺序），`slug` 是短名。下划线开头的文件（如 `_TEMPLATE.md`、`_RULES.md`）不是 plan，会被忽略。
- **执行单元**：每个 plan 的正文通过 stdin 喂给一次 `claude -p`（无头模式，`--permission-mode bypassPermissions`），输出全程写进日志。
- **完成判定（双重）**：`claude` 退出码为 `0` **并且** 输出里出现 `===PLAN_DONE===` 才算成功。其余一律算失败（包括只打了 `===PLAN_FAILED===`、忘了打标记、退出码非 0）。
- **状态**：所有 plan 的执行状态记录在 `plans/.state.json`，每次状态变化都落盘，支持崩溃后续跑。
- **上下文接力**：执行某个 plan 时，已完成 plan 的「执行摘要」会作为上下文一并传入，让后面的步骤知道前面做了什么。

---

## 二、快速开始

### 1. 准备 plan 文件

复制模板，按需填写：

```bash
mkdir -p plans
cp plans/_TEMPLATE.md plans/01-第一步.md
```

每个 plan 必须包含 frontmatter 和四个正文段落（标题需逐字一致，注意 `## 背景 / 目标` 的 `/` 两侧有空格）：

```markdown
---
id: 01-第一步
title: 一句话描述这个 plan 做什么
depends_on: []
max_retries: 3
---

## 背景 / 目标
为什么做这件事，一两句说清动机和目标。

## 具体改动点
- 改 path/to/file.py：……
- 新增 path/to/new.py：……

## 验收标准
- `.venv/bin/python -m pytest tests/test_xxx.py` 全绿
- 运行 xxx 能看到 ……

## 执行摘要
（由 Claude 在执行完成后回写，初始留空）
```

frontmatter 字段：

| 字段 | 必填 | 说明 |
|------|------|------|
| `id` | 是 | plan 唯一标识，约定与文件名 `NN-slug` 一致 |
| `title` | 是 | 一句话标题，用于播报 |
| `depends_on` | 是 | 依赖的 plan id 列表，无依赖写 `[]` |
| `max_retries` | 否 | 失败重试次数，默认 `3` |

### 2. 校验结构

```bash
python scripts/plan_runner.py lint
```

`lint` 检查每个 plan：`id`/`title` 非空、`depends_on` 是列表、四个必需段落齐全、依赖指向的 plan 真实存在。全部合规返回 `0`，否则打印每条错误并返回 `2`。

### 3. 启动执行

```bash
python scripts/plan_runner.py run
```

编排器会按序号顺序、在依赖满足的前提下逐个执行 plan，做完一个播报一个。

### 4. 随时查看进度

```bash
python scripts/plan_runner.py status
```

打印每个 plan 的序号、id、状态、已重试次数。

---

## 三、命令参考

所有子命令都接受 `--plans-dir`（默认 `plans`），可指向其它目录。

| 命令 | 作用 | 退出码 |
|------|------|--------|
| `run` | 执行整条流水线 | `0` 全部完成；`1` 某 plan 重试耗尽、流水线暂停；`2` lint 不通过 |
| `lint` | 只做结构校验，不执行 | `0` 合规；`2` 有错误 |
| `status` | 打印当前状态表 | `0` |

示例：

```bash
python scripts/plan_runner.py run    --plans-dir plans
python scripts/plan_runner.py lint   --plans-dir plans
python scripts/plan_runner.py status --plans-dir plans
```

---

## 四、执行流程详解

`run` 的主循环逻辑：

1. 发现并 lint 所有 plan。有错误则打印并返回 `2`，不执行任何 plan。
2. 加载状态。启动时把任何残留的 `running` 重置为 `pending`（崩溃恢复）。
3. 选取下一个可执行 plan：按序号顺序，第一个状态为 `pending` 或 `failed`、且全部 `depends_on` 已 `done` 的 plan。选不出来则结束。
4. 标记 `running`、记开始时间、落盘，播报 ▶️ 开始。
5. 用「plan 正文 + 已完成 plan 摘要 + 标记契约」拼成 prompt，交给 `claude -p`，输出写入 `plans/logs/NN-slug.<时间戳>.log`。
6. 判定结果：
   - **成功**：把 Claude 输出（去掉标记行）回写进该 plan 的 `## 执行摘要`，标记 `done`，播报 ✅，继续下一个。
   - **失败**：`attempts +1`，记录 `last_error`/`last_log`。
7. 重试：若 `attempts <= max_retries`，播报 ⚠️，按退避序列 **5s → 30s → 120s**（超出则固定 120s）等待后重试同一个 plan。
8. 耗尽：重试仍失败则标记 `failed`，播报 ❌，**整条流水线暂停并返回 `1`**（不跳过去做后面的 plan）。
9. 全部完成：播报 🎉 并返回 `0`。

### 断点续跑

状态全程落盘，随时可以中断。再次 `run` 时：

- 已 `done` 的 plan 直接跳过；
- 上次 `running` 中途被打断的，重置为 `pending` 重新执行；
- `failed` 的 plan 会被重新选中再试（修好原因后直接重跑即可）。

---

## 五、飞书通知（可选）

编排器在「开始 / 完成 / 重试 / 失败 / 全部完成」时向飞书群机器人推送文本消息。

配置方式（二选一，环境变量优先）：

```bash
# 方式一：环境变量
export FEISHU_WEBHOOK_URL="https://open.feishu.cn/open-apis/bot/v2/hook/xxxxxxxx"

# 方式二：写进项目根目录 .env
echo 'FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/xxxxxxxx' >> .env
```

- 在飞书群里添加「自定义机器人」即可拿到 webhook 地址。
- **不配置也能正常运行**，只是不发通知。
- 通知发送失败是旁路：只打印日志，绝不中断主流程。
- webhook 地址从环境/`.env` 读取，不硬编码、不入库（`.env` 已被 git 忽略）。

消息类型一览：

| 图标 | 时机 |
|------|------|
| ▶️ | 某 plan 开始执行 |
| ✅ | 某 plan 完成（含用时） |
| ⚠️ | 某 plan 第 N 次失败，即将重试 |
| ❌ | 重试耗尽，流水线暂停（含错误与日志路径） |
| 🎉 | 全部 plan 完成 |

---

## 六、用 /split-plans 技能拆分需求

如果你有一份 design/需求文档，可以让 Claude 帮你拆成 runner 能吃的 plan 文件。在 Claude Code 里说「拆成 runner plan」或 `/split-plans` 即可触发该技能，它会：

1. 先读 `plans/_RULES.md` 和 `plans/_TEMPLATE.md`；
2. **口头列出**准备拆成哪几个 plan、各自目标、依赖关系，等你确认粒度和顺序（确认前不落盘）；
3. 确认后按模板写成 `plans/NN-slug.md`，逐条对照 `_RULES.md` 自检，并跑 `lint` 确认结构合规。

拆分时的硬性规则见 `plans/_RULES.md`，核心是：每个 plan 可独立执行、一次会话能做完、验收标准可被 Claude 自检。

---

## 七、目录与产物

```
scripts/
  plan_runner.py        # 编排器（纯标准库）
plans/
  _TEMPLATE.md          # plan 模板（下划线开头，不被执行）
  _RULES.md             # 拆分规则自检清单
  NN-slug.md            # 你的 plan 文件
  .state.json           # 运行状态（git 忽略，自动生成）
  logs/                 # 每次执行的完整日志（git 忽略，自动生成）
.claude/skills/split-plans/SKILL.md   # /split-plans 技能定义
```

`plans/.state.json` 和 `plans/logs/` 都已在 `.gitignore` 中，是运行时产物，不入库。

---

## 八、常见问题

**Q：plan 一直判定失败，但我看 Claude 明明做完了？**
A：成功要求退出码 `0` **且** 输出末尾单独一行有 `===PLAN_DONE===`。检查日志 `plans/logs/` 里是否真有这一行。prompt 里已自动附带标记契约，若 Claude 没遵守，多半是验收没通过或它主动打了 `===PLAN_FAILED===`。

**Q：流水线在某步停了（返回 1），怎么继续？**
A：先看 `status` 找到 `failed` 的 plan 和它的 `last_log`，定位原因。修好后直接再跑 `run`，`failed` 的 plan 会被重新选中重试，已完成的会跳过。

**Q：能并行执行多个 plan 吗？**
A：不能。设计上严格串行，按序号顺序逐个执行，前一个失败会暂停整条流水线，避免在错误状态上累积。

**Q：依赖关系怎么写？**
A：在后续 plan 的 `depends_on` 里列出它依赖的 plan id。只有依赖全部 `done`，该 plan 才会被选中执行。

**Q：要不要 `.venv`？**
A：编排器本身只用标准库，`python scripts/plan_runner.py` 即可。但 plan 的验收标准里如果跑 pytest，按项目约定应是 `.venv/bin/python -m pytest`（在仓库根目录运行）。
```
