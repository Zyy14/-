# KoAst 友好约束（重构时必须遵守）

> KoAst 流水线：`split → call-chain → void-merge → return-wrap → params → regroup → func-wrapper → control-flow`  
> 入口：`script-micro-refactor/scripts/transform-all.py`  
> 重构提交后可选跑：`python3 ai-refactor/run.py -p … -m … --regroup-gate-only`（**非默认**）

重构后的 `ko_` 代码会再跑 KoAst。下列写法会导致 **编译失败、ATT/归因不触发、调用改写错误**，必须在手工 refactor 阶段规避。

---

## 硬性禁止（新增代码）


| 写法                                    | 原因                                                                 | 替代                                              |
| ------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------- |
| `**\(...)` 字符串插值**                    | 编译期融合，不利于字符串分段处理                                                   | `+` / `joined` / `String(format:)` |
| **元组返回** `(a: T, b: U)` / `(T, U)?`   | return-wrap 用 `.0` 解包，破坏命名字段                                       | 拆多个 `ko_*` 各返回单值，或调用方内联 guard                   |
| **元组参数** `prepared: (key: String, …)` | params 包装无法处理含 `:` 的复合类型                                           | 拆成多个标量参数                                        |
| **新增 `inout` 参数**                     | params 跳过；易触发 escaping 闭包编译错误                                      | `var copy` 局部改后 `return`（P65）、`ko_set` 暂存       |
| **方法体内局部 `enum`**                     | 与现有约束一致                                                            | P51 字符串任务表 / P60 guard 链                        |
| **方法引用数组** `[self.ko_a, …]`           | 调用点 sync 失败                                                        | `append { self.ko_a() }`                        |
| **闭包内裸 `ko_*()`**                     | `call to method 'ko_*' in closure requires explicit use of 'self'` | 闭包内写 `self.ko_*()`；**方法体内直接调用不需要 self**         |
| **把 SDK 回调链拆成多个无参 void 子方法**          | void-merge 会合并/改调用点为字面量分发                                          | 见下文「SDK 锚点」                                     |


---

## SDK 锚点（ATT / 归因 / 购买 — 最高优先级）

以下路径 **重构后必须仍能正确触发**。历史回归：void-merge 合并 `ko_registerAnalyticsFb`、return-wrap 改 `ko_adjustLaunch` 返回类型、regroup 拆散 ATT closure，会导致 **ATT 弹窗不出现**。

### 必须遵守的代码形态


| 场景                           | 要求                                                                                                                                                            |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **ATT 授权**                   | `Adjust.requestTrackingAuthorization` 的 completion 内必须能 **同步执行** Adjust 启动逻辑；优先 **同方法内** `let launch = { … }; requestTrackingAuthorization { _ in launch() }` |
| **禁止手工新增** `ko_adjustLaunch` | 不要把 `launch` closure 体拆成独立 `ko_`* 方法；regroup 会自动拆，手工拆会被 return-wrap / routing 二次改写                                                                            |
| `**ko_registerAnalytics`**   | FB 初始化与 `ko_adjustInit` **保持在同一方法内顺序调用**；禁止把 FB 块抽成 **无参 void** 独立 `ko_`*（会被 void-merge 合并掉）                                                                  |
| **Adjust delegate**          | `cfg?.delegate = self`（或 regroup 后的等价 holder）与 `Adjust.appDidLaunch` 必须在 **同一启动 closure/方法** 内成对出现                                                            |
| **needsRegister 门控**         | `ko_getStrategy` / `ko_manualLogin` 的 `needsRegister` 参数与默认值 **不得改**；禁止 control-flow 改写导致 `ko_registerAnalytics` 被跳过                                          |


### `ko_registerAnalytics` / `ko_adjustInit` 形态

FB 与 Adjust 保持同方法内顺序调用（**inline**，不要抽无参 void 子方法）；**不必**再写 `ko-split` 注释块。

```swift
func ko_registerAnalytics() {
    let fbId = (ko_get("configFbId") as? String) ?? ""
    // … FB Settings / AppEvents …
    ko_adjustInit(appToken: (ko_get("ajToken") as? String) ?? "")
}
```

`ko_adjustInit` 保持类似结构（**不要**再拆 `ko_adjustLaunch`）：

```swift
func ko_adjustInit(appToken: String) {
    ko_set("ajVersion", Adjust.sdkVersion() ?? "")
    let launch = {
        let cfg = ADJConfig(appToken: appToken, environment: ADJEnvironmentProduction)
        cfg?.delegate = self
        // … observers + appDidLaunch …
    }
    if #available(iOS 14, *) {
        Adjust.requestTrackingAuthorization { _ in launch() }
    } else {
        launch()
    }
}
```

### SDK 锚点方法清单（KoBusiness / KoData 等）

动手前标记为 `SDK_ANCHOR`，**禁止** void-merge 友好化（无参 void 链、纯转发 void）：


