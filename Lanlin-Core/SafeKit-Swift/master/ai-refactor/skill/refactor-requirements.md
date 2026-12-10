# 重构硬性要求（script-micro-refactor 流水线约束）

> **本文档中的所有规则均为硬性约束**，违反将导致 KoAst 流水线失败或运行时错误。  
> **核心目标**：让打包后的指令有很大差异，而不是代码表面差异。

---

## 一、类型与声明禁止项


| 禁止                       | 原因                 | 替代               |
| ------------------------ | ------------------ | ---------------- |
| **新增 class/struct/enum** | 单类场景约束             | 使用现有类型 / 字符串表    |
| **typealias**            | 编译期别名，无 CFG/调用图差异 | —                  |
| **方法体内局部 enum**          | split/regroup 无法处理 | 字符串任务表 / guard 链 |
| 方法内嵌套函数                  | 复杂化 AST            | 局部闭包变量           |
| 计算属性重构                   | 不在重构范围内            | 保持原样             |


**允许**：

- 跨文件搬方法（同一个类内）
- **方法体内用闭包实现设计模式**（策略字典、命令队列、职责链、状态闭包、装饰器、建造者、观察者等）：
允许局部闭包变量、闭包字典/数组（值为带 body 的闭包，**非**裸方法引用）、闭包组合、捕获列表。
详见 [refactor-strategies.md](refactor-strategies.md) ★★ 节。

---

## 二、参数与返回值约束


| 禁止                              | 原因                 | 替代                       |
| ------------------------------- | ------------------ | ------------------------ |
| **新增 `inout` 参数**               | params/regroup 跳过  | `func ko_x(_ d: T) -> T` |
| **跨方法 `ko_*(&var)` 调用**         | regroup 后变 `&[:]`/`&"hash"` 非法实参 | `var x=…; x = ko_x(x)` 返回值链 |
| **`name!` 强解后传入非 Optional 形参** | sync 保留 `!` → 编译失败 | `guard let name = … else {…}` 后传 |
| **元组返回** `(a: T, b: U)`         | return-wrap 破坏命名字段 | 拆多个方法各返回单值 / `fileprivate struct` |
| **元组参数** `prepared: (key: ...)` | params 无法处理        | 拆成多个标量参数                 |
| **元组标签使用 ko_ 前缀**               | 命名冲突               | 用普通标签名                   |
| 返回闭包类型                          | `canWrapValue` 跳过  | switch 内直接调方法            |
| **新增方法参数超过 3 个**                | 复杂度过高              | 拆分方法或使用字典                |


> **背景**：交付物经 KoAst `params → regroup → sync-calls` 流水线；跨方法 `inout`/`&` 在参数重排、增参、路由改写后必失效。**集合/字典增量构建在方法边界一律用「入参值 + 返回新值」。**

### 2.1 标准模式：copy-mutate-return（regroup 必守）

```swift
// ❌ inout 辅助方法 + 调用方 &
func ko_baseHeadersLocale(_ h: inout [String: String], _ lang: String) { h["lang"] = lang }
ko_baseHeadersLocale(&working, language)

// ✅ 入参值 + 返回新值；调用方 x = ko_step(x)
func ko_baseHeadersLocale(_ h: [String: String], _ lang: String) -> [String: String] {
    var h = h; h["lang"] = lang; return h
}
working = ko_baseHeadersLocale(working, language)   // switch/任务表内同理：data = ko_step(data)
```

### 2.2 可选绑定传参（非 force unwrap）

```swift
// ❌ regroup 后常见编译错误：strategy! 穿越方法边界
let strategy = res.ko_data as? [String: Any]
ko_apply(strategy!, completion: completion)

// ✅ guard let 绑定后传非可选值（失败路径仍执行原版副作用）
guard let strategy = res.ko_data as? [String: Any] else { completion(failPayload); return }
ko_apply(strategy, completion: completion)
```

> **多值返回**：禁命名元组跨 helper；用 `fileprivate struct` 承载，或 helper 只返回 map、其余经 `ko_set` 回写。

### 2.3 仍允许（勿误杀）

- **闭包形参** `action: (inout [String: Any]) -> Void`，体内 `action(&map)` 仅限本方法
- **系统 / C API**：`SecItemCopyMatching(…, &item)`、`uname(&info)`（非 `ko_*`）
- **局部 var 自变**：`var map = …; map["k"] = v`（未跨方法传 `&`）

