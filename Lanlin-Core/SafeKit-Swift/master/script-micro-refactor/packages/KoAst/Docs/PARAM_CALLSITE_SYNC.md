# Params 调用方参数同步 — 实现说明

本文档描述 `transform params` 如何**先保存方法形参信息**，再在 `sync-calls` 阶段按表改写全工程调用点实参。侧重当前代码路径（V2 AST + 显式 `argumentMapping`），与 [PARAM_CALLSITE_V2.md](PARAM_CALLSITE_V2.md) 的设计原则一致。

---

## 1. 总览

```
扫描声明 → Planner 产出 Plan → 记录 argumentMapping
        → 改方法签名（KoParamTransformRewriter）
        → sync-calls（KoCallSiteSyncPass）
              → 遍历 FunctionCallExpr
              → KoParamOriginalCallBinder 绑旧实参
              → 按 mapping.actions 输出新实参
```

**核心原则**：规划期把「旧形参 → 新形参」写成显式映射表；sync 阶段**按表执行**，不在调用点重新推测类型或魔数字面量。

流水线中 params 分四步（与 `transform-all.py` 一致）：

```
wrap → rename → augment → shuffle
```

每步结束后都会跑 `sync-calls`（augment / shuffle 为**逐方法**增量 sync，便于定位失败）。

---

## 2. 关键数据结构

### 2.1 `KoParamSpec` — 单个形参槽

文件：`Transforms/KoParamModels.swift`

| 字段 | 含义 |
|------|------|
| `label` | 外部 label（`_` 表示无 label） |
| `name` | 内部参数名 |
| `typeText` | 类型字符串 |
| `defaultValue` | 声明默认值或 synthetic 调用点字面量 |
| `isSynthetic` | 是否为规划期新增的合成形参 |
| `isClosure` | 是否为闭包形参 |
| `isInout` | 是否为 `inout` |
| `useStatements` | synthetic 时在方法体头部插入的模板行 |

### 2.2 `KoParamTransformPlan` — 单个方法的变换计划

| 字段 | 含义 |
|------|------|
| `methodName` | `ko_*` 方法名 |
| `originalParams` | **增参/改名/打乱前**的形参列表（sync 绑实参的基准） |
| `params` | **变换后**的形参列表（新签名） |
| `mode` | `.wrap` / `.augment` / `.syncSignature` 等 |
| `isStatic` | 区分 static / instance 重载 |
| `wrappedSourceParams` | wrap 时被聚合成 bundle 的源形参 |
| `argumentMapping` | 规划期记录的显式实参映射表（见下） |

Planner 产出 plan 后立即调用：

```swift
plan.withRecordedArgumentMapping()
```

实现于 `KoParamTransformPlan.withRecordedArgumentMapping()` → `KoParamArgumentMapping.record(from:)`。

### 2.3 `KoParamArgumentMapping` — 调用点输出表

文件：`Transforms/KoParamArgumentMapping.swift`

```swift
struct KoParamArgumentMapping {
    enum Kind { case augment, rename, shuffle, wrap(KoParamWrapKind), newWrapper, syncSignature }
    enum Action {
        case forward(originalName: String, optionalAtCallSite: Bool)
        case syntheticLiteral(String)
        case bundle(sources: [String], kind: KoParamWrapKind)
    }
    let kind: Kind
    let actions: [String: Action]      // 新形参 name → 动作
    let outputOrder: [String]          // 新调用实参输出顺序
    let labelRemap: [String: String]   // 旧 label → 新 label（rename）
}
```

| `Action` | 调用点行为 |
|----------|------------|
| `.forward(originalName, optional)` | 从旧调用绑定的 `originalName` 实参转发；`optional=true` 且调用未传则省略 |
| `.syntheticLiteral(text)` | 插入规划期确定的字面量（如 `"F1"`、`0`） |
| `.bundle(sources, kind)` | 将多个源形参实参聚合成 tuple / array / dict bundle |

`optionalAtCallSite` 在规划期根据**声明默认值**计算，不做运行时推测：

```swift
KoParamArgumentMapping.isOptionalAtCallSite(originalName:currentSpec:originalParams:)
```

### 2.4 `KoCallSitePlanCatalog` — 全工程调用点目录

文件：`Transforms/KoCallSitePlanCatalog.swift`

