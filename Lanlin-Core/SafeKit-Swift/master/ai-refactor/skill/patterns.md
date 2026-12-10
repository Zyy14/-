# 重构变换参考（精简）

> **规划主入口**：[strategy-catalog.md](strategy-catalog.md)（A×B×C×D×E×F×G combo）。  
> 本文件保留：①真假变换判据 ②旧版变换族概览（与脚本 streak 对照）③字符串硬规则 ④禁止写法 ⑤Pxx 编号速记（历史引用）。  
> - 原理 / 防趋同：[refactor-strategies.md](refactor-strategies.md)  
> - 硬约束 / 配额：[refactor-requirements.md](refactor-requirements.md)  
> - 横向多样性：[horizontal-diversity.md](horizontal-diversity.md)

---

## 一、真变换 vs 假变换


| 假变换（❌ 编译后几乎相同）        | 真变换（✅ 编译后真正不同）   |
| ---------------------- | --------------- |
| 重命名变量 / 格式化换行          | 改变分支数量 / 嵌套深度   |
| 提取无意义局部变量              | 改变循环结构（本质变）     |
| `_ = expr` / `let _ = expr` 丢弃结果 | —                  |
| 无副作用局部计算岛 / opaque predicate | —                  |
| `while↔for` 同构          | 改变调用深度 / 调用图    |
| `switch↔if-else` 同构     | 改变 return 点数量/位置 |
| `guard↔if` 简单反转         | 改变数据结构选择        |
| 固定模式字符串变换              | **改变方法边界与职责**   |


> ⚠️ 脚本含 `guard↔if` 归一化 + `switch↔if-chain` 归一化 + trivial 别名内联：仅做这些改动 → 归一化后骨架与 baseline 相同 → 判 `baseline_method_copy`。

---

## 二、变换族概览（启发方向，非逐条清单）


| 族 | 方向 |
|----|------|
| A 控制流 | 多级 guard 链、switch optional、嵌套 switch（**禁** Int carrier / 位标志 dispatch，见 control-flow 专责） |
| B 数据遍历 | 先收集再处理、compactMap/reduce 链、stride 反向、双索引读写、增量 dict 构建 |
| C 循环（稀缺） | phase 状态机 / while 索引 / for-in —— **整文件 ≤2**，优先用 B 替代 |
| D 闭包分发 | prep 局部 + 真实门控、Optional 闭包解析、闭包内批量写 map、直接 switch 分发 |
| E 算法/内存 | `withUnsafe*`、CCCrypt 块重组、API 替换链、JSON/Data 分段管线 |
| F 异步/拆分 | 回调链拆段、成功/失败双路径、prep-exec 分离、捕获列表改写 |
| G 编排 | 管线编排入口（3–6 行顺序调子方法）、消息名 switch 路由 |
| H UIKit/ObjC | AssociatedObject 惰性安装、约束增量激活、视图层级分步组装、swizzle 后置清理 |
| I 任务编排 | IIFE 求值、任务队列 append→drain、闭包管道、Bool 步进早停、prep/exec 分离 |
| J 函数体内微结构 | 局部中间变量链、Optional map 链、字典默认值链、userInfo 分段提取、同步后置 tail |
| K 字符串构建 | 片段数组 joined、条件追加 join、map→joined、reduce 累加、`String(format:)`、槽位数组 |


> **方法体内架构模式**（策略字典 / 命令队列 / 职责链 / 装饰器 / 状态闭包等闭包实现）见 refactor-strategies.md ★★ 节——差异度最大，优先考虑。

---

## 三、字符串构建（KoAst 硬约束）


| 允许                             | 禁止                         |
| ------------------------------ | -------------------------- |
| `"a" + b + "c"`                | `"a\(b)c"` **`\(...)` 插值** |
| `parts.joined(separator: "")`  | `"\(name)=\(value)"`       |
| `String(format: "%@%@", a, b)` | 多行 `"""…\(...)…"""`        |
| `reduce(into: "") { $0 += x }` |                            |


> 原因：插值编译期融合为单一表达式，不利于后续 KoAst / 字符串分段处理。动态段作参数传入，格式串保持静态字面量。**片段顺序、分隔符、条件 append 须与原版结果一致。**

---

## 四、禁止写法

**control-flow 专责（ai-refactor 禁止 · 留给 `script-micro-refactor` 随机改写）**

- `var route = 0` → 分支 `route = N` → `if route == N` / `switch route`
- `var flags = 0` + `flags |=` + `if flags & …`
- 仅为 obfuscation 的 `if` ↔ `switch` 对调
- 载体名含 `route/flag/phase/stage/lane/gate/tick/kind/slot` + `while`

**假多样性（禁止）**

- **`_ = expr` / `let _ = expr`**（`discard_binding`）：纯表达式会被 DCE；有副作用调用也不得把弃值写法计作重构差异
- **无副作用计算岛**（`dead_computation_island`）：局部变量、算术、分支、循环、闭包只在内部流转，未改变业务返回值、状态写入、调用参数或回调结果
- **常量 opaque predicate / `MemoryLayout` 混淆**：固定 magic number、`Int.min` 门闩、`Mix/Acc/Li`、`__g/__a/__q/__tail` 模板均禁止
- **`typealias`**（`typealias`）：编译期别名，无 CFG/调用图差异
- `phase` 改名 `step/lane/route`（同属 S-循环族）
- `fallthrough` 每方法一个 / `switch optional` 与 `if let` 浅层对调
- `guard true` / `gates=(a:true,b:true)` 无 CFG 意义
- `let work = {}; work()` 薄包装（须有实质结构）
- `jobs = [self.ko_a, self.ko_b]` 方法引用数组（改 `jobs.append { self.ko_a() }`）
- 方法体内 `enum`（用字符串表 + switch 或 guard 链）
- **`\(...)` 字符串插值**

---

## 五、配额

> 全部配额（S-循环族 ≤2、switch/三元 ≤6、闭包包裹 ≤2、IIFE/prep-exec/nil+! ≤4、数据表 ≤5、单策略 ≤5、≥10 方法时 ≥6 种）见
> **[refactor-requirements.md §13](refactor-requirements.md)**（脚本 `*_quota` 门禁权威来源），此处不重复。

---

## 六、编号速记（脚本提示/其他文档里出现的 Pxx）

> 仅为让历史引用可读，**不是要你套用**：


| 编号 | 含义 |
|----|------|
| P27 | API 替换链（`padding(toLength:)` ↔ 手动 pad；⚠️ 易不等价，见 horizontal-diversity.md） |
| P33 | 管线编排入口（父方法 3–6 行顺序调子方法） |
| P50 | 任务队列 `var jobs:[()->Void]` append→drain（闭包内必须 `self.`） |
| P51 | 字符串任务表 `for s in plan { switch s … }`（禁局部 enum） |
| P55 | prep-exec 分离（`let ctx=…; let exec={…}; exec()`） |
| P60 | 字符串 guard 链（替代 Outcome enum） |


---

## 参考

- **combo 目录**：[strategy-catalog.md](strategy-catalog.md)
- 灵感与防趋同：[refactor-strategies.md](refactor-strategies.md)
- 硬约束/配额：[refactor-requirements.md](refactor-requirements.md)
- 横向多样性：[horizontal-diversity.md](horizontal-diversity.md)
- 修复案例：[refactor-review.md](refactor-review.md) §六
- KoAst 兼容：[koast-friendly.md](koast-friendly.md)
