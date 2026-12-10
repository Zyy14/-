# 重构策略（思维启发）

## ⚠️ 重要：重构目的

> **本重构的唯一目的是：最大化编译后二进制的差异性。**
>
> - ❌ **不是**为了提高代码可读性
> - ❌ **不是**为了提高代码质量  
> - ❌ **不是**为了遵循设计模式最佳实践
> - ✅ **是**为了让编译后的机器码、CFG、调用图与原版显著不同

**本文档定位**：变换**原理**与防趋同；**具体配方编号**见 [strategy-catalog.md](strategy-catalog.md)（规划主入口）。  
**硬性约束**：见 [refactor-requirements.md](refactor-requirements.md)

这意味着：

- 即使变换后代码看起来"更丑"，只要二进制差异大，就是好的变换
- 即使变换后代码不符合常规最佳实践，只要功能等价且二进制不同，就是好的变换
- 评判标准是**编译后的指令差异**，不是**源码的美观程度**

### 多样性和不可预测性

> **关键要求**：重构结果必须具有多样性和不可预测性。
>
> - ❌ 如果别人能预测你会怎么改，那就**不是好的重构**
> - ❌ 如果每个方法都用相同的模式改，那就**不是好的重构**
> - ✅ 每个方法的改法应该**独特**，让人无法预测
> - ✅ 同样的代码特征，可以有**多种不同的变换方式**，要随机选择

### 假重构 vs 真重构


| 假重构（❌ 禁止）             | 真重构（✅ 要求）   |
| --------------------- | ----------- |
| 提取变量到方法头部             | 改变分支结构      |
| **`_ = expr` / `let _ = expr` 丢弃结果** | — |
| **无副作用计算岛 / opaque predicate** | — |
| 重命名 **baseline 已有**局部变量绑定 | 改变循环结构（本质变） |
| 与 baseline 骨架 ≥92% 近抄 | 改变调用深度 / 调用图 |
| 格式化换行                 | 改变调用深度      |
| 固定模式的字符串变换            | 改变数据流向      |
| 每个方法用相同模式改            | 每个方法独特变换    |
| **while↔for 同构变换**    | **改变方法边界**  |
| **switch↔if-else 同构** | **改变调用图**   |
| **guard↔if 简单反转**     | **引入中间层**   |


### ⚠️ 同构变换陷阱（必读 — 脚本自动检测）

以下变换**看起来不同**，但**编译后几乎一样**，且**脚本归一化后骨架相同 → 判定为 `baseline_method_copy`**：

```swift
// ❌ 同构：guard ↔ if（脚本做 guard→if 归一化，骨架完全一致！）
guard let x = y else { return nil }
use(x)
// ↔
if let x = y { use(x) } else { return nil }
// → 归一化后两者骨架 100% 相同，自动判定为抄录

// ❌ 同构：提取变量/别名（脚本做 trivial-let 内联，骨架一致！）
let result = compute()
use(result)
// ↔
use(compute())
// → 如果只是把表达式提取为变量（或反过来），归一化后一致

// ❌ 同构：while+switch ↔ for+if-else（编译后一样！）
var idx = 0
while idx < arr.count {
    switch idx { case 0: ... case 1: ... default: ... }
    idx += 1
}
// ↔
for (i, _) in arr.enumerated() {
    if i == 0 { ... } else if i == 1 { ... } else { ... }
}
```

**这些变换被脚本自动检测并拦截！必须做实质性 CFG/调用图/数据流变换。**

### ⚠️ 局部变量：禁止改 baseline 绑定名

```swift
// ❌ 假重构：只把 baseline 的 let uuid 改成 traceId / purchaseCallback
let traceId = UUID().uuidString   // baseline 是 uuid
let purchaseCallback = ko_get("iapCallback") as? ...  // baseline 是 cb

// ✅ 允许：保留 uuid/cb/product/order/logKey，改控制结构
// ✅ 允许：消除绑定、拆子方法改调用边界（骨架须显著不同）
```

脚本 `local_var_rename`：baseline 的 `let`/`var`/`guard let`/`if let` 绑定名被换掉且骨架仍 ≥80% → FAIL。  
`baseline_method_near_copy`：与 baseline 骨架 ≥92%（仅 guard↔if / 双 if 等）→ FAIL。

---

## ★ Delegate / 回调文件（KoDelegateLogic 等）

