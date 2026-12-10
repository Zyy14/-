---

## name: ko-method-refactor

description: >-
  Refactors ko_ methods with diverse strategies to maximize instruction-level differences.
  Requirements enforced for script-micro-refactor pipeline compatibility.
  Single-class constraint: no new class/struct/enum.

# KoKernel `ko_` 方法重构 · 总览

> 本文是**索引 + 流水线分工 + 规划模板**。  
> **规划选配方** → [strategy-catalog.md](strategy-catalog.md)（A×B×C×D×E×F×G combo）；变换原理/防趋同 → strategies；硬约束/配额 → requirements。

## ⚠️ 唯一目的

最大化**编译后二进制**（CFG / 调用图 / 数据流）与原版的差异。
**不是**为了可读性、代码质量或最佳实践——代码更"丑"但二进制差异大 = 好变换。

**KoAst 写代码时必守**：闭包内（`append` / IIFE / `.map` / 字典闭包等）凡 `ko_*`、`ko_get`、`ko_set` 须 `self.`；方法体顶层直接调用不需要 self（见 [koast-friendly.md](koast-friendly.md) §硬性禁止）。

**Swift 编译必守**（D1/D2/假 guard 高发，**xcodebuild 前脚本也会扫**）：

| 禁止 | 替代 |
|------|------|
| 逃逸队列/路由字典 **直接写 `inout` 形参** | `var xxxDraft` → 闭包改 draft → 末回写 |
| `guard … else { flag=true }` 无 return | else 内 `return`/`throw`，或改 `if let` |
| `(A,B,C) -> T` 当要传 **单个 tuple** | `((A,B,C)) -> T` |
| `pre()` 下一行裸 `{ … }()` | `({ … })()` |
| G1 `handler` 未退出循环 | 闭包内 `done=true`，或 `handler!()` 后兜底 |

细则 → [strategy-catalog.md](strategy-catalog.md) §Swift 编译必守、[refactor-requirements.md](refactor-requirements.md) §四。

---

## 一句话判据：真重构 vs 假重构

**真重构** = 改变了下列之一：分支数量 / 嵌套深度 / 跳转目标 / 调用图（深度·数量·时机）/ 数据结构选择 / 方法边界。

**假重构（禁止）** = 重命名 **baseline 已有**局部变量绑定名（`local_var_rename`）、格式化换行、提取一次性局部变量、`_ = expr` / `let _ = expr` 丢弃结果（`discard_binding`）、无副作用计算岛/常量 opaque predicate（`dead_computation_island`）、新增 `MemoryLayout` 混淆、`guard↔if` 反转、`switch↔if-else` 同构、`while↔for` 同构、固定模式字符串变换、与 baseline 骨架 ≥92% 的近抄（`baseline_method_near_copy`）。

**可观察数据流硬约束**：新增变量、算术、分支、循环或闭包的结果必须进入 baseline 业务返回值、状态写入、调用参数或回调结果；只在局部自循环且删除后业务行为不变的整段代码一票否决。C10 无副作用死分支与 E10 等值指针 probe 已停用。

> 脚本含 `guard↔if` / `switch↔if-chain` 归一化 + trivial 别名内联 + **局部变量绑定名比对**——**仅做这些改动 = 骨架不变或仅换名 = 判 FAIL**。  
> 完整规则 ID 见 [refactor-review.md](refactor-review.md) §四、[refactor-requirements.md](refactor-requirements.md) §五–§六。

### 初稿高发 FAIL（写前 / 落盘前先消）

流水线实测（`ai_0717` / `ai_0724`）：审查轮次主要耗在下列项——**规则已有，漏在执行习惯**。落盘前逐条过：

| 规则 | 写前动作 |
|------|----------|
| `forbidden_family` | 先读文件头 `// forbidden:`（**每文件** 3 族，脚本已写入）；禁用族 **零容忍**，换别的 B/C/D |
| `closure_wrap_quota` | 闭包包裹单调用全文件 **≤2** 个方法；禁 `let f = { self.ko_… }; f()` 堆砌 |
| `combo_locked_mismatch` | 有 1B-select 定稿时，体首 `// combo:` **必须与定稿一致**；审查改实现勿改 combo 字面量 |
| `missing_combo_comment` | **每个** `ko_*`（含 A1–A8 **新拆 helper**）体首行 `// combo: …`；拆完立刻写 |
| `baseline_method_copy` | 禁止只做 guard↔if / switch↔if-chain / 单次别名；须动调用图、数据流或方法边界 |
| `ternary_quota` / 三元禁止族 | 全文件含 ≥2 个 `??`/`? :` 的方法 ≤6；若抽到「三元」禁止族则 **任何** 方法都不得 ≥2 个三元（`?.` / `?()` 不计） |

---

## 每个方法必须变（硬性）


