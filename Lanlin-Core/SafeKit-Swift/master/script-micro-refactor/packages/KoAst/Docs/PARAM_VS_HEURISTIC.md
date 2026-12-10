# Params 参数修改方案对比：显式映射（V2）vs 启发式（Legacy）

本文对比 KoAst **当前 params 参数修改方案**（规划期显式 `argumentMapping` + AST 调用点同步）与 **之前的启发式方案**（`KoParamCallArgumentBuilder` 现场推断）的差异与收益。

相关设计文档：[PARAM_CALLSITE_V2.md](./PARAM_CALLSITE_V2.md)

---

## 总体对比

| 维度 | 之前（启发式 / Legacy） | 现在（规划表 + V2 AST） |
|------|------------------------|-------------------------|
| **何时决定怎么改** | 改完签名后，在调用点**现场猜** | **改签名当时**就写入 `argumentMapping` |
| **调用点改写依据** | `KoParamCallArgumentBuilder`（4000+ 行规则） | `KoArgumentMapper` + `KoParamOriginalCallBinder` 按表执行 |
| **改代码方式** | 正则、UTF-8 偏移贴片、字符串替换混用 | SwiftSyntax `FunctionCallExpr` visitor |
| **映射失败** | 常回退到 `_` / `nil` / 魔数字面量 | 默认 `fail_on_unmapped_call`，不改或报错 |
| **可复现性** | 同一 seed 也可能因上下文猜测不同而出不同结果 | seed + plan 表 → 行为稳定、可审计 |

核心原则（摘自 V2 设计）：**凡涉及形参列表 ↔ 调用实参列表的变换，必须以语法树为唯一真相来源。**

---

## 之前：启发式方案在做什么

### 1. 调用点「猜」实参（`KoParamCallArgumentBuilder`）

改完声明后，对每个 `ko_*()` 调用做大量推断：

- 按 label / 变量名 / 位序绑定实参
- `callNeedsSync` 判断要不要动
- `rewriteCall` 按当前声明重排、补参
- `patchDictionaryBindingMismatches`：类型不对就「修」（如 `bundle: 0` → `bundle: progress`）
- `recoverExpression`：从 enclosing 形参、if let、局部名里「捞」表达式
- `remapByVariableName` / `remapByLabeledArgumentOrder`（regroup 阶段）

本质是：**没有一张「这次改了什么」的表，只有「看着当前 AST 像什么就猜什么」。**

### 2. 非 AST 的文本/正则路径

| 旧模块 | 问题 |
|--------|------|
| `KoCallSiteReplacementApplier` | UTF-8 偏移写回，格式化后易错位 |
| `KoParamUseStorageChannel` | 正则给 `ko_get`/`ko_set` 硬塞 label |
| `KoRegroupCallSiteRewriter` | 全文 `range(of:)` 替换调用 |

典型后果：

- `ko_set(..., nil)` 被当成「删键」语义
- `op: 3`、`"F1"` 等魔数占位
- 调用出现 `_` 实参
- regroup 后调用对象改错

### 3. 失败时的「兜底哲学」

猜不到就**尽量改点什么**，而不是停下来：

- 用 `nil`、`_`、随机字面量填空
- 多轮 sync（最多 6 轮）碰运气
- regroup 后再用 patch 规则擦屁股

在 batch 里表现为：**能编译过关的 seed 多，但偶发诡异调用（如 `service: typeName, service: typeName`）要靠后续 patch 修。**

---

## 现在：参数修改方案在做什么

### 1. 规划期：先记表，再改声明

`params` 分四步（流水线里顺序固定）：

```
wrap → rename → augment → shuffle
```

每步 `KoParamTransformPlanner` 产出 `KoParamTransformPlan`，并立刻 `withRecordedArgumentMapping()`，生成 **`KoParamArgumentMapping`**：

