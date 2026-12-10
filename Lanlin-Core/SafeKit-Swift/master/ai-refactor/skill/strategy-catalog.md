# 策略目录（A–G 组合）

> **定位**：batch 规划用**编号配方**，不是代码模板。  
> 每个编号须产生**可验证的二进制差异**（CFG / 调用图 / 数据流）；登记 combo 即可横向避让，**无需**传递 peer 具体实现。  
> 硬约束仍服从 [refactor-requirements.md](refactor-requirements.md)、[koast-friendly.md](koast-friendly.md)。

---

## 阅读指南（先看这段）

| 概念 | 含义 |
|------|------|
| **combo** | 每方法一条配方 `A×B×C×D×E×F×G`，数字为各维策略 ID；`0` = 本维不改 |
| **施加** | 该 ID 要求你对代码做的**实质变换**（不是改个名字） |
| **条件** | 何时可选；「见下 §X」= 细则在同维下方小节 |
| **HIGH / MED** | 二进制影响强度；每方法须 ≥2 个 HIGH（见准入标准） |

**访问控制（易混，必读）**

| 对象 | 规则 |
|------|------|
| **类内 `ko_*` 方法**（含 A1–A8、F1/F2 中转 helper） | 只增加调用跳数；**不得**为凑策略强行加 `private`/`fileprivate`；与 baseline 同类方法保持一致（通常 `internal`） |
| **extension/class 外** | **禁止**任何 `func`/`var`（含 D10 槽位、`_koEscapingWorkSlot` 等） |

**维度分工（一句话）**

- **A**：方法边界 / 几个 `ko_*`、谁调谁  
- **B**：方法体内分几段、先后  
- **C**：分支长什么样  
- **D**：闭包怎么调度  
- **E**：值怎么流动  
- **F**：`ko_*` 调用间接层 / defer / 步骤序  
- **G**：return / 早退拓扑  

---

## 组合格式

```
combo = A×B×C×D×E×F×G
示例：A2×B2×C3×D2×E1×F1×G2
```

| 项 | 说明 |
|----|------|
| `0` 档 | 本维不动；**不计入**「已选策略数」 |
| **禁 H 维** | 配方 **仅 A–G**；勿写 `×H1` / 类外泛型屏障（`MemoryLayout<T>` 等） |
| **禁类外声明** | 所有逻辑须在 `extension`/`class` **内**；D10 **不得**用文件顶层 `func`/`var` |
| batch 登记 | 方法体首行 `// combo: …` + registry；`r / file / method / morph / combo / high_dims` |
| 横向避让 | 同名方法禁与 peer **完整 combo** 相同；禁 **(B,D)** 相同；**选型期**另见 catalog §横向 combo 距离 |
| 文件级边界 | 吸收/合并/重分配记 `A9`（文件级），不单方法冒充 |

---

## 准入标准（每个非 0 档必须满足）

| # | 判据 | 不算策略 |
|---|------|----------|
| 1 | **CFG 变**：分支数 / 嵌套深度 / 跳转目标至少一项变 | guard↔if、switch↔if 同构 |
| 2 | **或调用图变**：深度、时机、目标变 | 薄闭包包单调用（编译器内联） |
| 3 | **或数据流变**：值经不同路径到达使用点 | 提取一次性 let、改名 |
| 4 | 骨架归一化后仍 vs baseline **<92%** | `baseline_method_copy` / `near_copy` |
| 5 | 不改 baseline 局部绑定名 | `local_var_rename` |
| 6 | 新增计算连接 baseline 业务可观察数据流 | 无副作用计算岛、死分支、最终丢弃的局部累加 |

**强度**：`HIGH` = 调用图或主 CFG 或主数据通路变；`MED` = 栈帧/defer/表驱动等（骨架仍不同）。

**每方法最低要求**：A–G 中 **≥4 维非 0**，其中 **≥2 维 HIGH**。

### 方法体 combo 注释（强制）

改写完成后，**方法体第一行**（`{` 后首条非空行）须为：

```swift
func ko_example(…) {
    // combo: A2×B2×C3×D2×E1×F1×G2
    …
}
```