- `byName: [String: [KoParamTransformPlan]]` — 同名方法可能有多份（static / 多类型重载）
- `tupleMemberForwardIndex` — 规划期扫描 `let t = (label: expr, …)`，供 `bundle.surface` 等成员访问绑定时解析

调用 `ko_foo(...)` 时通过 `catalog.plan(for:call, methodName:)` 按实参个数、static 等选最匹配的一份 plan。

---

## 3. 规划期：保存形参与生成映射表

### 3.1 扫描方法声明

`KoParamMethodCollector` 遍历 `FunctionDeclSyntax`，收集为 `KoCollectedMethod`：

- 形参列表 → `[KoParamSpec]`
- `file`、`isStatic`、`localNames` 等

入口：`ParamTransformPass.collectMethods` / `KoCallSiteSyncPass.collectMethods`。

### 3.2 Planner 按 phase 产出 Plan

文件：`Transforms/KoParamTransformPlanner.swift`

| Phase | `mode` | `originalParams` | `params` 变化 |
|-------|--------|------------------|---------------|
| wrap | `.wrap(kind)` | 包装前常规形参 | 首参变为 bundle 容器 + 可选 closure |
| rename | `.augment`（rename-only 检测） | 改名前 | 仅改外部 label |
| augment | `.augment` | 增参前 | 插入 1+ synthetic 形参 |
| shuffle | `.augment`（shuffle-only 检测） | 打乱前 | 常规形参重排（closure 保持末尾） |

每个 plan 经 `appendPlan` 时执行：

```swift
var resolved = plan.withRecordedArgumentMapping()
```

### 3.3 `record(from:)` — 按 mode 写映射表

文件：`Transforms/KoParamArgumentMapping.swift`

| mode | 记录函数 | `kind` | 典型 `actions` |
|------|----------|--------|----------------|
| augment（增参） | `recordAugment` | `.augment` | 旧参 `.forward`；新 synthetic `.syntheticLiteral` |
| augment（仅 rename） | `recordRename` | `.rename` | 全部 `.forward` + `labelRemap` |
| augment（仅 shuffle） | `recordShuffle` | `.shuffle` | 全部 `.forward`，`labelRemap` 为空 |
| wrap | `recordWrap` | `.wrap` | 非 closure → `.bundle`；closure → `.forward` |
| syncSignature | `recordSyncSignature` | `.syncSignature` | 已有参 forward；缺失参 syntheticLiteral |
| func-wrapper | `recordNewWrapper` | `.newWrapper` | 原参 forward + synthetic 字面量 |

**示例 — shuffle `ko_webHandleScript`**

```
originalParams: [vc, name, body]
params (打乱后):  [name, body, vc]   // 仅顺序变化

actions:
  name → forward(originalName: "name")
  body → forward(originalName: "body")
  vc   → forward(originalName: "vc")
outputOrder: ["name", "body", "vc"]
```

**示例 — augment 插入 synthetic**

```
originalParams: [vc, name, body]
params:         [info: Int, vc, name, body]   // info 为 synthetic

actions:
  info → syntheticLiteral("3")
  vc   → forward(originalName: "vc")
  ...
```

---

## 4. 声明改写（改形参列表）

`KoParamTransformRewriter` 访问 `FunctionDeclSyntax`：

1. 从 `KoCallSitePlanCatalog` 取当前声明对应的 plan
2. 替换形参列表为 `plan.params`
3. wrap 时在方法体头部插入 `unwrapStatements`
4. augment 时通过 `KoParamBodyInserter` 插入 `useStatements` 模板

写回前仅做 `formatRunnerBaseline`（空行、`?[` 等修补），不做全量 BasicFormat。

---

## 5. 调用点同步（sync-calls）

### 5.1 入口

| 场景 | 调用方式 |
|------|----------|
| params 每步结束 | `KoCallSiteSyncPass.run(paths:catalog: buildResult.catalog)` |
| augment / shuffle | 每个 plan 单独 `catalog = KoCallSitePlanCatalog(byName: [name: [plan]])` 再 sync |
| regroup 结束 / 独立命令 | `ko-ast transform sync-calls`，catalog 从当前源码索引重建 |
| `mode == .syncSignature` | `KoMethodSignatureIndex.buildCatalog` 从声明反推 `originalParams` |

### 5.2 遍历与改写

