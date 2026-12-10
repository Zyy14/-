# 方法级拆分与分配（参考）

> **定位**：决定**要不要拆、在哪拆、拆得够不够格**。
> 变换灵感 → [refactor-strategies.md](refactor-strategies.md)；**combo 配方** → [strategy-catalog.md](strategy-catalog.md)；硬约束/配额 → [refactor-requirements.md](refactor-requirements.md)；KoAst → [koast-friendly.md](koast-friendly.md)。
> 本文**不提供 Pxx/Bxx 模板清单**（已精简，避免"看到 X 就套 Y"的趋同）——拆分手法当场据代码自创。

---

## 1B. 逐方法重构（`--method-by-method` · 推荐单文件 / 横向敏感文件）

文件级结构（§1 + §2）完成后，**按 baseline 出现顺序**逐个方法：

| 步骤 | 动作 |
|------|------|
| 1 | **1B-select** combo 避让 → **1B-apply** 已定 combo + 结构族一行提示 |
| 2 | 只改当前方法；须 vs base **<92%**、vs peer **<0.85**；**闭包内 `ko_*`/`ko_get`/`ko_set` 须 `self.`** |
| 3 | agent 落盘 → **立刻** `fix_closure_missing_self`（脚本，无 AI）→ 下一方法 |
| 4 | 文件末 **统一 scan**（默认；`--method-scan` 可恢复每方法即时核验） |
| 5 | 违规 → 审查 agent 定向修（默认 ≤1 轮），通过再下一文件 |

启用：`METHOD_BY_METHOD=1` 或 `run.py --method-by-method`。

---

## 1. 文件级摸底（第一步）

```bash
git show HEAD:ios/Runner/src/Core/<File>.swift > /tmp/ko-baseline-<File>.swift
rg "func ko_" ios/Runner/src/Core/<File>.swift
```

产出**方法清单表**，给每个方法打**形态标签**：


| 标签 | 特征 | 注意 |
|----|----|----|
| `TRIVIAL` | ≤5 行、无分支 | 体内变换或吸收/合并 |
| `GUARD` | 多级早退 | 查失败路径副作用 |
| `PIPELINE` | 顺序调 3+ 子步骤 | 可表驱动 |
| `DISPATCH` | switch/闭包表分发 | 注意分支覆盖 |
| `ASYNC` | completion/asyncAfter | 保持回调语义 |
| `BUILD` | 增量 dict/数组 | 保持增量构建方式 |
| `BOOTSTRAP` | 顺序 ko_set+注释 | 保注释、保顺序 |
| `SDK_ANCHOR` | ATT/Adjust/FB | **禁止**拆分，见 koast-friendly.md |


---

## 2. 拆 vs 不拆

### 2.0 四种处理路径（按序尝试，能不拆就不拆）


| 优先级 | 路径 | 何时用 | 产出 |
|----|----|----|----|
| **1** | **体内重构** | 逻辑同质、无清晰接缝；或 <15 行 | 不增方法，体内改 CFG/数据流 |
| **2** | **表驱动 / 闭包调度** | 多分支同签名；顺序副作用批；name 分发 | 1 父方法 + 局部闭包表/任务表 |
| **3** | **参数化 / 合并** | 两段 80% 相同、仅 host/key/flag 不同 | **减少**方法数：`ko_run(forHost:)` 替代 A+B |
| **4** | **语义接缝拆方法** | 阶段/双轨/线程/数据形态有硬边界；1–3 拉不开 CFG | 新增 `ko_*`，须过 §2.1 门槛 |


**决策口诀**：能用一个方法 + 表/参数表达 → 不拆；必须拆 → 按**接缝**切，不按"功能名词"切。

> **反模式**：见长方法就拆成 `ko_fetch`/`ko_parse`/`ko_apply` 三个薄转发。若三者无独立分支、可合并为任务表或两段塑形，则不应拆。

### 2.1 什么是「有效拆分」（核心）

拆分目标是**改变模块边界与 CFG 拓扑**，不是把父方法变短。每个子方法须代表一种**可命名的职责**，父方法只做编排。


| 维度 | 有效拆分 | 无效拆分（禁止） |
|----|----|----|
| **切点** | 阶段完成、错误边界、线程切换、数据形态变化、host/vc 切换 | 连续代码中间任意一刀 |
| **子方法体** | ≥8 行，或 ≥2 个真实分支，或含循环/闭包表 | 1–3 行单行调用转发 |
| **CFG** | 子方法内用与父方法**不同族**手法 | 父子同套路、子方法仅 `ko_b()` |
| **数据** | 接收**已准备好的**标量/模型，返回单值或 void | 只为传 `self` 无参转发 |
| **命名** | `ko_webBindInstallObservers` / `ko_postAssembleHeaders` | `ko_webSetupPart1` / `ko_doStep2` |


**语义接缝（优先在这些边界切）**：①阶段 Fetch→Parse→Apply ②结果轨 成功/失败/取消 ③数据形态 String→Data→Dict→Model ④副作用域 只读准备 vs 写 ko_set/UI ⑤线程 主/后台/回调 ⑥宿主 vc/web/host ⑦对称生命周期 Register↔Unregister。

**子方法质量门槛（交付前自检）**：

- 行数 ≥8，**或**含 switch/guard 链 ≥2 级，**或**含 for/while/任务队列
- 主手法与父方法**不同族**；命名为动词+业务对象（禁 Part1/Step2/Helper）
- 删掉它后父方法无法仅用 1 行内联替代（说明确有结构价值）
- **不是** `return ko_other(相同参数)` 的薄转发
- **体首行** `// combo: …`（与父方法 B 维不同）；漏写会整文件 `missing_combo_comment` 炸审查