| 规则 | 说明 |
|------|------|
| 范围 | **所有** `ko_*`：baseline 保留名 **与** A1–A8 / F1–F2 **新拆 helper** 一视同仁；漏写 → `missing_combo_comment`（审查轮次头号来源） |
| 格式 | `// combo: ` + `A×B×C×D×E×F×G`（**勿**加 `×H`） |
| 避让 | 同名 `ko_*` vs **peer** 或 **本 batch 已交付文件**：完整 combo 与 **(B,D)** 均不得重复；新 helper 与同文件相邻方法 **B 维不同** |
| 脚本 | `missing_combo_comment` / `combo_peer_collision` / `combo_bd_collision`（选型期）/ `combo_locked_mismatch`（交付 · 1B-select 定稿一致） |
| 骨架 | 注释不参与 skeleton 比对（strip 后检查） |

> **拆分习惯**：每抽出一个新 `ko_*`，**立刻**写体首 `// combo:`（可与父方法错开 B/D），不要攒到整文件写完再补。

---

## A · 边界/调用图

| ID | 策略 | 强度 | 二进制影响 | 条件 |
|----|------|------|-----------|------|
| A0 | 边界不变 | — | — | 任意 |
| A1 | +1 子方法（≥8 行或 ≥2 真分支） | HIGH | +1 `call`、独立栈帧 | 非 SDK_ANCHOR；访问级同 baseline |
| A2 | +2 子方法，父纯编排 | HIGH | 深度 +2 | 体 ≥15 行 |
| A3 | 校验子方法 + 执行子方法 | HIGH | 双调用点 | 有校验逻辑 |
| A4 | success / failure 双子方法 | HIGH | 分支→不同 call 目标 | 双轨语义 |
| A5 | 内联唯一 callee（Δ−1） | HIGH | 少 1 `call`、体膨胀 | 唯一调用点 |
| A6 | 各分支独立子方法 | HIGH | N 分支→N 目标 | ≥2 分支 |
| A7 | 阶段子方法（硬语义缝） | HIGH | 按阶段切链 | 有阶段缝 |
| A8 | 协调层扇出 | HIGH | 1→多异构调用 | ≥2 异构步骤 |
| A9 | 文件级吸收/合并/重分配 | HIGH | 符号消失或合并 | **文件级** |

**SDK_ANCHOR**：仅 `A0`；多样性靠 B–G。

> **A1–A8 新增 `ko_*`**：须满足 method-planning §2.1 体积分量；访问控制与 baseline 一致，**禁止**为策略强行 `private`/`fileprivate`；**每个**新 helper 体首行须有独立 `// combo:`（见上节）。

### A5 · 内联唯一 callee

**施加**：将仅有一处调用的 `ko_*` callee 体合并进 caller，消除一次 `call`（Δ−1）。

**防编译器抹符号**（Release + WMO 下，若 callee 本身为 `private`/`fileprivate` 且无逃逸引用，可能被消元）：

| 必须（膨胀后 caller 体至少一项） | 禁止 |
|--------------------------------|------|
| 含 `@escaping` 或**方法内**临时槽位闭包（可配合 D10） | callee 体原样粘贴且无闭包/屏障 |
| 内联后的值继续进入原业务返回值、状态写入或调用参数 | 无副作用局部计算、opaque predicate、`MemoryLayout` 混淆 |
| 内联后体 ≥ caller+callee 有效行，且含闭包或间接调用 | 文件顶层 `func`/`var` |

**自检**：对比重构前后 `ko_*` 方法数；caller 骨架 vs baseline <92%。

---

## B · 阶段拓扑

| ID | 策略 | 强度 | 二进制影响 | 条件 |
|----|------|------|-----------|------|
| B0 | 单段 | — | — | 任意 |
| B1 | 计算段(IIFE 返回值)→消费段 | HIGH | 闭包栈帧 + 晚绑定 | 任意 |
| B2 | prep → exec → finalize | HIGH | 三阶段 + defer/第三段 | 整文件 ≤4 |
| B3 | 全 body 单 IIFE（≥4 有效语句） | MED | 独立闭包作用域 | ≥4 有效语句 |
| B4 | 双 IIFE 串行传值 | HIGH | 两闭包显式传值 | 任意 |
| B5 | 先算后提交（再写副作用） | HIGH | 副作用时点变 | 见下 §B5 |
| B6 | 先提交后校验 | HIGH | 副作用顺序变 | 见下 §B6 |
| B7 | 双缓冲 stageA→stageB 再提交 | HIGH | 写内存路径变 | 无 UI 时序锚点 |
| B8 | 无依赖步骤逆序 | MED | 指令顺序变 | 见下 §B8 |
| B9 | 一段产出多路输入 | HIGH | 一对多数据流 | 任意 |