> 实测 r28–r37：`DispatchQueue.main.async` + 固定语义锚点导致 7 个共有方法 max 骨架相似度堆到 **0.80–0.87**。

**语义锚点（不可删改逻辑，但控制结构必须变）**

| 锚点 | 典型位置 |
|------|----------|
| `DispatchQueue.main.async { … }` | `ko_webDidReceiveScriptMessage` 等 |
| `"newTppClose"` → `ko_dismissView()` | 脚本消息 |
| `ko_webVc()` → `ko_webHandleScript(...)` | 非 close 分支 |
| `ko_get("priceRequest")` 分支 | `ko_iapHandleProductsResponse` |
| `uuid` + `iapCallback` + `products.first` 链 | IAP 购买响应 |

**禁止收敛族（跨 run 易堆到 0.85+）**

| 族 | 特征 | 替代 |
|----|------|------|
| `dual_if_predicate` | `if close { … }` + `if close == false { … }` | `string_plan`+switch、prep-exec 闭包、拆 helper 改边界 |
| `closure_route_table` | `[String: () -> Void]` / `[(Bool, () -> Void)]` 路由 | for+plan 表、嵌套闭包塔、吸收进调用方 |
| guard↔if 近抄 | 骨架 ≥92% | 改调用图 / 数据流 |

**规划要求**：变体发生在锚点**之间**的控制结构；**不得**只改 `label`/`incoming`/`closeMatch` 等绑定名。  
batch 时**凡与 peer 同名的 `ko_` 方法**均适用 [horizontal-diversity.md](horizontal-diversity.md) 通则（相似度 + 连续同族）。

---

## ★ 激进变换灵感库（仅作"什么算真变换"的示例）

> **重要定位**：下面 15 类**不是供你挑选套用的菜单**，而是用来让你**理解"实质变换"长什么样**。
> **真正要求**：运行时你会收到「自己发明变换手法」的指令 —— 你必须**当场思考、发明自己的手法**，
> 而不是照搬这里的任何一类。把下面当作"判断标准"，不是"答案库"。
> **多样性铁律**：连续方法**不得用同一手法**；一个文件里至少出现 **6 种不同**变换。

#### 灵感 1 · 顺序 → 数据驱动表

```swift
// 原：一行行硬编码
setColor(); setFont(); setRadius()
// 变：抽成数据 + 统一应用（注意 S-循环族配额）
let ops: [(String, Any)] = [("color", c), ("font", f), ("radius", r)]
ops.forEach { applyStyle($0.0, $0.1) }
```

#### 灵感 2 · 顺序 → 状态机驱动

```swift
// 原：doA(); doB(); doC()
// 变：状态推进
var stage = "a"
while stage != "done" {
    switch stage {
    case "a": doA(); stage = "b"
    case "b": doB(); stage = "c"
    default:  doC(); stage = "done"
    }
}
```

#### 灵感 3 · 逐个处理 → 收集/过滤/提交三段管线

```swift
// 原：for o in raw { if valid(o) { save(o) } }
// 变：分离三个阶段（数据流彻底不同）
let parsed   = raw.compactMap { parse($0) }
let accepted = parsed.filter { valid($0) }
accepted.forEach { commit($0) }
```

#### 灵感 4 · 闭包任务队列（P50）

```swift
var jobs: [() -> Void] = []
jobs.append { self.ko_set("a", v1) }
if needB { jobs.append { self.ko_set("b", v2) } }
for job in jobs { job() }   // 闭包内必须 self.
```

#### 灵感 5 · 成功/失败双路径拆方法

```swift
// 原：if ok { 大段A } else { 大段B }
// 变：父方法只调度
if ok { ko_applyAccepted(data) } else { ko_applyRejected(err) }
// ko_applyAccepted / ko_applyRejected 各 ≥8 行实质逻辑
```

#### 灵感 6 · 准备/执行分离

```swift
// 原：post(url: makeUrl(), key: makeKey())
// 变：先 prep 后 exec
let ctx = (url: makeUrl(), key: makeKey())
let exec: () -> Void = { self.post(url: ctx.url, key: ctx.key) }
exec()
```

#### 灵感 7 · 多绑定 guard 合并 + 校验子方法拆分

