# ai-refactor

通过 **Cursor Agent CLI** 批量重构 `Runner/src/Core` 下 `ko_` 方法的工具包（`-p` 指定目标 iOS 工程，skill 自包含在本目录）。

目标：在**保持逻辑等价**的前提下，让每个 `ko_` 方法的控制流 / CFG 显著不同，便于后续 KoAst 等变换产生二进制差异。规则与套路见本目录 `skill/`。

---

## 是什么

| 组件 | 说明 |
|------|------|
| `run.py` | 流水线入口：登录检查 → 并行派 agent 改文件（每文件重构后**立即**跑合并审查门禁） → KoAst 门禁 → 统一 xcodebuild → 修编译 → 整体复审 |
| `skill_validate.py` | 阶段 1.1 审查的脚本判据：ko_set 键、关键静态字符串语料、形态/横向配额（允许合并/重命名 `ko_*`） |
| `koast_validate.py` | 阶段 1.5：script-micro-refactor 友好形态检查 |
| `config.json` | 要改哪些 Swift 文件、并行 batch、xcodebuild 参数等 |
| `skill/` | 完整重构规范（`SKILL.md` 索引；**规划**见 `strategy-catalog.md`） |
| `logs/` | 每次 agent / build 日志（已 gitignore） |

**允许**合并/重命名 `ko_*`；**`ko_set` 键**不变；字符串**运行时结果**与基线一致（源码写法可变）；**禁止** `\(...)` 插值、元组返回等（见 `skill/koast-friendly.md`）。

默认处理 10 个 Core 文件，跳过 `KoClasses.swift`、`KoDelegates.swift`。

---

## 环境要求