| 方法 / 区域                       | 文件                 | 说明                               |
| ----------------------------- | ------------------ | -------------------------------- |
| `ko_registerAnalytics`        | KoBusiness         | 顺序：FB → Adjust/ATT               |
| `ko_adjustInit`               | KoBusiness         | 含 `requestTrackingAuthorization` |
| `ko_getStrategy`              | KoBusiness         | `needsRegister` 门控               |
| `ko_handleAdjustAttribution*` | KoBusiness         | 归因回调链                            |
| `ko_trackPurchase*`           | KoBusiness / KoIAP | 购买上报                             |


协调者在方法清单中增加列 `**SDK_ANCHOR`**；有则配额表备注「禁止无参 void 子方法拆分」。

---

## void-merge / call-chain / return-wrap 敏感区


| 工具               | 风险                               | refactor 规避                                                |
| ---------------- | -------------------------------- | ---------------------------------------------------------- |
| **void-merge**   | 多个无参 void `ko_*` 合成带字面量参数的一个方法   | SDK 初始化、连续 bootstrap `ko_set` 不要抽成无参 void 子方法              |
| **call-chain**   | 连续无参 `ko_a(); ko_b();` 抽 helper  | 单入口 SDK 链（registerAnalytics 内两步）保持 **第二步带参** 或 **同方法顺序语句** |
| **return-wrap**  | void → 有返回类型；值类型 → 集合/carrier 包裹 | SDK 启动方法保持 void；避免 `-> Bool` 等可被 wrap 的返回（regroup 后尤甚）     |
| **regroup**      | 方法搬迁、routing 改调用前缀               | 锚点方法可在 KoBusiness 内改 CFG，但 **语义与调用顺序不变**                   |
| **func-wrapper** | 调用改 `ko_xNew` + 合成参              | 锚点方法签名尽量简单，避免多余 optional 合成参干扰调用 sync                      |


---

## 尽量避免（已有 legacy 可保留，勿再新增）


| 写法                               | KoAst 影响                                   | 替代思路                                     |
| -------------------------------- | ------------------------------------------ | ---------------------------------------- |
| **返回闭包** `-> ((Any) -> Void)?`   | `canWrapValue` 因含 `->` 跳过；regroup 对闭包参数也受限 | `switch name` 内直接调 `ko_*`（P23/P60）       |
| `**inout` 参数**                   | `canAugment` / `canWrap` 跳过                | 改 `ko_set` 暂存或返回 Optional                |
| **重构时新增 `inout` 参数**             | 同上 + 易 `inout` 进逃逸闭包数组编译失败                 | 优先 P65 局部副本返回；已有 `inout` legacy 可保留，勿再新增 |
| **闭包参数** `@escaping (…) -> Void` | params wrap 跳过含 `->` 的参数                   | 保持签名；体内用 P29–P32                         |
| **局部 `[(K,V)]` + `pair.0`**      | split/regroup 对元组绑定支持弱                     | P51 键表 + switch                          |
| **多返回值临时绑 `let (a,b)=`**         | 与元组返回同类风险                                  | 两个独立 `let` + 两次调用                        |
| **泛型 / `any` / 复杂嵌套类型返回**        | return-wrap 仅友好支持标量与 Optional              | 保持 `String?` / `Bool` / `UIView?` 等      |


---

## 推荐（KoAst 可充分变换）


| 类别                  | 推荐形态                                                                                  |
| ------------------- | ------------------------------------------------------------------------------------- |
| 返回值                 | `String` / `Bool` / `Int` / `UIView?` / `[String: Any]?` 等单一类型                        |
| 字符串                 | 静态字面量段 + `+` / `joined` / `String(format:)`                                           |
| 多步副作用（非 SDK 锚点）     | P50 任务队列 / P51 字符串表 / 顺序 `ko_*()`                                                     |
| 无参 void 链（非 SDK 锚点） | 连续 `ko_a(); ko_b();`（call-chain 可封装）                                                  |
| 分支                  | 保持原版自然 `if` / `guard` / `switch` 结构；**勿**人工 `route/flag + dispatch`（见下 §control-flow） |
| 字典增量                | `var d = [:]` + `d[k]=v`（P15）                                                         |


---

## control-flow 专责（ai-refactor **禁止**）

ai-refactor 产出是 **script-micro-refactor 流水线输入**；控制流间接化由流水线末步 `ko-ast transform control-flow` 完成（Flag+Switch、Int carrier、bitmask、guard 间接化等，见 `script-micro-refactor/packages/KoAst/ControlFlow/`）。

**禁止在 refactor 阶段手写以下形态**（`koast_validate` 会拦）：