```swift
// 原：if let a = x { if let b = y { use(a,b) } }
// 变①：合并绑定 + 拆出校验子方法改调用图
guard let a = x, let b = y, a.isValid else { return }
ko_xxxExecute(a, b)

// 变②：拆为两阶段 — 校验子方法 + 执行子方法
func ko_xxxValidate() -> (A, B)? { ... }
guard let pair = ko_xxxValidate() else { return }
ko_xxxExecute(pair.0, pair.1)
```

> **⚠️ 同构陷阱**：如果只是将 `if let` 简单改为 `guard let`（或反过来），编译后完全等价 —— `skill_validate` 归一化后骨架相同，判为抄录。必须配合调用图/数据流改造。

#### 灵感 8 · 字符串任务表 + switch 消耗（P51）

```swift
let plan = ["bind", "load", "show"]
for step in plan {
    switch step {
    case "bind": ko_bind()
    case "load": ko_load()
    default:     ko_show()
    }
}
```

#### 灵感 9 · 手动 fold 累加替代直接构建

```swift
// 原：return a + b + c
// 变：累加器 + 局部 combine 闭包
let parts = [a, b, c]
let combine: (String, String) -> String = { $0 + $1 }
return parts.reduce("", combine)
```

#### 灵感 10 · 方法边界彻底重划

```swift
// 原
ko_loadAll() { fetchPaths(); fetchUrls(); fetchLinks() }
// 变：按"网络资源 vs 本地资源"重新切，而非按原顺序
ko_loadRemote() { fetchPaths(); fetchUrls() }
ko_loadLocal()  { fetchLinks(); fetchCache() }
ko_loadAll()    { ko_loadRemote(); ko_loadLocal() }
```

#### 灵感 11 · 引入协调/中间层改变调用图

```swift
// 原：main() 直接调 8 个方法
// 变：main() → 2 个协调方法 → 各自调子方法（调用深度 +1）
ko_bootstrap() { ko_setupNetwork(); ko_setupIdentity() }
```

#### 灵感 12 · 平行数组替代结构/字典

```swift
// 原：let pairs = [(k1,v1),(k2,v2)]
// 变：两个平行数组 + index 配对
let keys   = [k1, k2]
let values = [v1, v2]
for i in keys.indices { ko_set(keys[i], values[i]) }
```

#### 灵感 13 · Optional map/flatMap 链替代 if-let

```swift
// 原：if let s = raw as? String { return s.trimmed() }
// 变：链式（nil 传播一致）
return (raw as? String).map { $0.trimmed() }
```

#### 灵感 14 · IIFE 局部计算块（P49）

```swift
let headers: [String: String] = {
    var bag: [String: String] = [:]
    if let lang = Locale.preferredLanguages.first { bag["lang"] = lang }
    bag["ver"] = self.ko_appVersion()
    return bag
}()
```

#### 灵感 15 · 副本变换返回替代原地修改

```swift
// 原：dict["k"] = v; dict["m"] = w
// 变：辅助方法 copy-mutate-return（见 refactor-requirements.md §二）
func ko_decorate(_ d: [String: Any]) -> [String: Any] {
    var copy = d
    copy["k"] = v; copy["m"] = w
    return copy
}
dict = ko_decorate(dict)
```

> **变换族概览**见 [patterns.md](patterns.md)（精简版，仅族方向 + 禁止写法）。当判断标准用，**禁止照抄**。

### 组合与随机化（必读）

- **组合**：每方法在 [strategy-catalog.md](strategy-catalog.md) 选 `A×B×C×D×E×F×G`（≥4 维非 0，≥2 HIGH），再按各策略 §落地细则编码。
- **随机化**：相似代码**故意用不同 B/D 维**；丢弃候选列表第 1 项。
- **原理库**：下文 15 条灵感 / ★★ 架构模式是**理解「何谓真变换」**，不是逐条套用的菜单。

---

## ★★ 方法体内的架构模式（闭包实现，差异度最大）

> **核心思路**：把通常用在"类级别"的设计模式，**搬进单个方法体内部用闭包实现**。
> 这能在不动方法签名的前提下，让方法内部 CFG / 数据流彻底改变，差异度远超普通变换。
>
> **硬性边界**：
>
> - ✅ 允许：局部闭包变量、闭包字典/数组、闭包组合、捕获列表
> - ❌ 禁止：方法体内新增 `class`/`struct`/`enum`、嵌套 `func`（用闭包变量替代）
> - 闭包内调实例方法/属性必须 `self.`；逃逸/存储闭包注意 `[weak self]`