**剔除**：空 `{}`、无传值假分段。

### B5 · 先算后提交

**施加**：纯计算/数据准备完成后再执行 `ko_set`、UI 写入等副作用。

**时序风险（高风险）**：改变副作用**观测顺序**；存在依赖时语义破坏。

**禁止对调/延后**（除非 baseline 无依赖且逐条证明）：

| 依赖类 | 不可破坏的锚点 |
|--------|---------------|
| 布局→几何 | `layoutIfNeeded()` **后**才读 `frame`/`bounds` |
| 挂载→配置 | `addSubview`/约束激活 **后**才改布局属性 |
| 注册→使用 | KVO/Notification 注册 **后**才触发回调 |
| ko_set→读取 | 同链后续 `ko_get` 同键时，write 不得移到 read 后 |
| SDK | `delegate` **before** `start()`；ATT completion 内 launch 同步（koast-friendly） |
| 动画 | `UIView.animate` completion 依赖的前置写入 |

**选用须全部满足**：形态 `BOOTSTRAP`/`PIPELINE` 且纯数据准备；已列副作用清单并确认无读写依赖；非 `SDK_ANCHOR`、非 UIKit 布局链、非 `ASYNC` completion。

**有时序锚点** → 改 `B1`/`B2`/`B4`/`B7`（只切计算段）或 `B0`。

### B6 · 先提交后校验

**施加**：先执行部分写入/副作用，再跑校验逻辑（与 B5 相反的顺序变换）。

**时序风险**：与 **§B5** 相同。自检口诀：「先 layout 后 frame」「先 delegate 后 start」「先 ko_set 后 ko_get 同键」——任一条适用则 **禁用 B6**。

### B8 · 无依赖步骤逆序

**施加**：将 baseline 中无数据依赖的步骤对调执行顺序。

**时序风险**：与 **§B5** 相同——须先证明步骤间无 UI/ko_set/SDK/布局依赖；否则禁用。同文件内 **F5** 适用同一审查。

---

## C · 分支 CFG

| ID | 策略 | 强度 | 二进制影响 | 条件 |
|----|------|------|-----------|------|
| C0 | 保持 | — | — | 任意 |
| C1 | 嵌套深度 ±1（**禁** guard↔if 同构） | HIGH | 基本块层级变 | 非 SDK_ANCHOR |
| C2 | 互斥 if-else if 链（≥3） | HIGH | 跳转序列变 | ≥3 分支 |
| C3 | String tag + switch | HIGH | switch vs if 链 | 见下 §C3 |
| C4 | 语义 Bool 门闩分支 | MED | 多条件分支 | 任意 |
| C5 | 各分支体独立 IIFE | HIGH | 每分支不同闭包帧 | ≥2 分支 |
| C6 | 多 guard → 单 failure 轨 | HIGH | 出口合并 | 多检查点 |
| C7 | 单 failure → 多 guard 分散 | HIGH | 出口分散 | 单失败轨 |
| C8 | ≥3 同构分支→表驱动 | HIGH | 查表循环 | 见下 §C8 |
| C9 | 短路↔嵌套等价改写 | MED | 求值路径变 | 有短路表达式 |

### C3 · String tag + switch

**施加**：用 `String` 标签 + `switch` 做分支分发（如 `for step in plan { switch step }`）。

**性能/热路径**：底层走 `swift_stringCompare` 等，热循环中开销大。

| 允许 | 禁止 |
|------|------|
| 一次性 bootstrap / 登录 / 配置分支 | `for`/`while` 体内每迭代 String dispatch |
| 回调入口单次路由（如 script message 名） | Crypto/压缩/大块 Data 热循环 |
| 循环总次数 O(1) 或少量固定次 | `map`/`forEach` 内 per-element String switch |
| 形态 `DISPATCH`/`BOOTSTRAP` | 形态 A 且含嵌套热循环 |

**热路径替代**：`C2` if-else if + **Int tag** `switch`（禁 route/flag 载体名）、`C4` 语义 Bool、`C1` 嵌套深度变化。