```swift
// ❌ 按行切块 / 薄壳转发
func ko_setup() { ko_setupHead(); ko_setupTail() }   // 各 8 行无接缝
func ko_loadConfig() { ko_fetchConfig() }            // 纯转发

// ✅ 阶段管道 + 父调度
func ko_loginFlow(...) {
    guard let cfg = ko_loginFetchConfig() else { return }
    let session = ko_loginParseSession(cfg)
    ko_loginApplySession(session, vc: vc)   // Apply ≥8 行，含 UI + ko_set
}
```

### 2.2 结构维度（不只按功能名拆）

「按功能拆」= 按名词切块（Fetch/Parse/Save）。更有效的是按**结构维度**改造，**很多情况不必新增方法**：


| # | 维度 | 做什么 |
|----|----|----|
| S1 | **CFG 拓扑** | 改分支深度/顺序外观，语义不变（扁平 if let → 嵌套 switch） |
| S2 | **数据流** | 拉长中间表示，不改最终结果（单行 return → 三段 let + combine） |
| S3 | **副作用外观** | 写操作顺序不变，调用形状变（连续 ko_set → 任务队列） |
| S4 | **双轨/多轨** | 成功/失败/取消 CFG 分离（或父内两闭包 onOk/onErr，不必每轨成方法） |
| S5 | **时间轴** | 同步段 vs 回调段 vs 主线程交付（仅在线程边界切，回调内联闭包代替每层新方法） |
| S6 | **纯度边界** | 只读变换 vs 突变提交（Shape 纯函数局部 + Commit 一次写；禁 Shape 里 ko_set） |
| S7 | **对称/逆操作** | Register↔Unregister 成对镜像（只拆一侧另一侧裸抄 → ❌） |


### 2.3 拆分决策树（按语义，不按行号）

```
能用体内/表/参数拉开 CFG？ → 是：不拆
否 → 多分支同签名 / 顺序副作用？ → 是：表驱动（仍可不增 ko_*）
   否 → 两段仅 host/key/flag 不同？ → 是：参数化合并（净减方法）
      否 → 拆方法：
           SDK_ANCHOR？ → 是：禁 void 子方法，体内改
           成功/失败/取消多轨？ → 按结果轨拆（S4）
           数据形态变化？ → 按形态接缝拆（S6）
           嵌套回调 ≥2 层？ → 先回调内联；仍复杂按线程接缝拆（S5）
           大 switch 单 case 过重？ → 仅提该 case 体，switch 留父方法
           否则按阶段/子系统拆，子方法过 §2.1 门槛
```

### 2.4 拆完父/子应长什么样

- **父方法**：编排层，≥8 行或有实质 guard/switch；**不含**大块算法/UI 细节
- **子方法**：单一语义阶段；内部与父**不同族**手法；≥8 行或含真实分支
- **调用顺序**：与原版语句块顺序 1:1；早退路径与副作用时机不变

---

## 3. combo 规划（脑中完成 · 禁止 stdout）

> 列定义见 [SKILL.md](SKILL.md) §规划模板、[strategy-catalog.md](strategy-catalog.md)。

- 每方法（**含新拆 helper**）：`形态` + `A×B×C×D×E×F×G` combo + 主族 (B/D)；**方法体第一行**写 `// combo: …`（strategy-catalog §方法体 combo 注释）
- combo ≥4 维非 0、≥2 HIGH；连续方法 B 不同；所有新增计算必须连接业务可观察数据流
- 动手前核对文件头 `// forbidden:`；配额见 requirements §13（三元密集方法数 ≤6）
- batch：有 peer 时走 **1B-select**（AI 读 baseline 选型 → 脚本验 catalog §横向 combo 距离）；定稿后再重构；交付 **不**再查 vs peer 配方撞车
- S-循环族 ≤2；其余配额见 requirements §13
- **无单文件新增 `ko_*` 数量上限**；体内能达标差异度则优先不增方法；禁止薄壳转发、按行切块、大量无分支短子方法（见 §2.1，脚本 `thin_*` / `split_inflation`）

---

## 4. 改完自检（提交前）


| 检查项 | 标准 |
|----|----|
| 连续 3 方法同族 | 无 |
| 浅层替换 | 无 switch↔if / guard↔if 单独出现 |
| 假 route | 无 `var route` + dispatch（control-flow 专责） |
| 闭包裸调 ko | append/IIFE 内有 `self.ko_*` |
| enum / 方法引用数组 | 无 |
| 抽检 | 随机 3 方法对照 baseline，CFG 肉眼不同 |


逐方法对照 `git show HEAD:...` 仅当脚本报逻辑相关项或 SDK_ANCHOR；见 [refactor-review.md](refactor-review.md) §三。

---

## 5. 并行 subagent + 文件顺序

**默认文件顺序**：`KoBusiness` → `KoData` → `KoDelegateLogic` → `KoIAP` → `KoKernel` → `KoLoginSetup` → `KoSimpleWebSetup` → `KoWebLogic` → `KoWebScript` → `KoWebSetup`（跳过 `KoClasses.swift`、`KoDelegates.swift`）。

**并行建议**：无依赖链时可 2–4 路同时；**不要**同时改互相大量调用的文件（`KoWebSetup` + `KoWebLogic` 建议串行）。每个 subagent：**脑中 combo 规划** → 只交付改写 swift；**禁止**自行 xcodebuild（协调者统一跑）。