这些是**思路示例，不是模板**——理解后请自己设计具体形态。

#### 模式 A · 策略字典（Strategy）

```swift
// 把多分支处理变成"键 → 闭包"查表分发
let strategy: [String: (Data) -> Void] = [
    "login": { [weak self] d in self?.ko_handleLogin(d) },
    "pay":   { [weak self] d in self?.ko_handlePay(d) }
]
strategy[kind]?(payload)
```

#### 模式 B · 命令队列（Command）

```swift
// 把顺序副作用建模成命令对象（闭包）队列，可条件入队、统一执行
var commands: [() -> Void] = []
commands.append { self.ko_set("a", v1) }
if needB { commands.append { self.ko_set("b", v2) } }
commands.forEach { $0() }
```

#### 模式 C · 职责链（Chain of Responsibility）

```swift
// 每个 handler 返回 Optional，命中即停；替代长 if-else 链
let handlers: [(String) -> String?] = [
    { $0.hasPrefix("http") ? self.ko_normalizeUrl($0) : nil },
    { $0.isEmpty ? self.ko_defaultUrl() : nil }
]
let result = handlers.lazy.compactMap { $0(input) }.first ?? input
```

#### 模式 D · 状态闭包（State）

```swift
// 用闭包表示"当前状态要做什么"，状态间互相赋值推进
var step: (() -> Void)?
step = { [weak self] in self?.ko_prepare(); step = nil; self?.ko_finish() }
step?()
```

#### 模式 E · 装饰器（Decorator）

```swift
// 用闭包层层包裹核心逻辑，加前置/后置行为
let core: () -> Void = { self.ko_doWork() }
let timed: () -> Void = { let t = Date(); core(); self.ko_logCost(t) }
let guarded: () -> Void = { guard self.ko_ready() else { return }; timed() }
guarded()
```

#### 模式 F · 建造者（Builder）

```swift
// 用一串闭包捕获同一可变值，分步构建结果（避免 inout，闭包按引用捕获局部 var）
var cfg: [String: Any] = [:]
let steps: [() -> Void] = [
    { cfg["host"] = self.ko_host() },
    { cfg["ver"]  = self.ko_version() }
]
steps.forEach { $0() }
```

#### 模式 G · 观察者 / 广播（Observer）

```swift
// 把"一处变化触发多处反应"建模成监听闭包数组
var onReady: [() -> Void] = []
onReady.append { self.ko_refreshUI() }
onReady.append { self.ko_reportReady() }
if ready { onReady.forEach { $0() } }
```

#### 模式 H · 模板方法（Template via closure 参数）

```swift
// 固定骨架内联，可变步骤作为闭包传入（已在 ko_ 方法间组合）
// 父方法骨架： setup → body() → teardown，body 由调用点闭包决定
ko_withTransaction { self.ko_writeOrders() }
```

> **组合更猛**：把上面 2-3 个模式叠在一个方法里（如"职责链 + 装饰器"），
> 或不同方法用不同模式，文件整体调用图/数据流会和原版面目全非。

---

## 零、文件级重组（最高优先级策略）

> **这是最有效的重构策略**：站在**文件全局高度**思考，对方法进行拆分重组，可以显著改变调用图和整体结构。
>
> 在考虑单个方法内部变换之前，**先规划文件级别的方法重组**。

### 核心操作


| 操作           | 说明                    | 效果            |
| ------------ | --------------------- | ------------- |
| **拆分大方法**    | 把一个方法拆成 2-3 个有实质逻辑的方法 | 增加调用深度，改变 CFG |
| **合并小方法**    | 把多个相关方法合并成一个带参数的方法    | 减少方法数，统一控制流   |
| **提取公共逻辑**   | 多个方法共用的代码提取成新的 ko_ 方法 | 改变调用图         |
| **改变调用链**    | A→B 变成 A→C→B          | 增加中间层，改变调用深度  |
| **内联小方法**    | 把只被调用一次的小方法内联回去       | 减少调用深度        |
| **重新分配逻辑**   | 把 A 的部分逻辑移到 B，B 的移到 C | 完全重组方法边界      |
| **引入协调方法**   | 新增 ko_xxx 方法来组织多个调用   | 改变调用入口和流程     |
| **拆分 if 分支** | 把大 if-else 的分支拆成独立方法  | 每个分支成为独立调用目标  |


### 思考方向

**1. 分析现有结构**