### 2.4 适用文件与自检

`KoBusiness` / `KoWebScript` / `KoWebSetup` / `KoIAP` / `KoData` 交付前**必须**零 `inout` 形参、零 `ko_*(&var)`：

- `rg 'func ko_.*inout' <File>.swift` 无匹配（闭包 `(inout …) -> Void` 参数除外）
- `rg 'ko_\w+\([^)]*&' <File>.swift` 无匹配
- `as?` 绑定传参用 `guard let`，无 `name!` 进 `ko_*` 调用
- 门禁：`koast_validate` 的 `inout_param` / `inout_call`（见 [koast-friendly.md](koast-friendly.md) §阶段 1.5）

---

## 三、字符串处理约束


| 禁止                 | 原因            | 替代                                 |
| ------------------ | ------------- | ---------------------------------- |
| `**\(...)` 字符串插值** | 编译期融合，不利于分段处理 | `String(format:)` / `+` / `joined` |
| 字面量直接用插值           | 同上            | 直接赋值或 format                       |


**字符串规则**：

- 如果是字面量 → 直接赋值
- 如果需要拼接 → 用 `String(format:)` 或 `+`
- 禁止使用 `\(...)` 插值

---

## 四、闭包与调用约束


| 禁止                            | 原因                 | 替代                       |
| ----------------------------- | ------------------ | ------------------------ |
| **闭包内裸调 `ko_*()`**            | 逃逸/存储闭包要求显式 self   | 闭包内写 `self.ko_*()`       |
| **方法引用数组** `[self.ko_a, ...]` | 调用点 sync 失败        | `append { self.ko_a() }` |
| **变量保存方法名动态调用**               | 包括数组、字典等           | 直接调用或 switch             |
| **把方法作为参数传递**                 | 调用点无法追踪            | 闭包包装或直接调用                |
| **逃逸闭包捕获 `inout` 参数**          | Swift 编译失败           | 先 `var draft = arg` 写 draft，末 `arg = draft` |
| **逃逸闭包捕获局部 `var` 字典**（`[String: () -> Void]` 等） | 同上（inout 或可变捕获） | 用 `*Draft` 副本 + 同步回写          |
| 薄包装 `let work={}; work()`     | 无实质结构              | 任务队列有真实分支                |
| `deinit` 内使用 `[weak self]`    | deinit 时 self 必然存在 | 直接使用 self                |


### 闭包内 self 规则

**方法体内直接调用**：`ko_xxx()` 即可，**不需要** `self.`。

**闭包体内**（逃逸/存储闭包）才 **必须** 写 `self.`：

- `jobs.append { ... }`
- `DispatchQueue.main.async { ... }`
- IIFE `{ ... }()`
- 网络/completion 回调

```swift
// ✅ 方法体内：不需要 self
ko_iapPurchaseStartOrder(data, logUUid: traceId, callback: callback)

// ❌ 闭包内裸调
jobs.append { ko_set("k", v) }

// ✅ 闭包内
jobs.append { self.ko_set("k", v) }

// ✅ 防止循环引用
DispatchQueue.main.async { [weak self] in
    guard let self else { return }
    self.ko_loginSetupUI()
}
```

**注意**：类型推断无法确定时，需要指定好类型，尤其是闭包。

### guard / 函数类型 / IIFE 语法

| 禁止 | 替代 |
|------|------|
| `guard cond else { flag = true }` 后 **继续执行**（无 return/throw） | else 内 `return`/`throw`，或改 `if let` |
| `(A, B, C) -> T` 当需要 **单个 tuple 参数** | `((A, B, C)) -> T` |
| `stmt()` 下一行 `{ … }()` | `({ … })()` 避免 trailing closure 误解析 |

---

## 五、拆分与重构禁止项