```swift
// 每个新形参对应一条明确动作
.forward(originalName: "controller", optionalAtCallSite: false)
.syntheticLiteral("\"32\"")
.bundle(sources: ["enable", "type"], kind: .tuple)
```

同时记录：

- `outputOrder`：新签名实参顺序
- `labelRemap`：旧 label → 新 label（rename 专用）
- `kind`：`.augment` / `.rename` / `.shuffle` / `.wrap` / `.syncSignature` / `.newWrapper`

**改签名和「调用点该怎么跟」在同一次规划里绑定**，不再事后猜。

### 2. 同步期：按表执行，不靠猜

调用点改写主路径：

```
KoCallSitePlanCatalog
  → KoCallSiteV2Rewriter / KoCallSiteFunctionCallRewriter
    → KoArgumentMapper.mapMappedCall / mapSyncCall
      → KoParamOriginalCallBinder.bind（只绑增参前的 originalParams）
```

原则（`KoParamArgumentMapping.swift`）：

> 规划期记录的显式实参映射；调用点 sync **按表执行**，不做 `patchDictionaryBindingMismatches` 推测。

有 `argumentMapping` 时走 `usesExplicitArgumentMapping`，**优先表驱动**；表失败且开了严格模式则**不回退**启发式。

### 3. 配置默认收紧（`ko_ast_config.json`）

```json
"use_ast_only_call_rewrite": true,
"disable_regex_param_use_channel": true,
"fail_on_unmapped_call": true,
"disable_legacy_call_fallback": true
```

含义：

- regroup 不用文本替换调用
- param_use 模板不走 `ko_get` 正则
- 映射失败 → CI/validate 可失败
- mapper 失败 → 不回退 `KoParamCallArgumentBuilder` 大杂烩

### 4. 启发式仍保留，但角色变了

`KoParamCallArgumentBuilder` 还在，主要用于：

- **regroup 路由 sync** 的修补层（`patchDictionaryBindingMismatches`、重复 label 修复等）
- `disable_legacy_call_fallback: false` 时的旧路径兼容
- wrap bundle 等与声明改写共享的逻辑

这是**兜底修补**，不是主路径。典型例子：`ko_scriptUnregister` 在重复 `service:` 时，显式映射 + 类型消歧 + regroup patch 分层处理，将 `service: service` 修成 `from: controller`。

---

## 好处（为什么换方案）

### 1. 确定性 & 可复现

| 之前 | 现在 |
|------|------|
| 同一调用在不同 pass 里可能被不同规则改 | seed + `argumentMapping` 固定「谁 forward、谁填字面量」 |
| 难查「为什么这行变成 `service: 2`」 | 可查 plan 里 `actions["typeName"]`、`labelRemap` |

batch 用分钟 seed，**同一 seed 应得到同一套映射决策**（再配合 validate）。

### 2. 失败可见，而不是静默产坏代码

- **之前**：猜不到 → `nil` / `_` / 错 label，**常常仍能编译**，运行时才崩。
- **现在**：`fail_on_unmapped_call` → sync 报 `KoArgumentMapper.Failure`，validate 可拦。

启发式容易「改得像对了」但语义错了；显式映射 + validate 倾向在 transform 阶段暴露。

### 3. 语义正确性更好

| 场景 | 启发式常见问题 | 显式映射 |
|------|----------------|----------|
| augment 增 synthetic | 随机字面量、位序错 | `.syntheticLiteral` 规划期定好 |
| rename label | 旧 label 被新形参「抢」走 | `labelRemap` + `recordForward` |
| 可选形参 | 误删或误补 | `optionalAtCallSite` 记录 |
| 完整转发 | 误跳过 sync | `isCompleteParameterForward` 精确判断 |
| regroup 后签名变化 | 文本替换错位 | `syncSignature` + catalog AST sync |

### 4. 架构更清晰：规划 / 执行分离

```
Planner（改什么）  →  argumentMapping（怎么映射）
                         ↓
DeclRewriter（改声明）  +  CallSiteRewriter（改调用）
                         ↓
Validator（门禁）
```