**自检**：存在「循环体 × String 比较」→ **不得** C3。

### C8 · 表驱动合并

**施加**：≥3 个同构分支合并为查表循环分发。

**性能/热路径**：与 **§C3** 相同——`[String]` 键表驱动走 String 比较；Int 索引表可放宽。

| 允许 | 禁止 |
|------|------|
| 同 §C3 | 同 §C3 |
| `[Int]`/`[UInt8]` 索引表（非 String 键） | 热路径 String 键表 |

**自检**：同 §C3。

## D · 闭包调度

| ID | 策略 | 强度 | 二进制影响 |
|----|------|------|-----------|
| D0 | 无闭包 | — | — |
| D1 | 任务队列（≥3 实步骤） | HIGH | 间接调用序列 |

**D1 编译约束**：闭包入 `[(() -> Void)]` / 字典路由表 = **逃逸闭包**；禁止捕获 `inout`，须 `var draft` 副本 + 末回写（见 §规划硬规则 · Swift 编译必守）。

| D2 | 策略字典 `[String:(T)->Void]` | HIGH | 查表+间接调 |
| D3 | 职责链 `compactMap.first`（≥2 handler） | HIGH | 循环+多闭包 |
| D4 | 装饰链（真实 pre/post 副作用） | HIGH | 多层嵌套调用 |
| D5 | prep/exec 双闭包不同捕获集 | HIGH | 两闭包不同捕获 |
| D6 | Optional 闭包 `handler?(x)` | MED | 可选间接调 |
| D7 | 条件入队闭包数组（≥2 且条件异） | HIGH | 运行时队列长变 |
| D8 | 闭包内 nested guard（≥2 层） | MED | 闭包内 CFG 变 |
| D9 | weak-self 闭包段（多步 self） | MED | 保留+间接调 |
| **D10** | **@escaping 拓扑转义** | **HIGH** | 堆逃逸 retain/release | 见下 §D10 |

### D10 · @escaping 拓扑转义

**施加**：本应同步执行的闭包体，声明为 `@escaping`，暂存到**方法内局部槽位**，方法末尾立即执行并清空。

**单类约束落地**（禁止新增 struct/class；**禁止**文件顶层槽位）：

```swift
func ko_example() {
    var escapingSlot: (() -> Void)?
    let work: @escaping () -> Void = { [weak self] in
        guard let self else { return }
        self.ko_stepA()
        self.ko_stepB()
    }
    escapingSlot = work
    escapingSlot?()
    escapingSlot = nil
}
```

| 必须 | 禁止 |
|------|------|
| 闭包内 ≥2 实质 `self.ko_*` 或等价副作用 | 新增 struct 存闭包 |
| 槽位为**方法内** `var`，末尾同方法 invoke+清空 | `fileprivate var _koEscapingWorkSlot` 等类外变量 |
| 闭包内 `self.` | SDK_ANCHOR / ATT completion 链 |
| 语义与 baseline 等价 | 改变异步时序（延迟到方法外再调） |

**二进制影响**：闭包逃逸到堆 → `swift_retain` / `swift_release` 对增加，栈帧→堆分配路径。  
**配额**：每文件 ≤2 方法。

---

## E · 数据通路

| ID | 策略 | 强度 | 二进制影响 |
|----|------|------|-----------|
| E0 | 直接 | — | — |
| E1 | copy-mutate-return（≥2 步） | HIGH | 多次 copy/写 |
| E2 | map→filter→forEach 三段 | HIGH | 三次遍历 |
| E3 | reduce/fold | HIGH | 累加循环 |
| E4 | Optional map/flatMap 链（≥2） | HIGH | nil 传播链 |
| E5 | 平行数组 index 写（≥2 对） | HIGH | 双索引 |
| E6 | 字符串片段 joined（≥2 段） | HIGH | concat 序列 |
| E7 | `String(format:)` 多段 | HIGH | format 链 |
| E8 | 局部聚合载体逐段填充 | HIGH | 逐字段赋值路径 | 见 requirements 单类约束 |
| E9 | 读→改→写三态分离 | HIGH | 写时点变 |

---

## F · 调用时序