| 禁止                    | 说明                                 |
| --------------------- | ---------------------------------- |
| **简单地将代码搬移到新函数**      | 必须实质重构                             |
| **简单地拆分出局部变量**        | 无CFG差异                             |
| **`_ = expr` / `let _ = expr` 丢弃结果** | 纯表达式会被 DCE；有副作用调用也不得把弃值写法计作重构差异（`discard_binding`） |
| **无副作用计算岛** | 新增变量、算术、分支、循环的结果仅在该代码块内部流转，未影响业务可观察结果；整段可被 DCE（`dead_computation_island`） |
| **常量 opaque predicate / 恒真恒假门闩** | 禁止 `Int.min` 比较、固定 magic number、`Mix/Acc/Li`、`__g/__a/__q/__tail` 模板等伪 CFG（`new_opaque_predicate`） |
| **新增 `MemoryLayout` 混淆计算** | 仅制造源码噪声，禁止作为重构策略（`new_memory_layout`） |
| **C10 / E10 策略** | C10 无副作用死分支、E10 等值指针 probe 均可能被 Release 优化整体删除，已停用 |
| **改动 baseline 已有局部变量名** | 如 `uuid`→`traceId`、`cb`→`purchaseCallback`；脚本 `local_var_rename` 一票否决 |
| **简单地展开代码**           | 无指令差异                              |
| **几行代码拆分成大量方法**       | 过度拆分                               |
| **按行号切块**             | 无语义支撑                              |
| **空方法重构**             | 方法为空就不要重构                          |
| **简单地把多行代码拆成方法调用**    | 必须有实质变换                            |
| **while↔for 同构变换**    | 编译后循环结构一样，无效                       |
| **switch↔if-else 同构** | 编译后分支结构一样，无效                       |
| **guard↔if 简单反转**     | 脚本含 guard↔if 归一化，骨架 100% 相同 → 判为抄录 |
| **遍历+按索引分支的各种写法**     | while+switch和for+if本质相同            |

### 可观察数据流硬约束

每段新增计算都必须参与 baseline 已有业务数据流。若一段代码删除后，方法的返回值、`inout`/属性/集合写入、`ko_set`、UI/SDK/IO 调用及其参数、异步回调结果均不变化，则该段属于**无副作用计算岛**，无论有多少层 `if`/`while`/闭包都一票否决。

禁止通过改变量名、改 magic number、增加循环层数或把最终丢弃改成另一个局部变量来规避检测。源码行数、分支数和骨架差异不能证明二进制差异；必须以 Release 优化后仍连接业务可观察数据流为准。


### 拆分方法条件

允许新增 `ko_*` 子方法（**无单文件数量上限**），但须满足质量门槛，禁止过度拆分：


| 条件     | 要求                            |
| ------ | ----------------------------- |
| 子方法体   | ≥8 行，或含 switch/guard 链 ≥2 级（禁止 1–3 行薄壳仅调 `ko_*`） |
| 新子方法参数 | **≤3**，且不含 inout              |
| 拆分位置   | 语义接缝（阶段/数据形态/线程），**禁止**按行号 Part/Step 切块 |
| 命名     | **`ko_{FileStem}{Name}`**（如 `KoBusiness.swift` → `ko_KoBusinessAssembleHeaders`）；禁 Part1/Step2/Helper |
| 父方法    | 拆分后仍保留编排，不得沦为仅调子方法的薄壳（原 ≥15 行时） |


**≥4 行方法**：**体内实质重构**（CFG/调用图/数据流须变）；按 [strategy-catalog.md](strategy-catalog.md) 选 combo，**禁止**与 baseline 骨架相同。短方法优先 catalog 中 B/D 紧凑配方，**不得**因行数少而原样保留；仅在满足 §拆分方法条件 时才允许拆出 `ko_*` 子方法。

**≤3 行极短方法**：**尽可能不保留原样**——优先通过文件级重组（删/合/吸收/交叉重分配）改变调用图位置；仅当变换空间确实为零时才例外，且 `unchanged_method_ratio` 全局须为 0。详见 refactor-strategies.md §形态 B。

**短方法群（≥3 个同形态 <10 行方法）**：**必须文件级批量重组**——合并到调度表 / 逻辑吸收 / 交叉重分配（见 refactor-strategies.md §形态B）。**禁止**逐个原地 guard↔if 微调（实测跨 run 趋同 >0.85）。

---

## 六、命名约束


| 禁止                         | 说明                   |
| -------------------------- | -------------------- |
| **局部变量带 ko_ 前缀**           | 前缀仅用于方法和类属性          |
| **改动 baseline 已有局部变量绑定名** | `let`/`var`/`guard let`/`if let` 绑定须保留原名（如 `uuid`、`cb`）；可消除绑定做结构性重构，禁止仅更名 |
| 载体变量名 `route/flag/phase` 等 | control-flow pass 专责 |


**载体变量名黑名单**：`route`, `flag`, `flags`, `phase`, `stage`, `lane`, `gate`, `tick`, `kind`, `slot`

---

## 七、KVC / Selector / 动态调用禁止