启发式把「规划、绑定、修补、字面量生成」全塞在 `KoParamCallArgumentBuilder`，改一处容易牵动全局。现在 **mapper 薄、表厚**，单元测试可以只测 `recordAugment` / `mapMappedCall`。

### 5. 与 regroup / func-wrapper 统一

同一套 `KoCallSitePlanCatalog` 服务：

- params 四阶段
- regroup 搬迁后的 `syncSignature`
- func-wrapper 的 `.newWrapper` 映射

不再为 regroup 单独维护一套文本替换规则。

### 6. params 分阶段 batch 更可控

`rename_batch` / `augment_batch` / `shuffle_batch` 各自有抽取比例和下限（如 `min_augment_per_run: 5`），避免一次 `full` 改太多方法、sync 爆炸。旧版「一次性 full params」更难调试。

---

## 仍要注意的边界

当前是 **「表驱动为主 + 启发式修补为辅」**，不是完全零启发式：

1. **Synthetic 字面量**仍用 `KoParamLiteralDefaults.literalForCallFill` 按类型生成，不是从业务语义推导。
2. **Regroup routing sync** 在映射失败时仍会用 `patchDictionaryBindingMismatches`、`recoverExpression`（progress view、`from: controller` 等）。
3. **Planner 防冲突**（如 closure label 与 synthetic label 互斥）是规划层修复，属于新一代规则，不是旧调用点猜测。
4. 文档 Phase 4 仍写「params 子命令建议在流水线中保持关闭」——说明 params 全量放开前还要靠 validate 门禁。

---

## 代价澄清：「全覆盖」指什么？

### 映射表确实是按方法生成的

每个 `ko_*` 方法在规划期走：

```
KoParamTransformPlanner → KoParamTransformPlan → KoParamArgumentMapping.record(from: plan)
```

表里的内容是**推导出来的**，例如 augment 后对每个新形参：

- 原参 → `.forward(originalName: …)`
- synthetic → `.syntheticLiteral(…)`
- wrap bundle → `.bundle(sources: …)`

所以**不是**要为每个方法手写映射表。

### 那「必须覆盖全部分支」指什么？

指的是 **框架代码里的分支**，分两层：

#### 1. 生成侧（`record*`）要覆盖 planner 的所有变换形态

| 分支 | 对应 recorder |
|------|----------------|
| wrap / rename / augment / shuffle | `recordWrap` / `recordRename` / `recordAugment` / `recordShuffle` |
| regroup 后的 syncSignature | `recordSyncSignature` |
| func-wrapper newWrapper | `recordNewWrapper` |

若 planner 新增一种改签名方式，但 `record(from:)` 没有对应分支 → **整张表缺项或为空**，调用点 sync 无从按表执行。

#### 2. 执行侧（`mapMappedCall`）要覆盖「表 + 每个调用点 AST」的组合

表是**按方法一份**，但 sync 要扫**该方法的所有调用点**。同一张 `.forward(originalName: "controller")` 在不同调用点上：

- 调用里已有 `controller:` 实参 → 通常能绑上
- 调用里没有，要靠外层形参 / `if let` / 局部变量 → **表本身不知道这些上下文**，要靠 `KoParamOriginalCallBinder` + `resolveForwardedArgument` +（失败时）`recoverExpression` 等逻辑

`mapMappedCall` 绑不上时会报明确失败，例如：

```swift
Failure(methodName: ..., paramName: ..., reason: "missing forwarded argument")
Failure(..., reason: "missing closure argument")
Failure(..., reason: "incomplete bundle sources")
```

严格模式（`fail_on_unmapped_call`）下**不会**像启发式那样用 `nil`/`_` 糊过去。

#### 3. 消费路径也是分支

同一份 plan 会出现在多条链路里：