| 方法 | 要求 |
|----|----|
| 同名保留 · ≥4 行 | 体内骨架须与 baseline **不同**（`baseline_method_copy` = 0），且 **≥92% 近抄**（`baseline_method_near_copy`）也 FAIL |
| ≤3 行 | **尽可能不保留原样**：优先文件级删/合/吸收/重分配/从零重写改变调用图位置；仅当变换空间确实为零（如纯 SDK 单行）才例外，且仍计入 `unchanged_method_ratio`（全局须为 0） |
| 被合并删除 | 不再单独存在 → 不要求保留方法体 |


**单类约束**：base 工程只保留一个类，**禁止新增 class/struct/enum/typealias**，禁止方法体内 enum；**禁止 extension/class 外**任何 `func`/`var`（含 D10 槽位）。

---

## 单文件流水线（lean）

```
阶段 1B   逐方法：**1B-select 选型**（有 peer 时，脚本验距离）→ **1B-apply 按定稿 combo 重构** → autofix 闭包 self.
阶段 1.1  每文件统一 scan（skill + KoAst + 骨架横向；**不**查 vs peer 配方撞车）→ 0 违规不派 agent；有违规 → review agent（全量 batch 默认 ≤6 轮）
阶段 3    xcodebuild / compile fix
阶段 4    编译后终检（**逐文件**读该文件头 `// forbidden:`，不派 agent）
```

### batch 多版本 · 失败与收尾

| 状态 | 含义 |
|------|------|
| `done_r{N}` / refactor+compile commit | 代码已落盘到分支 |
| **门禁 0 违规** | 须 `skill_validate` 通过；**不等于**仅有 commit |

**batch 失败后**（`fail_r{N}` / `run.py exit=1`）：

1. **`scripts/fix-failed-gates.py`** — 定向 review → 提交 gate fix → **再 xcodebuild → 再硬门禁**（防修编译回潮）；`batch-multi-version.sh` 默认 `AUTO_GATE_FIX=1` / `IMMEDIATE_GATE_FIX=1`
2. **`scripts/recheck-failed-gates.py`** — **仅复检**，不派 agent；**会 stash 未提交的 Core 改动**（非 discard）

`CONTINUE_ON_FAIL=1` 时 batch 遇门禁失败仍继续下一版，**不会**在单版内无限重试。

**agent 交付**：**只保存 swift 文件**；禁止 stdout 输出分配表/手册/逻辑表/审查报告。合规由统一 `skill_validate.scan_source` 判定。

**关键原则**：**选型期**（1B-select）AI 读 baseline 选 combo，脚本验配方距离；**交付期**只看骨架横向，不为配方距离 fix。

`run.py --batch-r N` 注入横向简报与 combo 禁止列表（prompt 内联）；**不要求** agent 写分配表到 stdout。横向敏感文件见 [horizontal-diversity.md](horizontal-diversity.md) §高风险、`strategy-catalog.md` §高风险文件；**config `method_by_method_files` 内文件在全量 batch 时自动逐方法重构**。

**重构范围**：`core_dir`（默认 `Runner/src/Core`）下**全部 `*.swift`**，仅排除 `skip_files`；batch 按 `batch_size` 自动切分，**config 不写文件名单**。

---

## 文档地图


| 文档 | 用途 | 何时读 |
|----|----|----|
| [refactor-strategies.md](refactor-strategies.md) | **★ 变换原理 + 防趋同 + 架构模式灵感**（理解「为何这样改」） | 重构动手前 |
| [strategy-catalog.md](strategy-catalog.md) | **★ A–G 组合策略目录** + combo 登记（**规划主入口**） | **规划阶段首选** |
| [refactor-requirements.md](refactor-requirements.md) | **硬性约束 + 配额数字**（权威） | 重构动手前 |
| [refactor-review.md](refactor-review.md) | **阶段 1.1 快速审查**（脚本 0 违规即过；有违规只修列表项） | 审查阶段 |
| [horizontal-diversity.md](horizontal-diversity.md) | batch 横向多样性（peer 同名方法互斥、连续同族） | batch 重构 |
| [method-planning.md](method-planning.md) | 长方法拆分参考 | 拆分时 |
| [koast-friendly.md](koast-friendly.md) | KoAst 流水线约束详解 | 卡 KoAst 时 |
| [patterns.md](patterns.md) | 变换族速记 + 字符串硬规则 + 禁止写法（**非规划菜单**） | 卡壳时翻 |
| [post-refactor-tests.md](post-refactor-tests.md) | **可选**重构后修正 XCTest → 跑测 → AI 修复（30min）→ 写 `PostRefactorTestNotes.swift`；`post_refactor_tests.py -p ios` | 重构+xcodebuild 通过后 |


---

## 上下文原则（prompt 效率）

| 任务 | 注入什么 | 不注入什么 |
|------|----------|------------|
| **1B 逐方法** | **1B-select** combo 避让；**1B-apply** 已定 combo + 一行结构族提示 | peer sk hash、全文件方法表、peer 代码、variation 长文 |
| **1A 结构** | lite 阈值（3 行） | variation、横向、方法全表 |
| **整文件重构** | compact 阈值 + **本文件**同名方法的 peer/batch 占用 + **禁用族名 + 一行检测标准** | baseline 方法全表、发明手册、思考视角长文 |
| **审查/修复** | 违规列表 + 一行修法 | 合约、横向、variation |

默认 **compact**；`--verbose-prompt` 恢复完整 variation + 方法全表。细则在 skill 文件，agent **按需**读 `strategy-catalog.md`，禁止 prompt 重复 dump。

---

## 重构工作流（动手前按序）

1. **文件级规划**（最高优先级）：画现有调用图 → 规划全新调用图（拆/合/重分配）。→ strategies §零；文件级边界用 catalog **A9**
2. **形态归类**：读 baseline，给每个 `ko_` 打形态标签（→ method-planning §1）
3. **combo 配方**：读 baseline 形态 → 有 peer 时 **1B-select**：**尽可能选 vs peer 差异大的 combo**（见 catalog §横向 combo 距离）→ 定稿后再改方法体
4. **横向**：peer 配方避让在 **选型期**完成；交付只看骨架 similar。→ horizontal-diversity.md

---

## 规划模板（**人工/文档用**；agent **禁止**把下列表格输出到 stdout）

```markdown
## <FileName> 重构规划