| 禁止                              | 说明            |
| ------------------------------- | ------------- |
| **新增 `NSSelectorFromString`**   | 已有的保留         |
| `**setValue:forKey:` 设置属性**     | 使用直接属性访问      |
| `**valueForKey:` 等 KVC**        | 使用直接属性访问      |
| `**#selector(Class.function)`** | 避免跨类 selector |


**Selector 规则**：

- `#selector(name)` 的方法尽量不要搬到其他类
- 需要时可以把处理方法挪动过来，保持同类

---

## 八、集合类约束


| 禁止                            | 说明                  |
| ----------------------------- | ------------------- |
| **append 逐个追加改成字面量赋值**        | 保持原有增量构建方式          |
| `**map["x"]=y` 改成 `= [...]`** | 保持原有增量构建方式          |
| 浮点型字面量集合取值用其他类型               | **必须** `as! Double` |


```swift
// ❌ 禁止
let dict: [String: Any] = ["x": 1.0, "y": 2.0]
let val = dict["x"] as? Float  // 会崩溃

// ✅ 正确
let val = dict["x"] as! Double
```

---

## 九、`ko_set` 与 Bootstrap 约束


| 规则                  | 说明              |
| ------------------- | --------------- |
| **禁止改 `ko_set` 键名** | 键名与写入时机须与基线一致   |
| **保留 bootstrap 注释** | `ko_set` 旁须保留注释 |
| **ko_set 顺序**       | 最终执行顺序与基线一致     |


---

## 十、SDK 锚点保护（最高优先级）

以下路径重构后必须仍能正确触发，否则导致 **ATT 弹窗不出现**。


| 场景                         | 要求                                            |
| -------------------------- | --------------------------------------------- |
| **ATT 授权**                 | completion 内必须同步执行 Adjust 启动逻辑                |
| **禁止新增** `ko_adjustLaunch` | 不要把 launch closure 体拆成独立方法                    |
| `**ko_registerAnalytics`** | FB 与 Adjust 保持同方法内顺序调用                        |
| **Adjust delegate**        | `cfg?.delegate = self` 与 `appDidLaunch` 同一方法内 |
| **needsRegister 门控**       | 参数不得改                                         |


---

## 十一、注释与文档约束


| 规则                | 说明                           |
| ----------------- | ---------------------------- |
| **保留原有注释代码**      | 包括被注释掉的代码                    |
| **单行注释跟随代码**      | 删除/合并代码时，其上方的单行注释也要一起处理，禁止悬空 |
| **不需要添加代码级别注释**   | 禁止解释代码的注释                    |
| **给新增方法加一行注释**    | 简要说明用途                       |
| **禁止使用中文**        | 除了注释里面，如确实需要文案都用英文           |
| **禁止生成文档**        | 不要生成 README 等                |
| **禁止 print 打印日志** | 没必要                          |


---

## 十二、control-flow 专责（ai-refactor 禁止）

以下写法由 `script-micro-refactor` 的 `control-flow` pass 处理：


| 禁止写法                                                  | 原因                      |
| ----------------------------------------------------- | ----------------------- |
| `var route = 0; if cond { route = 1 }; if route == 1` | Int carrier dispatch    |
| `var flags = 0; flags                                 | = 1; if flags & 1 != 0` |
| 仅为差异而 `if` ↔ `switch` 互改                              | control-flow pass 会做    |
| `phase/step/lane/route` 等 + `while`                   | S-循环族滥用                 |


---

## 十三、配额限制 vs 禁止族（两套规则，勿混）

| 机制 | 粒度 | 触发 |
|------|------|------|
| **禁止族 `forbidden_family`** | **每文件随机 3 族**（`run.py` variation-seed 派生；**脚本写入**文件头 `// forbidden:`） | **本文件**禁用的族 — **任一方法**命中即 FAIL |
| **配额 `*_quota`** | **全文件**计数 | 某手法用太多（如三元密集 ≤6 **个方法**） |

**禁止族 ≠ 配额**：抽到「三元表达式密集」时，**每个**含 ≥2 个 `??`/`? :` 的方法都 FAIL，与全文件 ≤6 的配额无关。

**三元计数（脚本权威）**：只计 `??` 与 `? :`；**不计** optional call `foo?()`、optional chain `foo?.bar`。

**if-let 禁止族**：仅 **comma 链** `if let a, let b`；单条 `if let` / `guard let` 不受此族约束。