- 哪些方法特别大（>30行）？考虑拆分
- 哪些方法特别小（<10行）？**仍须逐个体内重构**，不可因短而跳过；相似短方法可合并，但合并后新方法亦须变形
- 哪些代码片段在多个方法中重复？考虑提取
- 现有的调用关系是什么？如何打破它？

**2. 设计新结构**

- 可以引入新的 ko_ 方法作为中间层吗？
- 可以把原来的直接调用变成间接调用吗？
- 可以把分散的逻辑集中，或把集中的逻辑分散吗？
- 可以改变方法的职责边界吗？

**3. 具体策略**（代码示例见 §灵感 5/10/11 与上方操作表）

`大方法拆分` `小方法合并(参数化)` `公共逻辑提取(闭包包裹)` `调用链插中间层` `分支独立化` `步骤跨方法重分配`——任选并组合，目标是调用图与原版面目全非。

### 注意事项

- 新方法必须有实质逻辑（≥8行），禁止薄壳拆分
- 拆分/合并要有语义边界，不是随意切割
- 禁止新增 class/struct/enum
- **先做文件级重组规划，再做方法内部变换**

### 思考流程

```
1. 读取整个文件，列出所有 ko_ 方法
2. 画出现有的调用关系图（谁调用谁）
3. 规划新的调用关系图（目标是显著不同）
4. 确定哪些方法要拆、哪些要合、哪些要提取
5. 执行文件级重组
6. 再对每个方法内部进行控制流变换
```

---

## 一、核心原理：什么真正改变指令？

> 真假重构对照表见本文档开头 §假重构 vs 真重构 + §同构变换陷阱，此处不重复。
> 一句话：重命名 / 格式化 / 提取一次性变量 / 改无依赖顺序 / `guard↔if`·`switch↔if`·`while↔for` 同构 → 编译后几乎相同（脚本归一化判抄录）。

### 三个关键维度

**1. 控制流图 (CFG)**

- 分支数量：if/switch 的数量变化
- 嵌套深度：代码块的层级变化
- 跳转目标：early return / break / continue 的位置

**2. 调用图**

- 调用深度：A→B vs A→C→B
- 调用时机：立即 vs 延迟（闭包）

**3. 数据流**

- 中间变量：直接计算 vs 分步计算
- 数据结构：数组/字典/元组的选择

---

## 二、观察特征 → 选灵感（速查）

先观察代码特征，再从灵感库挑对应的变换（**同特征每次挑不同灵感**）：


| 观察到的特征         | 可挑的灵感（任选，每次不同）                    |
| -------------- | --------------------------------- |
| 顺序硬编码副作用       | 灵感 1 数据表、2 状态机、4 任务队列、8 任务表       |
| 逐个遍历处理         | 灵感 3 三段管线、9 fold、12 平行数组、13 map 链 |
| 大 if-else / 嵌套 | 灵感 5 双路径拆方法、7 guard 链、11 协调层      |
| 长方法 (>30行)     | 灵感 5/10/11 文件级拆分重组                |
| 异步/回调          | 灵感 6 prep-exec、14 IIFE            |
| 字典/集合修改        | 灵感 15 copy-mutate、12 平行数组         |
| 字符串拼接          | 片段数组 joined / 条件 append / format（K 族，见 patterns §二）  |


> **变换强度**：灵感 1/2/5/10/11（改控制流+调用图）为**高强度**，每个方法至少含 1 个高强度变换。

---

## 三、防趋同策略（跨运行多样性）

> 多次重构同一文件时，**文件级/入口区**往往差异大，但**部分方法体内**容易反复收敛到相同写法。
> 本节是通用策略，**不规定具体文件或方法怎么处理**——按代码形态自行判断。

### ⛔ 跨 run 收敛问题（v5 实测数据 — 持续迭代）

> **v5 进展**：唯一骨架数已从 v3 的 ~4-5 提升到 **8.9/10**，44% 的 run 对完全多样化（0 个相同方法）。
> **但**仍有 **16/34 个方法**存在跨 run 100% 收敛对，主要由**同构变换**导致：