- params 调用点 sync（`KoCallSiteFunctionCallRewriter`）
- regroup 路由 sync（`KoRegroupRoutingCallArgumentSync`）
- wrap 的 bundle（仍部分走 `rewriteCall`）

每条链路的调用形态不同；**表驱动主路径覆盖不全时**，才保留 `patchDictionaryBindingMismatches` 等启发式修补（如 seed `16-14` 的 `service: service` → `from: controller`）。

### 和启发式的对比（为什么说这是「代价」）

| | 启发式 | 表驱动 |
|--|--------|--------|
| 每张表 | 无表，每次现场猜 | 按方法自动生成 ✅ |
| 猜不到时 | 用魔数/`nil` 继续改 | 默认失败或走修补层 |
| 扩展成本 | 在 4000 行 builder 里加一条猜规则 | 在 `record*` **或** binder/recover **或** 修补层里加**确定性**规则 |

所以更准确的说法是：

> **代价不是维护 N 张手工表，而是 `record` + `map` + 各消费路径的框架逻辑必须追上 planner 和真实调用形态；追不上就 fail 或还得靠启发式兜底。**

当前仍是「表驱动为主 + 启发式修补为辅」的混合态，regroup 等边缘场景就是典型例子。

---

## 数据流（简图）

```mermaid
flowchart TD
    subgraph plan [规划期]
        P[KoParamTransformPlanner]
        M[KoParamArgumentMapping.record]
        P --> M
    end

    subgraph transform [变换期]
        D[声明改写 DeclRewriter]
        C[调用点改写 CallSiteRewriter]
        M --> D
        M --> C
    end

    subgraph exec [执行]
        AM[KoArgumentMapper]
        OB[KoParamOriginalCallBinder]
        C --> AM --> OB
    end

    subgraph fallback [兜底 - 仅 regroup / legacy]
        H[KoParamCallArgumentBuilder.patch / recover]
    end

    AM -->|failed + legacy enabled| H
    AM -->|failed + strict| V[Validator 失败]
    OB --> OK[编译安全输出]
```

---

## 关键源码索引

| 模块 | 路径 | 职责 |
|------|------|------|
| 映射表定义 | `Transforms/KoParamArgumentMapping.swift` | 规划期 `record*`、调用期 `resolveLabeledParam` |
| 映射执行 | `Transforms/KoArgumentMapper.swift` | `mapMappedCall` / `mapSyncCall` |
| 原实参绑定 | `Transforms/KoParamOriginalCallBinder.swift` | 只绑 `originalParams` |
| 规划器 | `Transforms/KoParamTransformPlanner.swift` | wrap/rename/augment/shuffle + label 冲突处理 |
| 启发式（Legacy） | `Transforms/KoParamCallArgumentBuilder.swift` | 调用点推断、patch、recover |
| 调用点 V2 | `Rewriters/KoCallSiteFunctionCallRewriter.swift` | 表驱动优先，legacy fallback |
| Regroup sync | `Regroup/KoRegroupRoutingCallArgumentSync.swift` | 显式映射 + patch 修补 |
| 配置 | `Resources/ko_ast_config.json` → `call_site_v2` | 严格开关 |

---

## 一句话总结

**之前**：改签名后，用 4000 行启发式 + 正则/文本在调用点「猜」实参，猜错就用 nil/魔数糊上。

**现在**：改签名时就把「每个形参怎么映射」记进 `argumentMapping`，调用点用 AST + 表严格执行；猜不到的默认失败而不是乱改。

**收益**：可复现、可测试、可门禁、少 silent bug。

**代价**（澄清）：映射表本身是**按方法规划自动生成**的，不需要手写每张表。真正要「全覆盖」的是 **`record*` 生成逻辑 + `mapMappedCall` 执行逻辑**——凡 planner 能产出的变换形态，以及凡调用点可能出现的绑定形态，都必须有明确规则；否则严格模式下会 `.failed`（如 `missing forwarded argument`），只能回退启发式修补。详见下文「代价澄清」。