**子方法提取禁止族**：相对 baseline **新增 >4 个** `ko_` 子方法才报（非任意 1 个 helper）。

prompt compact 模式会注入禁止族名 + 一行检测标准；完整说明见 `run.py` `FORBIDDEN_FAMILIES` 或 `--verbose-prompt`。

---

## 十三（续）、全文件配额数字

| 规则                       | 限制                |
| ------------------------ | ----------------- |
| **S-循环族**                | 全文件 **≤ 2** 个方法   |
| `switch` + `fallthrough` | ≤ 3               |
| `while` / `for` 索引循环     | 各 ≤ 2             |
| 单策略上限                    | **≤ 5** 个方法（通用上限） |
| 闭包包裹单调用                  | **≤ 2** 个方法       |
| IIFE / nil+! / prep-exec | 各 **≤ 4** 个方法（nil+! 脚本上限 **6**）     |
| 数据表/逐行构建                 | **≤ 5** 个方法       |
| switch-case 全面调度         | **≤ 6** 个方法       |
| 三元表达式密集（≥2个三元/方法）        | **≤ 6** 个方法       |
| 不同策略编号                   | 方法数 ≥10 时至少 6 种   |


---

## 十四、异步与线程约束


| 禁止                          | 说明       |
| --------------------------- | -------- |
| **复杂多线程并发重构**               | 保持原有线程模型 |
| **dispatch_group、信号量等复杂同步** | 避免复杂同步机制 |
| **改变异步语义**                  | 回调时序不变   |


**闭包异步注意**：

- 封装新逻辑时，局部变量异步回调要警惕
- 可能回调判断 self 为空 return 了

---

## 十五、逻辑等价约束


| 类别        | 检查点                             |
| --------- | ------------------------------- |
| G1 退出标志   | `while done` + `handler`：须退出标志或循环末兜底（含 `#if DEBUG`） |
| 控制流       | `guard` 早退是否漏做原版仍做的副作用          |
| Optional  | 解包与 `??` 失败路径一致                 |
| 异步        | `[weak self]` 回调跳过与否一致          |
| 字典/键      | `ko_set` / `ko_getHost` 键名与写入时机 |
| Bootstrap | `ko_set` 有注释；顺序与基线一致            |
| 字符串       | **运行时结果**与基线一致                  |
| 方法合并      | 逻辑表写清等价关系                       |


---

## 十六、质量保证要求

### 分段重构策略


| 方法长度             | 策略                                        |
| ---------------- | ----------------------------------------- |
| 短函数群（<10行×≥3同形态） | **文件级批量重组**（合并到调度表/逻辑吸收/交叉重分配）            |
| 短函数（<15行单独）      | **体内实质重构**（禁止与 baseline 相同；无「文件级合并可不改」豁免） |
| 中等函数（15-50行）     | 按逻辑块分段重构                                  |
| 长函数（>50行）        | 按语义段拆分，每段须有实质 CFG/数据流变换（勿按行号机械切块）                           |


---

## 十七、文件级自检清单

每文件重构后必须通过：

```markdown
- [ ] 无 `\(...)` 插值
- [ ] 无元组返回/参数
- [ ] 元组标签无 ko_ 前缀
- [ ] 未新增 inout 参数
- [ ] 无 `ko_*(&var)` 调用
- [ ] 无方法体内 enum
- [ ] 无新增 class/struct/enum
- [ ] 无方法引用数组或动态调用
- [ ] 闭包内 `ko_*` 有 `self.`（方法体内直接调用不需要）
- [ ] 闭包有 [weak self]（非 deinit）
- [ ] SDK 锚点方法形态符合要求
- [ ] `ko_set` 注释保留
- [ ] 局部变量无 ko_ 前缀
- [ ] 新增方法参数 ≤3
- [ ] S-循环族 ≤2
- [ ] 配额自检通过
- [ ] todolist 所有方法都处理完成
- [ ] **每个 baseline `ko`_ 均已实质重构**（脚本 `baseline_method_copy` = 0；含 guard↔if 归一化+别名内联）
- [ ] 逐一核对功能点、输入输出与副作用
```

---

## 参考链接

- 策略启发：[refactor-strategies.md](refactor-strategies.md)
- 检查流程：[refactor-review.md](refactor-review.md)
- inout 标准：本文 §二（copy-mutate-return / 返回值链）
- KoAst 约束：[koast-friendly.md](koast-friendly.md)