### 方法 Todolist
| 序号 | 方法名 | 行数 | 形态 | combo (A×B×C×D×E×F×G) | 主族 (B/D) | 变换方向 |
|----|------|----|----|---------------------------|------------|----------|
| 1 | ko_xxx | 15 | PIPELINE | A1×B2×C3×D2×E1×F1×G2 | B2/D2 | 非直觉：三段+字典分发 |
| 2 | ko_yyy | 8 | TRIVIAL | A9×B1×C4×D5×E9×F0×G0 | B1/D5 | 文件级合并吸收 |
| 3 | ko_zzz | 3 | TRIVIAL | A9×-×-×-×-×-×- | A9 | 吸收进 ko_router |

### 同形态短方法群（≥3 个时单独一节）
| 方法组 | 形态 | 文件级 A 策略 |
|------|----|-------------|
| ko_a, ko_b, ko_c | TRIVIAL | A9 合并进 ko_dispatch |
```

> **规则**（详见 strategy-catalog §规划硬规则）：每方法 combo ≥4 维非 0、≥2 HIGH；连续两方法 **B 不得相同**；同文件 `(B,D,E)` 三元组最多 1 次；batch 同名方法禁与 peer combo / (B,D) 重复。规划在脑中完成，**禁止**输出到 stdout。

---

## 完成自检（详表见 [refactor-review.md](refactor-review.md) §三/§六 / [requirements §17](refactor-requirements.md)）

- [ ] 所有方法处理完成，逐一核对功能点 / 输入输出 / 副作用，无语义改变
- [ ] 每个 ≥4 行 baseline `ko_` 方法骨架已变（`baseline_method_copy` / `baseline_method_near_copy` / `unchanged_method_ratio` = 0）
- [ ] **baseline 局部变量绑定名未改**（`uuid`/`cb`/`vc` 等须保留；`local_var_rename` = 0）
- [ ] **每个** `ko_*`（含新 helper）已选 combo，≥4 维非 0、≥2 HIGH；**体首行** `// combo: …`；连续方法 B 维不同；未触文件头 `// forbidden:`
- [ ] batch 同名方法与 peer / 本 batch 前序文件 combo / (B,D) 不冲突
- [ ] 形态 A 同族（≥3 个）已做文件级合并/吸收，非逐个 while/sentinel/ko_set 包装
- [ ] 无新增类型 / 方法体内 enum / 字符串插值；闭包内 `ko_*` 带 `self.`
- [ ] D1/D2：`inout` 仅经 `*Draft` 副本；`guard else` 有 return；IIFE 无 trailing 误解析
- [ ] 配额通过（→ requirements §13）

---

## 硬约束速查（完整见 [refactor-requirements.md](refactor-requirements.md)）

最易踩：❌ 新增 class/struct/enum · ❌ 方法体内 enum · ❌ `\(...)` 插值（用 `String(format:)`/`+`）· ❌ 闭包内裸调 `ko_*()`（须 `self.`，方法体内不需要）· ❌ 方法引用数组/动态调用 · ❌ 新增 inout · ❌ **逃逸闭包直接写 inout**（用 `*Draft`）· ❌ **guard else 空 fallthrough** · ❌ 元组返回/参数 · ❌ 新增方法参数 >3 · ❌ 改方法签名 / 异步语义 / `ko_set` 键名顺序。