- macOS，已安装 Xcode、`pod`
- [Cursor Agent CLI](https://cursor.com)（命令行 `agent` 在 PATH 中）
- Python 3.9+
- 在** git 仓库根**或子目录执行均可

首次使用若未登录，脚本会执行 `agent login`。

---

## 快速开始

`-p` 指定 **iOS 工程根目录**（含 `Runner/`），skill 始终在本工具目录，无需复制到目标工程：

```bash
# SafeKit 本仓库
python3 ai-refactor/run.py -p ./

# 其它工程（指定 -p 与 -m）
python3 /Users/apple/Work/SafeKit-Swift/ai-refactor/run.py \
  -p /Users/apple/Work/CodeBase-Web-Eva-Swift/ios \
  -m /Users/apple/Work/CodeBase-Web-Eva-Swift/ios/script-micro-refactor

# 1. 预览将执行的步骤（不建分支、不改代码）
python3 ai-refactor/run.py -p /path/to/ios/ -m /path/to/script-micro-refactor --dry-run

# 2. 正式跑全流程（transform 产物自动还原，仅保留 -p 内标准化改动）
python3 ai-refactor/run.py -p /path/to/ios/ -m /path/to/script-micro-refactor
```

跑完后查看日志（按工程名分目录）：

```bash
ls ai-refactor/logs/
```

---

## 流水线阶段

与 `skill/SKILL.md` 模式 B 一致：

```
0. agent login（未登录时）
1. 在当前分支上直接重构；按 `batch_size` 自动分组并行跑 agent，每文件单独重构
   └─ **阶段 1.1 合并审查门禁**：每个文件重构成功后**立即**执行（重构→审查耦合，不等其余文件）
      = 多样性 + 逻辑等价 + SKILL 合规三合一（skill_validate 自动修复 → agent 一趟定向修+核验）
2. **阶段 1.5** KoAst 标准化门禁（全部文件审查后统一跑；koast_validate → **自动修复** → agent → 下一步）
3. 全部完成后统一 xcodebuild 一次
4. 有编译 error → 按文件再派 agent 修 → 再 build（循环，默认最多 8 轮）
5. 协调者 agent 做整体复审（**脚本硬门禁**，不派 agent）

**不含** script-micro-refactor seed 验证；需单独跑 `--regroup-gate-only`。
```

阶段 2 各 subagent **不会**单独 xcodebuild。**阶段 1.5** 由 `koast_validate.py` 检查 script-micro-refactor 友好形态，不修改 `script-micro-refactor` 本身。

**唯一入口**：`python3 ai-refactor/run.py -p …`（含 KoAst 标准化；**不含** seed 验证）

**可选**：`python3 ai-refactor/run.py -p … -m … --regroup-gate-only` 单独跑 seed 验证。

---

## 常用参数

| 参数 | 说明 |
|------|------|
| `-p`, `--project-root DIR` | **iOS 工程根目录**（含 `Runner/`）；也可用环境变量 `KO_AST_PROJECT_ROOT` |
| `-m`, `--micro-refactor-dir DIR` | **script-micro-refactor** 路径（含 `scripts/transform-all.py`） |
| `--dry-run` | 只打印命令与 batch 计划，不写盘、不调 agent |
| `--parallel N` | 每个 batch 内最大并行 agent 数（默认见 config，4） |
| `--only-file KoXxx.swift` | 只重构指定文件，可重复指定 |
| `--skip-build` | 只跑 refactor agent，跳过 xcodebuild |
| `--skip-review-gate` | 跳过阶段 1.1 合并审查门禁（多样性 / 逻辑等价 / SKILL 合规） |
| `--review-max-rounds N` | 审查 agent **最大**轮次（默认 **6**；0 违规 1 轮即过，有违规至多 N 轮） |
| `--review-no-fix` | 审查门禁只检查不派 agent 回改 |
| `--stop-after-review` | 审查门禁通过后立即退出（跳过 KoAst / 编译 / 复审） |
| `--skip-supervision-gate` / `--skip-refactor-check-gate` / `--skip-skill-gate` 等 | 旧 1.1/1.2/1.3 参数，保留为兼容别名（三者同给 → 等价 `--skip-review-gate`） |
| `--skip-koast-gate` | 跳过阶段 1.5 KoAst 标准化门禁 |
| `--koast-max-rounds N` | KoAst 标准化 fix 最大轮次（默认 3） |
| `--koast-no-fix` | KoAst 门禁只检查不修复 |
| `--regroup-gate-only` | **可选**：单独跑 script-micro-refactor seed 验证（非默认） |
| `--skip-regroup-gate` | 已废弃（默认即跳过 seed 验证） |
| `-s`, `--seed-count N` | 重组门禁 seed **数量**（默认 `config.regroup_gate.seed_count`=20） |
| `--gate-start-from SEED` | 门禁从指定 seed 继续 |
| `--gate-seeds S1,S2,...` | 显式 seed 列表（覆盖 `-s` / config） |
| `--gate-no-fix` | 门禁 build 失败不自动修复 |
| `--gate-fix-micro` | 门禁失败改 **`-m` KoAst**；须 **充分 `swift test`** + 多 seed（见 `skill/micro-refactor-fix.md`） |
| `--no-commit` | 不自动 git commit（默认 transform 前会 commit 标准化基线） |
| `--skip-login` | 不自动 login（未登录则失败） |
| `--config PATH` | 使用其他配置文件 |

注意：在当前分支上直接重构，不自动创建分支。

示例：

```bash
# 只改一个文件试跑
python3 ai-refactor/run.py -p /path/to/ios/ --only-file KoData.swift --dry-run
```

---

## 配置

编辑 `config.json` 即可调整，无需改 Python：

- **重构文件** — 扫描 `core_dir` 下**全部 `*.swift`**，仅排除 `skip_files`（如 `KoClasses.swift`、`KoDelegates.swift`）；**不写文件名单**
- `batch_size` — 并行 batch 每组文件数（默认 5；组内并行、组间串行）
- `skip_files` — 不参与重构的 Core 文件
- `core_dir` / `skill_dir` — 相对仓库根的路径
- `max_build_fix_rounds` — 编译修复最大轮次

列出当前重构文件：`python3 scripts/list-refactor-files.py --git-root /path/to/repo`

---

## 迁移到其他分支（如 base）

整个 `ios/ai-refactor/` 自包含 skill，**只复制这一个目录**即可。

```bash
git checkout <base-branch>
git checkout <refactor-branch> -- ios/ai-refactor

python3 ios/ai-refactor/run.py --dry-run
python3 ios/ai-refactor/run.py
```

更多场景见 [MIGRATE.md](MIGRATE.md)。**无需** `.cursor/` 目录，skill 已在 `ios/ai-refactor/skill/` 内。

---

## 目录结构

```
ios/ai-refactor/
├── README.md          # 本文件
├── MIGRATE.md         # 迁到 base 分支说明
├── run.py             # 唯一入口（重构 + 重组门禁）
├── run-regroup-gate.py # 已废弃，转发到 run.py --regroup-gate-only
├── config.json        # 配置
├── skill/             # 重构规范（SKILL.md 为索引）
│   ├── SKILL.md
│   ├── strategy-catalog.md   # A×B×C combo 规划主入口
│   ├── refactor-strategies.md / refactor-requirements.md
│   ├── refactor-review.md
│   ├── method-planning.md / patterns.md
│   ├── horizontal-diversity.md
│   └── koast-friendly.md / micro-refactor-fix.md
└── logs/              # 运行输出（gitignore）
```

---

## 与 KoAst 的关系

本工具做 **手工 CFG 多样性重构**；之后由 `run.py` 阶段 5 调用 **`-m` script-micro-refactor**（`-p` 工程内不再保留工具链副本）。重构时请遵守 `skill/koast-friendly.md`。

### 流程要点

1. 阶段 1–3：refactor → KoAst 门禁 → **提交①** → 基线 xcodebuild 修编译 → **提交②**  
2. 阶段 5：`-m` transform 验证；失败先 restore，-p 标准化 → **提交③**（每次有改动）  
3. 收尾 `git restore HEAD`，删除 `KoR*`

### 提交后：单独补跑门禁

若已 commit、只需补跑门禁：

```bash
python3 ai-refactor/run.py -p /path/to/ios/ -m /path/to/script-micro-refactor --regroup-gate-only
python3 ai-refactor/run.py ... --regroup-gate-only -s 5 --gate-start-from <SEED>
```

`--regroup-gate-only` 会先提交未 commit 的 `-p` 改动（可用 `--no-commit` 跳过）。