| 收敛元凶                | 方法                            | 收敛对数        | 根因                         |
| ------------------- | ----------------------------- | ----------- | -------------------------- |
| guard→嵌套if-let      | `ko_webScriptLogPurchase`     | 13/45       | 5 个 run 做了相同的 guard→if-let |
| switch→if-chain     | `ko_webOpenPurchaseResult`    | 6/45        | 4 个 run 做了相同的 switch→if    |
| 极短方法无变换空间           | `ko_webScriptOpenAppPurchase` | 7/45        | 3 行方法，改不动                  |
| 全面 switch+ternary 化 | 文件级                           | run08≈run10 | 两个 run 用了相同的全面策略           |


**根因**：Agent 对每种代码模式有固定的"最自然变换"（如 guard→if-let），所有 run 都选中同一个。

**反收敛机制（三重防线）**：

1. **禁止族**：每次 run 随机禁用 3 种变换族（如闭包包裹、guard 链、map 链等）。在禁止族之外寻找变换手法
2. **拒绝第一直觉**：对每个方法先想 3 种可行变换，**丢弃第 1 种**（最自然的 = 所有 run 都会选 = 收敛源），用第 2 或第 3 种
3. **思考视角随机化**：每次 run 随机分配不同的思维框架（函数式/状态/事件/逆向等）

**自检**：如果你的变换是"看到这段代码最直觉的改法"，那其他 run 也一定这么改——**必须换一种**。

**1B-select 与 peer 碰撞**：脚本本地会从 AI 给的 5 个 combo 里选 vs peer 最远的一条；但 AI 若 5 条都围绕同一结构族（如全是 B2+D2 闭包路由），本地选择仍可能全员 similar FAIL。**规划时第 1 个想到的 combo = 高概率 peer 同款 — 须主动丢弃**，从第 2/3 直觉选 B/D。

### 差异度分层


| 层级                     | 通常差异度  | 策略                                                                   |
| ---------------------- | ------ | -------------------------------------------------------------------- |
| **文件级**（方法拆/合/重分配、调用图） | 高      | **优先投入**；每次运行先规划一张与上次不同的调用图                                          |
| **入口/编排区**（多步顺序副作用）    | 高      | 用不同编排形态（直连 / 协调层 / 闭包队列 / 数据表等），**每次换族**                             |
| **算法/底层 API 段**        | 低（易趋同） | 禁止只做 guard/重命名；必须用**结构性**改造（见 §★★ 方法体内架构模式）                          |
| **极短方法体（≤3 行）**        | 易偷懒抄原版 | **尽可能不保留原样**：优先用形态 B 路径做文件级删/合/重分配；仅变换空间为零时才例外，`unchanged_method_ratio` 全局须为 0 |
| **中等业务方法**             | 中      | 方法体内架构模式 + 自创手法，且与前一方法不同族                                            |


### 吸引子模式（Agent 惯性 — 需主动打破）

以下写法**本身合法**，但极易在多次运行、多个方法间**反复出现**，导致跨运行相似度高：


| 吸引子             | 表现                                                  | 应对                                        |
| --------------- | --------------------------------------------------- | ----------------------------------------- |
| **多 guard 链**   | 把嵌套 if-let 一律压成 guard（⚠️ 同构变换，归一化后骨架相同）             | 不要做简单 guard↔if 互换；必须配合调用图改造：拆分子方法、合并方法边界等 |
| **闭包任务队列**      | `var jobs/drain/slots: [() -> Void]` + append + for | 不要每个顺序副作用都用；换数据表、IIFE、prep-exec、状态闭包等     |
| **平行数组 + 索引循环** | 两个 `[String]` + `for i in indices`                  | 换 zigzag 缓冲、fold、队列消耗、字符串任务表等             |
| **薄 guard 包装**  | 算法段只加 guard 不改骨架                                    | 对算法/底层段视为**无效变换**                         |


**原则**：

- 本文件内，同一吸引子**不得**在连续多个方法中重复；若上一个方法用了某吸引子，下一个必须换族
- **单策略上限**：同一种变换手法最多用于 **5 个方法**；高频吸引子有更低上限：


| 手法                       | 上限         | 实测泛滥率                             |
| ------------------------ | ---------- | --------------------------------- |
| **闭包包裹单调用**              | **≤2 个方法** | **v3: 5/10 runs 超标（最高 10 次）**     |
| IIFE 元组/可选提取             | ≤4 个方法     | v2: 5/9 超标 → v3: 已受控              |
| nil check + force unwrap | **≤ 6** 个方法     | 低（脚本 `_NIL_FORCE_QUOTA_MAX`） |
| 数据表/逐行构建                 | ≤5 个方法     | 低                                 |
| prep-exec 分离             | ≤4 个方法     | 低                                 |
| **switch-case 全面调度**     | **≤6 个方法** | **v5: run08=24, run10=23 → 互相收敛** |
| **三元表达式密集**              | **≤6 个方法** | **v5: run08=19, run10=17 → 互相收敛** |