| ID | 策略 | 强度 | 二进制影响 | 条件 |
|----|------|------|-----------|------|
| F0 | 直接 | — | — | 任意 |
| F1 | +1 `ko_*` 中转 | HIGH | +1 `call` | 见下 §F1 |
| F2 | +2 跳 `ko_*` 中转链 | HIGH | 深度 +2 | 见下 §F2 |
| F3 | 参数 IIFE/闭包预计算 | HIGH | 预计算栈帧 | 任意 |
| F4 | defer 收敛尾部（≥2 相关操作） | HIGH | defer 记录 | ≥2 相关操作 |
| F5 | 无依赖步骤对调 | MED | 指令序 | 见下 §F5 |
| F6 | 先全算局部再依次调 | HIGH | 调用块分离 | 任意 |
| F7 | 返回值经闭包再 return | HIGH | 多一跳 | 任意 |

### F1 · +1 `ko_*` 中转

**施加**：把原方法内一段逻辑抽到**一个新的类内 `ko_*` helper**，caller 改为一行调用该 helper → 调用图深度 +1。

```swift
// 原：ko_parent 内联 15 行逻辑
// 后：
func ko_parent() {
    ko_parentExecutePhase()   // 新增 helper，体内 ≥8 行或 ≥2 真分支
}
func ko_parentExecutePhase() { /* 从 parent 拆出的实质逻辑 */ }
```

| 必须 | 禁止 |
|------|------|
| 新 helper 为类内 `ko_*`，体 ≥8 行或 ≥2 真分支 | 1–3 行薄壳仅 `ko_other()` |
| 访问控制与文件内现有 `ko_*` 一致（**不强行** `private`/`fileprivate`） | 为 F1 单独把 helper 改成 `fileprivate` |
| 语义与 baseline 等价 | SDK_ANCHOR 上拆出 void 子链（koast-friendly） |

与 **A1** 区别：A1 是规划维度（边界+1）；F1 是调用时序维度（多一跳中转）。常组合 `A1×…×F1×…`。

### F2 · +2 跳 `ko_*` 中转链

**施加**：`ko_a` → `ko_b` → `ko_c` 两跳中转，每跳 helper 满足 §F1 体积分量。

| 必须 | 禁止 |
|------|------|
| 两枚新增/改名的 `ko_*` 各有实质体 | 两级薄壳转发 |
| 访问级同 baseline，不强行 `fileprivate` | SDK_ANCHOR |

### F5 · 无依赖步骤对调

**施加**：交换 baseline 中两个无依赖步骤的调用顺序。

**时序风险**：与 **§B5** 相同——须先列副作用清单，证明无 UI/ko_set/SDK/布局锚点；否则禁用。与 **B8** 共用同一审查标准。

---

## G · 出口/早退拓扑

| ID | 策略 | 强度 | 二进制影响 |
|----|------|------|-----------|
| G0 | 保持 | — | — |
| G1 | 多 early return → `done` 循环单出口 | HIGH | 回边 vs 多出口 |
| G2 | 单出口 → 多 guard early return | HIGH | 出口数变 |
| G3 | 错误轨收拢末尾 | HIGH | 错误块合并 |
| G4 | 错误轨分散检查点 | HIGH | 错误块分散 |
| G5 | 成功主链 + 失败 side channel | HIGH | 双轨 CFG |
| G6 | 分阶段 return | HIGH | 中途截断 |
| G7 | 语义 bool latch 续行 | MED | 多分支回边 |

`G1` 整文件 ≤3 方法。`handler` 分发时：每个 `handler` 闭包须 `{flag}=true`，或 `handler!()` 后兜底；含 `#if DEBUG`。脚本：`g1_flag_loop_missing_exit`。

---

## 规划硬规则

### 通用

1. 每方法：A–G 中 **≥4 维非 0**，**≥2 HIGH**。
2. 禁止 `A0×B0×C0×D0×E0×F0×G0`（全默认）。
3. 拒绝第一直觉：候选 **B/D** 列表丢第 1 项再选。
4. 同文件连续两方法 **B 维不得相同**。
5. 同一 `(B,D,E)` 三元组每文件最多 1 次。

### 横向 combo 距离（vs peer · **仅选型期**）

> **非交付 scan FAIL**；重构前由 AI 读 baseline 分析后选 combo，脚本在 **1B-select** 闸门验；通过后 **1B-apply** 锁定配方再改方法体。交付期不再查 vs peer 配方撞车（仍查骨架 `horizontal_method_similar`）。