```swift
// ❌ 禁止：整数/字符串载体 + 二次 dispatch
var route = 0
if let json, (json["code"] as? Int) == 0 { route = 1 }
else if retries > 1 { route = 2 }
else { route = 3 }
if route == 1 { ... }

// ❌ 禁止：位标志编码分支（FS08 等）
var flags = 0
if condA { flags |= 1 } else if condB { flags |= 2 }
if flags & 1 != 0 { ... }

// ❌ 禁止：仅为差异而 if↔switch 互改、else-if 链改 route/switch 间接
```

**仍允许**：自然 `guard` 链（P03）、业务语义 `switch`（如 `transactionState`）、任务队列（P50/P51）、拆子方法（P29/P30）、数据/字符串/算法族套路。

---

## 高频原代码模式 → 安全改写


| 原模式                               | 不安全 refactor                          | 安全 refactor                         |
| --------------------------------- | ------------------------------------- | ----------------------------------- |
| `return (url, key)`               | 命名字段元组                                | 拆 `ko_resolveUrl` + `ko_resolveKey` |
| `guard let p = prepare()` 用 `p.a` | 元组 Optional 返回                        | 两个 guard 各调一个方法                     |
| `"\(a)\(b)"`                      | 插值                                    | `a + b` 或 `String(format:)`         |
| `switch` 返回 handler 闭包            | 返回 `->` 类型                            | `switch` 内直接 `ko_handleX()`         |
| `ko_registerAnalytics` 内 FB 块     | 抽成 `ko_registerAnalyticsFb()` 无参 void | **保留 inline**（同方法内顺序调用）           |
| `ko_adjustInit` 的 launch closure  | 抽成 `ko_adjustLaunch`                  | **保留 local closure**                |
| 日志 `[(k,v)]` reduce               | 可保留                                   | P51 任务表                             |


---

## 自检清单（每文件 refactor 后）

- 无 `\(...)` 插值
- 无 `func ko_`* 返回元组（含命名元组、`?` 包裹）
- 无元组类型的 `ko_`* 参数
- **未新增** `inout` 参数（legacy 已有可保留）
- SDK 锚点方法已标记且形态符合上文
- `ko_registerAnalytics` / `ko_adjustInit` 未被拆成 void-merge 友好结构
- 新增方法返回类型均为 KoAst 可 wrap 的单一类型
- **闭包内**（`append` / IIFE / `DispatchQueue` / 网络回调）`ko_`* 须 `self.ko_`*；**方法体内直接调用不需要 self**

---

## 提交后：重组门禁

`python3 ai-refactor/run.py` 默认在 refactor 后跑阶段 5。单独补跑见 SKILL.md §阶段 5。

**改 `-m` 兜底**：须遵守 [micro-refactor-fix.md](micro-refactor-fix.md)（**充分 `swift test` 单元测试** + 多 seed 集成回归）。

---

## ai-refactor 阶段 1.5：KoAst 标准化门禁

`run.py` 在 agent 重构后、xcodebuild 前自动执行 `koast_validate.py`（**不修改** `script-micro-refactor`）。

检出即失败、默认派 agent 修复（`--koast-max-rounds 3`）：


| rule                         | 典型 refactor 误写                                | 标准形态                                                                                   |
| ---------------------------- | --------------------------------------------- | -------------------------------------------------------------------------------------- |
| `sdk_ko_adjustLaunch`        | `ko_adjustLaunch(appToken:)`                  | `ko_adjustInit` 内 `let launch = { … }; requestTrackingAuthorization { _ in launch() }` |
| `sdk_ko_registerAnalyticsFb` | `ko_registerAnalyticsFb()` 无参 void            | FB 块保持同方法内 inline                                                                      |
| `sdk_register_void_chain`    | `ko_registerAnalytics` 内连续无参 `ko_a(); ko_b()` | 第二步用带参 `ko_adjustInit(appToken:)`                                                      |
| `tuple_return`               | `-> (url: String, key: String)`               | `ko_postResolveUrl` + `ko_postResolveKey`                                              |
| `inout_param`                | `func ko_x(_ d: inout [String: Any])`         | `func ko_x(_ d: [String: Any]) -> [String: Any]`                                       |
| `string_interpolation`       | `"\\(a)"`                                     | `a + b` / `String(format:)`                                                            |


跳过：`--skip-koast-gate`；只检查：`--koast-no-fix`

手动扫描：

```bash
python3 ai-refactor/koast_validate.py -p /path/to/ios/
```

全流程由 `run.py` 自动执行阶段 1.5；transform 前 **git commit** 标准化基线，之后从 **HEAD** restore，无需 write-tree checkpoint。

---

## 参考（KoAst 源码依据）

- `KoReturnWrapEligibility.canWrapValue`：`returnType` 含 `->` 则跳过
- `KoVoidMergeEligibility`：无参 void `ko_`* 可合并
- `KoCallChainEligibility`：连续无参调用可抽 helper
- `KoRegroupWrapCallSync`：regroup 后 routing 同步调用前缀