> ⚠️ **闭包包裹**（`let f = { self.method() }; f()`）是当前头号吸引子。
> 它比 IIFE 更隐蔽——看似"加了间接层"，但编译器立即内联，产生的二进制与直接调用**完全相同**。
> **严格限制 ≤2 个方法**，超出必须换用结构性不同的手法（如合并入调用方、数据表驱动、状态闭包等）。
>
> ⚠️ **switch-case** 和 **三元表达式** 是 v5 新发现吸引子。
> run08 和 run10 将几乎所有方法都改写为 switch+ternary 形式，导致两个 run 的方法体高度相同。
> 单一策略全覆盖 = 跨 run 收敛源，必须控制上限。

### 按代码形态处理（自行识别，非点名）

读代码时按**形态**归类，而非按方法名：

**形态 A · 算法 / 底层 API 调用段（StoreKit / WebKit / Crypto 等）**

- 特征：固定 API 调用链、`withUnsafe`*、不可拆的外部语义
- 风险：三次运行后骨架仍 80%+ 相似（实测 `ko_fetchProductPrices` 10 runs 中 7 次原样）
- 方向：在**方法体内部**用闭包实现策略表、分阶段 prep→exec→finalize、嵌套闭包塔、副本管道等（§★★）；**禁止**只加 guard 或改变量名
- **SDK 调用链重组**：API 调用顺序不能变，但可以在调用之间**插入中间层**——用闭包/变量捕获改变数据流动路径；将 setup/call/cleanup 分到不同闭包或子方法中
- 例：`let req = SKProductsRequest(…); req.delegate = self; req.start()` → 拆成 `ko_prepareRequest(ids)` 返回 request + `ko_activateRequest(req)` 设 delegate 并 start

**形态 A 强制要求**（至少满足一项，否则视为 baseline 抄录）：


| 改造路径             | 做法                                                      | 二进制效果          |
| ---------------- | ------------------------------------------------------- | -------------- |
| **prep-exec 拆分** | 把 API 调用前的准备和调用后的清理拆到独立闭包/子方法                           | 增加调用深度，改变栈帧结构  |
| **IIFE 中间计算**    | 用 `{ () -> T in … }()` 包裹 API 参数计算                      | 改变数据流路径，增加临时栈帧 |
| **闭包链包裹**        | 每个 API 调用包一层闭包：`let step1: () -> Void = { … }; step1()` | 改变调用图结构        |
| **参数预构建**        | 提前用 tuple/字典组装参数，API 调用从预构建结果取值                         | 改变数据依赖关系       |
| **吸收到调用者**       | 短 SDK 方法整体吸收进调用者（直接在上层展开+重组）                            | 消除方法边界         |


**形态 B · 极短方法（≤3 行 · 尽可能不保留原样）**

- 特征：1-3 行的纯转发、SDK 调用、cast+单调用等
- 现实：≤3 行方法**体内变换空间极小**，逐个原地改写必定跨 run 收敛
- **核心思想**：方法体本身难改，就**改变它在调用图中的位置和边界**——删/合/吸收/重分配是首选

**优先路径**（每次 run 选不同组合，**不要每次都选同一种**；目标是让本方法不再与 baseline 相同）：


| 路径            | 做法                                           | 效果          |
| ------------- | -------------------------------------------- | ----------- |
| **① 吸收进调用方**  | 把极短方法的逻辑展开到所有调用处，**删除本方法**                   | 消除方法边界，改调用图 |
| **② 合并同族**    | 多个极短方法合并为一个参数化方法 + 调度                        | 减少方法数，改调用图  |
| **③ 交叉重分配**   | A 的逻辑移到 B，B 的移到 C，打破方法边界                     | 方法边界变化，改数据流 |
| **④ 膨胀成中型**   | 从调用方拉入额外逻辑，让方法体变为 8-15 行                     | 变换空间扩大      |
| **⑤ 包裹为调度入口** | 增加参数/条件分派到不同子路径                              | 增加分支，改 CFG  |
| **⑥ 链式重组**    | `ko_a(); ko_b()` → `ko_a()` 内调 `ko_b()` 或反过来 | 改调用深度       |
| **⑦ 从零重写**    | 忘掉原实现，从功能需求出发重新设计                            | 最大差异        |