**目标（选型前必告知）**：vs 任一 peer **配方尽可能差异大**——在满足形态可落地前提下，优先让 **B、C**（及必要时 **A**）与 peer **拉开**，不要选「只改 D/E/F/G 的最近邻」。

**底线（脚本验，不满足则驳回重选）**：

1. vs 任一 peer / batch 前序同名：**禁**完整 combo 与 **(B,D)** 重复（与下不重复计数规则叠加）。
2. **禁 B+C 双同**（例：peer `B1×C1×D1` → 本版 `B1×C1×D2` ❌）。
3. **A/B/C/D 至少 2 维 ID 不同** vs 任一 peer。
4. **重选**：5 候选均不合法时驳回重选，最多 **3** 次 agent 轮；脚本**本地**从合法候选中选 vs peer **差异最大**的一条。
5. 3 次仍无合法候选：**跳过闸门**，继续重构（不因配方距离进交付 fix）。

| peer | ❌ 本版 | ✓ 本版 |
|------|--------|--------|
| `A1×B1×C1×D1×…` | `A1×B1×C1×D2×…` | `A1×B4×C3×D2×…` |
| `A0×B5×C5×D1×…` | `A0×B5×C5×D7×…` | `A0×B2×C8×D5×…` |

### Swift 编译必守（D1/D2/闭包表/分段 guard 常见踩坑）

| 禁止 | 原因 | 替代 |
|------|------|------|
| **`_ = expr` / `let _ = expr` 丢弃结果** | 纯表达式 DCE；弃值本身不计重构差异 | — |
| **无副作用计算岛、常量 opaque predicate、`MemoryLayout` 混淆** | Release 优化可整体删除 | — |
| 逃逸容器（`[(() -> Void)]`、`[String: () -> Void]`、`fieldTable` 字典）**直接写 `inout` 参数** | `Escaping closure captures 'inout'` | `var xxxDraft = arg` → 闭包改 draft → 末 `arg = xxxDraft` |
| `guard … else { fault = true }` **无 return/throw** | `guard body must not fall through` | else 内 `return` / `throw`，或改 `if let` |
| 单 tuple 入参写成 `(A,B,C) -> T` | 被解析为 **3 个参数** | 写 `((A,B,C)) -> T`；调用 `f(tuple)` 非 `f(a,b,c)` |
| `pre()` 下一行裸 `{ … }()` | 解析成 **trailing closure** | `({ … })()` |
| 字典值闭包 `"k": { ko_set(…) }` 裸调 `ko_*` | 编译 + KoAst | `self.ko_*()`；见 koast-friendly.md |

> **D1 任务队列**：`append { }` / 闭包数组 / 路由字典 **均为逃逸闭包**——规划时默认用 `*Draft` 副本，不要指望 `--skip-all-gates` 试跑能发现上述错误。

### 配额（吸引子上限）

| 策略 | 每文件上限 |
|------|-----------|
| D1 任务队列 | ≤2 |
| D10 @escaping 转义 | ≤2 |
| B2 三段式 | ≤4 |
| G1 done 循环 | ≤3 |

### 特殊策略验证底线

| 规则 | 内容 |
|------|------|
| **逃逸时序** | **D10**：禁 SDK_ANCHOR/completion 链；须同方法 invoke+清空。 |

### batch registry 示例

```tsv
r	file	method	morph	combo	high_dims
29	KoData.swift	ko_packHeaders	PIPELINE	A1×B2×C8×D0×E1×F0×G2	C,B,E,G
29	KoKernel.swift	ko_mixToken	BUILD	A0×B1×C4×D10×E3×F3×G0	D,E,B
29	KoBusiness.swift	ko_hashLabel	BUILD	A0×B3×C3×D2×E6×F0×G0	C,D,E
```

---

## 高风险文件 · 禁抄 peer 结构族（batch 横向）

> 见 [horizontal-diversity.md](horizontal-diversity.md) §高风险方法。规划时 **1B-select 第 1 候选 combo 往往 = peer 也会选**，须丢弃。

### KoWebSetup · `ko_webUserContent`（0703 max sim=1.00）

| 禁止收敛 | 本版应换 |
|----------|----------|
| 与 peer 相同的脚本注册 / handler 表骨架 | **B 或 C 须与全部 peer 不同**（勿只改 D）；禁复用 r1–r2 路由模板 |
| `[String: () -> Void]` 闭包路由表 | `string_plan` + for/switch 分步、或 prep-exec 两段 |