`KoCallSiteSyntaxSyncApplier` → `KoCallSiteFunctionCallRewriter`：

对每个 `FunctionCallExprSyntax`：

1. 解析被调方法名 `ko_*`
2. `catalog.plan(for:methodName:)` 选 plan
3. 若 `plan.argumentMapping != nil` → **`KoArgumentMapper.mapMappedCall`**
4. 否则若 `plan.mode == .syncSignature` → `mapSyncCall`
5. 失败且未禁用 fallback → `KoParamCallArgumentBuilder.rewriteCall`（遗留启发式）

配置 `fail_on_unmapped_call: true` 时，任何 `missing forwarded argument` 导致非零退出。

### 5.3 `mapMappedCall` 分派

文件：`Transforms/KoArgumentMapper.swift`

```
.rename / .shuffle  → buildMappedCallFromTable
.augment / .syncSignature / .newWrapper → buildMappedCallFromTable
.wrap               → mapWrapMappedCall（bundle 聚合走 rewriteCall）
```

### 5.4 `buildMappedCallFromTable` — 表驱动输出

```swift
// 1. 绑定：按增参前的 originalParams 从当前 call 提取实参
let bindings = KoParamOriginalCallBinder.bind(
    from: call,
    originalParams: plan.originalParams,
    plan: plan,
    labelRemap: mapping.labelRemap
)

// 2. 按 outputOrder 遍历新形参
for paramName in mapping.outputOrder {
    switch mapping.actions[paramName] {
    case .forward(let originalName, _):
        expr = resolveForwardedArgument(..., bound: bindings[originalName])
    case .syntheticLiteral(let text):
        expr = parseExpr(text)
    case .bundle(let sources, let kind):
        expr = wrapCallExpression(bundleSourceBindings(...), kind)
    }
    explicitArgs.append(makeCallArgument(for: spec, expression: expr))
}

// 3. 组装新 FunctionCallExprSyntax
return applyCallArguments(to: call, explicitArgs:, trailingClosure:)
```

**重要**：binder 已绑定的 forward 实参**直接输出**，不再走 `repairMisbound` / `recover` 等启发式否决（避免 `vc` 被误删）。

---

## 6. `KoParamOriginalCallBinder` — 从旧调用绑实参

文件：`Transforms/KoParamArgumentMapping.swift`（`KoParamOriginalCallBinder`）

绑定顺序（均基于 `originalParams`，不是新签名）：

| 步骤 | 规则 |
|------|------|
| 1 | 有外部 label 的实参 → `resolveLabeledParam`（支持 `labelRemap`） |
| 2a | `targets[0/1/2]` 全下标或 `[Any]` 元组字面量 → `targetsSubscriptForwardingContext` |
| 2b | 无 label 实参按**变量名**匹配（`vc` 绑到名为 `vc` 的形参，数值形参除外） |
| 3–4 | 剩余无 label 实参按 `originalParams` **位序**消费；`acceptsPositionalCallExpression` 拒绝明显类型冲突 |
| 5 | closure 形参：label 匹配或 trailing closure |

辅助机制：

- **`KoTupleMemberForwardTable`**：同函数内 `let bundle = (surface: host, name: …)` 记录成员 → 初始化表达式；绑定时 `bundle.surface` 解析为 `host` 做类型匹配，**输出仍保留** `bundle.surface`
- **`targetsSubscriptForwardingContext`**：仅在调用实参**全是** `targets[i]` 或元组字面量元素数匹配时触发，避免 `vc + scriptQueue[0]` 混用误绑

---

## 7. 各 phase 端到端示例

### 7.1 rename

**原调用**

```swift
ko_webTeardown(vc)
```

**规划**

```
originalParams: [vc: UIViewController]
params:         [host: UIViewController]   // label vc → host
labelRemap: ["vc": "host"]
actions: [host: forward(vc)]
```

**sync 后**

```swift
ko_webTeardown(host: vc)
```

### 7.2 shuffle（无 label 位序调用）

**原调用**

```swift
ko_webHandleScript(vc, message.name, message.body)
```

**规划**：形参顺序改为 `[name, body, vc]`，`outputOrder` 同步调整。

**绑定**：位序 + `message.name` 成员访问接受为 String 实参。

**sync 后**（label 随新签名）

```swift
ko_webHandleScript(message.name, message.body, vc)
```