> **保留原样仅限极少数兜底**：仅当变换空间确实为零（如不可拆的纯 SDK 单行）时才保留，且仍计入 `unchanged_method_ratio`（全局须为 0）——**默认必须动**。

**关键**：上述路径是**菜单而非清单**——每次 run 自由挑选不同组合。目标是**跨 run 走不同路 + 尽量不留原样**。

**形态 B' · 短方法群（4-10 行 × 多个同形态）**

- 特征：多个同前缀/同模式的 4-10 行方法（如 `ko_webScript`* 系列）
- 风险：Agent 常**逐个微调**（guard↔if、提变量），跨 run 趋同
- **核心策略**：**文件级批量重组**，不要逐个原地微调
- 使用形态 B 路径①~⑤ 中的至少一种

**形态 C · 顺序副作用块**

- 特征：连续 `ko_set` / 配置写入 / 注册类操作
- 差异度潜力：**高**（每次应用不同数据驱动或编排形态）
- 方向：文件级重切职责 + 体内用**与上次运行不同族**的编排（不要三次都用闭包队列）

**形态 D · 数据变换 / 查找 / 过滤**

- 方向：map/flatMap 链、fold、三段管线、双索引扫描等，**轮换**使用

**形态 E · 异步 / 回调**

- 方向：prep-exec 分离、嵌套 async 分层、捕获列表变化、可选下一跳闭包

### 跨运行自检（规划阶段必做）

动手前列一张简表，避免与「上次常见改法」撞车：

```
□ 本次文件级调用图 vs 直觉中的「常规拆法」是否不同？
□ 本次编排区是否避开了闭包队列 / guard 链 等吸引子默认选项？
□ 算法/底层形态的方法：是否规划了结构性改造（非 guard 包装）？
□ 极短方法群：是否做了**文件级批量重组**（合并/吸收/交叉重分配），而非逐个原地微调？
□ 同形态短方法群（如多个 ko_webScript*）：至少用了路径①②③之一？
□ 本文件 ≥6 种不同 (B,D) 组合，且连续方法 B 维不同？
□ 若再跑一次，别人能否预测我会怎么改？（能预测 = 不够好）
```

### 短方法群识别（规划阶段必做）

扫描文件中的短方法（<10 行实质逻辑），按以下维度分组：


| 维度       | 举例                                                    |
| -------- | ----------------------------------------------------- |
| **同前缀**  | `ko_webScript`* 系列                                    |
| **同形态**  | 都是 `guard let dict = body as? [String: Any] ... 单行调用` |
| **同调用链** | 都调用同一个方法 (`ko_webEval`, `ko_webOpenPurchase` 等)       |


分组后，**每组**必须用形态 B / B' 路径中的至少一种做批量重组。单独微调每个短方法是**死胡同**。

> **极短方法（≤3 行）** 尽可能不保留原样——参见形态 B 路径菜单（删/合/吸收/重分配优先），每次 run 自由组合。
> 脚本不会对 ≤3 行方法单独报 `baseline_method_copy`，但文件整体 `unchanged_method_ratio` 仍然生效。

---

## 四、变换设计流程 + 自检

```
1. 文件级规划（最高优先级）：画现有调用图 → 规划全新调用图（A9 吸收/合并等）
2. 逐方法：形态标签 → 在 strategy-catalog 选 combo → 按各 §落地细则编码
3. 验证：真改了 CFG/调用图/数据流？连续方法 B 不同？batch combo 与 peer 不撞？
```

**完成后逐一自问**：和前一方法手法不同吗？真改了 CFG/调用图/数据流（不是只改名/顺序）吗？是据代码特征自创还是照搬的？**别人能预测我的改法吗（能预测=不够好）？**

---

## 参考链接

- 硬性约束：[refactor-requirements.md](refactor-requirements.md)
- 重构审查门禁（多样性+逻辑等价+合规）：[refactor-review.md](refactor-review.md)
- 变换族概览：[patterns.md](patterns.md)（禁止写法速查）
- **combo 目录**：[strategy-catalog.md](strategy-catalog.md)（规划主入口）
- KoAst 兼容：[koast-friendly.md](koast-friendly.md)