### KoWebLogic · 脚本路由（0703 ≥0.97）

| 方法 | 禁止收敛 | 本版应换 |
|------|----------|----------|
| `ko_webScriptOpenAppStoreReview` | 与 peer 同款 if/switch 消息分支 | 换 **B 族**（非 peer 的 closure_route / dual_if） |
| `ko_webHandleScriptAuthAndLinks` | 同上 | prep-exec 两段、或 string_plan 分步 |

| 禁止收敛（peer 常同款） | 本版应换 |
|------------------------|----------|
| `[String: () -> Void]` 闭包路由表 | `string_plan` + for/switch 分步、或 prep-exec 两段 |
| `var jobs` + drain 顺序副作用 | `pending_drain` 变体、或 inline 进调用方改边界 |
| guard→嵌套 if-let 近抄 | 改调用图 / 数据表驱动（非 switch 全面化） |

### KoData · 订单 / 加密（0703 ≥0.95）

| 方法 | 禁止收敛 | 本版应换 |
|------|----------|----------|
| `ko_ordersSave` / `ko_orderLogFlush` | peer 同款 switch + 字典写盘链 | A9 合并、或 B5 协调 + **不同 D** |
| `ko_cryptoEncryptRisk` | 加密管线骨架雷同 | prep-exec **换序**、或 for-in 分步（注意三元配额） |

| 禁止收敛 | 本版应换 |
|----------|----------|
| 全文件 switch-case 调度 bootstrap/订单 | 闭包字典分派、或 A9 文件级合并减少方法数 |
| 新增大量 `ko_KoData*` helper | A 维吸收进现有方法，避免 extract 禁止族 + >4 新子方法 |

### KoIAP · 状态机（0703 多法 vs 基线 &lt;0.15）

| 禁止收敛 | 本版应换 |
|----------|----------|
| 只改局部名 / guard↔if，骨架仍像 base | **每个 `ko_iapHandle*` 须换 B 或 D 族**（非第一直觉 switch） |
| 全面 switch + 三元（易同时撞 forbidden + quota） | B5 协调层 + D7 pending、或 for+plan（禁抄 peer IAP 骨架） |
| 与 peer 同 jobs_queue 链 | 换 D 维或 inline 回调链 |

### KoWebScript · 配置脚本（0703 横向仅 27%「好」）

| 禁止 | 应做 |
|------|------|
| 每版发明不同 `ko_KoWebScript*` helper（仅 1/10 出现） | **保持 baseline 方法边界**；在**同名** `ko_*` 内改 CFG |
| 全文件套用同一 loginConfig / safeArea 模板 | 与 peer 错开 **B+C**；体首 `// combo:` 必填 |

**fix 时**：similar FAIL → 对照上表 **换族**，禁止从 peer checkout 整文件。

---

## 与横向多样性 / 脚本门禁

| 机制 | 对应 |
|------|------|
| **1B-select** 选型闸门 | AI 写 **5** 个 combo 候选；`pick_best_valid_combo` + `scan_combo_select` |
| `horizontal_method_similar` | 交付 · 骨架（非配方） |
| `horizontal_method_streak` | 交付 · 结构族 |
| `combo_peer_collision` / `combo_bd_collision` | **已移至选型期**；交付 scan 默认不查 |
| `combo_locked_mismatch` | 交付 · 体首 `// combo:` 须与 **1B-select 定稿**（`combo_locked_registry.tsv`）一致；无定稿条目不查 |
| `baseline_method_near_copy` | 所有策略仍须 <92% |
| `dead_computation_island` | 源码骨架变厚不豁免；必须连接业务可观察数据流 |
| `local_var_rename` | 所有策略不豁免 |

旧结构族映射：`jobs_queue`→D1/D7，`prep_exec`→B1/B5+D5，`string_plan`→C3，`iife_block`→B3/B4，`closure_route_table`→D2。

---

## 参考

- 原理与防趋同：[refactor-strategies.md](refactor-strategies.md)
- 硬约束：[refactor-requirements.md](refactor-requirements.md)
- 横向：[horizontal-diversity.md](horizontal-diversity.md)
- KoAst：[koast-friendly.md](koast-friendly.md)