### 7.3 wrap（bundle 聚合）

**原调用**

```swift
ko_loginHudChannelDispatch(vc, channel, radius)
```

**规划**：`params = [bundle: [Any], completion: ...]`，`actions[bundle] = .bundle(sources: ["vc","channel","radius"], kind: .tuple)`。

**sync 后**

```swift
ko_loginHudChannelDispatch(bundle: (vc, channel, radius), completion: ...)
```

### 7.4 augment（synthetic 字面量）

**原调用**

```swift
ko_baseHeadersAttrib(headers: h)
```

**规划**：新增 `locale: String = "en"` synthetic，`actions[locale] = .syntheticLiteral("\"en\"")`。

**sync 后**

```swift
ko_baseHeadersAttrib(locale: "en", headers: h)
```

---

## 8. regroup / func-wrapper 衔接

| 场景 | `originalParams` 来源 | `kind` |
|------|------------------------|--------|
| regroup 后全量 sync | `KoMethodSignatureIndex` 对比当前声明与 seed 下 augment plan | `.syncSignature` |
| `ko_x` → `ko_xNew` | `KoParamArgumentMapping.recordNewWrapper(route:)` | `.newWrapper` |
| regroup synthetic 包装 | 调用 public 包装方法；catalog 含增参后签名 | `.syncSignature` / explicit mapping |

`KoCallSitePlanCatalog.build(fromDirectory:seed:)` 在传入与 params 相同 seed 时，catalog 保留 shuffle/rename **前**的 `originalParams`，供 regroup 生成代码后 sync 使用。

---

## 9. 模块与文件索引

| 模块 | 文件 | 职责 |
|------|------|------|
| 形参模型 | `KoParamModels.swift` | `KoParamSpec`、`KoParamTransformPlan` |
| 映射记录 | `KoParamArgumentMapping.swift` | `record(from:)`、`KoParamOriginalCallBinder` |
| 调用输出 | `KoArgumentMapper.swift` | `mapMappedCall`、`buildMappedCallFromTable` |
| 声明规划 | `KoParamTransformPlanner.swift` | wrap/rename/augment/shuffle plan |
| 调用目录 | `KoCallSitePlanCatalog.swift` | 多重重载匹配、tuple 索引 |
| 签名索引 | `KoMethodSignatureIndex.swift` | regroup 后 `syncSignature` catalog |
| 实参工具 | `KoParamCallArgumentBuilder.swift` | label 匹配、bundle、遗留 rewriteCall |
| 元组转发 | `KoTupleMemberForwardTable.swift` | `bundle.surface` 等结构转发 |
| 调用改写 | `KoCallSiteFunctionCallRewriter.swift` | SyntaxVisitor 改 `FunctionCallExpr` |
| 同步 Pass | `KoCallSiteSyncPass.swift` | 全文件迭代、失败汇总 |
| 参数 Pass | `ParamTransformPass.swift` | params 主流程、增量 augment/shuffle |

---

## 10. 配置项

`Resources/ko_ast_config.json` → `call_site_v2`：

| 键 | 作用 |
|----|------|
| `fail_on_unmapped_call` | sync 遇未映射实参则失败退出 |
| `disable_legacy_call_fallback` | mapper 失败不回退 `rewriteCall` 启发式 |
| `use_syntax_call_sync` | 使用 `KoCallSiteSyntaxSyncApplier`（推荐） |

---

## 11. 调试建议

1. **单步跑 phase**：`ko-ast transform params --phase shuffle --seed <seed>`，日志会打印 `KoAst shuffle [method]: ...`。
2. **看映射表**：在 `KoParamArgumentMapping.record*` 或 plan 日志里确认 `actions` / `outputOrder`。
3. **定位绑定失败**：错误形如 `ko_webHandleScript.name: missing forwarded argument` → binder 未在 `bindings["name"]` 找到实参，检查 `originalParams` 与调用写法（label / 位序 / 成员访问）。
4. **恢复干净工程**：`git restore ios/Runner/src` 后重跑，避免叠加上一轮 augment 签名。

---

## 相关文档

- [PARAM_CALLSITE_V2.md](PARAM_CALLSITE_V2.md) — V2 AST 设计原则与待废弃模块
- [PARAM_VS_HEURISTIC.md](PARAM_VS_HEURISTIC.md) — 表驱动 vs 启发式边界
