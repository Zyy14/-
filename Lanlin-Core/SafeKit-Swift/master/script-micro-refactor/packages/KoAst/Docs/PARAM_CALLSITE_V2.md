# KoAst 参数与调用点改写 V2（AST 统一设计）

## 问题陈述

当前 `transform params` 与 `transform regroup`（含 syntheticParams 包装）在调用点/模板侧混用多套机制，导致：

| 现象 | 典型根因 |
|------|----------|
| `ko_set(..., nil)` / `ko_setHost(..., nil)` 误删键 | 模板/启发式把「占位实参」当成 `nil` 删除语义 |
| `op: 3`、`"F1"`、`"2D"` 等魔数 | 正则/种子字面量未绑定到真实形参 |
| `ko_get(key, color:, handler:)` 与声明不一致 | `KoParamUseStorageChannel` 用正则给 `ko_get` 硬塞标签 |
| `_` 出现在调用实参 | `KoParamCallArgumentBuilder` 位置对齐失败 |
| regroup 后调用对象错误 | `KoRegroupCallSiteRewriter` / `KoRegroupBodyRewriter` 字符串替换 |
| sync 未生效或改错片段 | `KoCallSiteReplacementApplier` UTF-8 偏移 + `expectedNeedle` 与格式化后文本不一致 |

**结论：凡涉及「形参列表 ↔ 调用实参列表」的变换，必须以 SwiftSyntax 语法树为唯一真相来源；正则/行文本只能做辅助（注释、资源路径），不能改调用语义。**

---

## 设计原则

1. **声明索引（Declaration Index）**  
   从 `FunctionDeclSyntax` / `InitializerDeclSyntax` 构建不可变记录：
   - `methodKey`：模块内稳定键（`type FQN + selector + parameterLabels`）
   - `parameters`：`[KoParameterSlot]`（label、firstName、typeSyntax、defaultAST、isClosure）
   - `syntheticOrigin`：none | paramsPass | regroupWrap

2. **调用点改写（Call Site Rewrite）**  
   只通过 `FunctionCallExprSyntax` visitor：
   - 用 `methodKey` + 可选 `baseExpr` 形状匹配 catalog
   - 输出新的 `LabeledExprListSyntax`（禁止生成未类型检查的字符串再贴回）

3. **实参映射（Argument Mapping）**  
   显式策略表，不用「按位置猜」：
   ```
   oldCall + oldPlan + newPlan → MappingAction[]
   MappingAction = .forward(label) | .literal(ExprSyntax) | .drop | .error
   ```
   - 包装方法（public → Impl）：`.forward` 仅转发 wrapper 上声明的 synthetic 名
   - 增删参：旧 label 映射到新 label；找不到则 **报错跳过**，不用 `_` / `nil` 占位

4. **模板插入（param_use）**  
   - 模板文件仅作「示例 AST」或 Swift 源码片段
   - 经 `Parser.parse` → `CodeBlockItemSyntax` 插入（已有 `KoParamBodyInserter`）
   - **禁止** `NSRegularExpression` 改写 `ko_get`/`ko_set` 行（见 `KoParamUseStorageChannel`）

5. **Regroup 方法体搬迁**  
   - 搬迁：尽量 `SyntaxRewriter` 改 `DeclReferenceExpr` / `FunctionCallExpr`
   - 路由表 `KoRegroupMethodRoute` 驱动 **AST** `KoRegroupCallSiteSyntaxRewriter`（待实现）
   - 废弃：`KoRegroupCallSiteRewriter` 全文 `range(of:)`（配置项 `legacy_text_call_rewrite`）

6. **流水线顺序**  
   ```
   split → [params 声明变更] → regroup → sync-calls(AST)
   ```
   - `sync-calls` 必须在每轮改签名后重跑
   - 单一实现：`KoUnifiedCallSiteSyncPass`（合并 `KoCallSiteSyncPass` + regroup 末尾逻辑）

7. **验证**  
   - 改写后：`swift build` 或 `swift-syntax` 诊断
   - 统计：`unmapped_calls`、`placeholder_literals` 必须为 0 才通过 CI

---

## 模块划分（目标架构）

```
KoMethodIndex          // 全工程 ko_* 声明
KoCallSiteCatalog      // methodKey → KoCallSitePlan
KoArgumentMapper       // old/new plan → LabeledExprListSyntax
KoCallSiteRewriter     // SyntaxVisitor 只改 FunctionCallExpr
KoParamDeclRewriter    // 只改签名 + 生成 wrapper（已有部分）
KoParamBodyInserter    // AST 插入模板（保留）
KoTransformValidator   // 禁止 nil 占位、非法 CCCrypt op 等
```

### 待删除或默认关闭

| 模块 | 处理 |
|------|------|
| `KoRegroupCallSiteRewriter` | `legacy_text_call_rewrite: false` 时跳过 |
| `KoParamUseStorageChannel` 正则 | `disable_regex_param_use_channel: true` 时仅 UserDefaults 通道 |
| `KoCallSiteReplacementApplier` 偏移写回 | 逐步改为 `tree.replacing(...) ` 或整文件 `SyntaxRewriter` |
| `KoParamCallArgumentBuilder` 2000+ 行启发式 | 拆成 `KoArgumentMapper` + 小规则；未映射则不改 |

---

## Regroup syntheticParams 包装（AST 流程）

```
1. 提取 Impl：FunctionDeclSyntax name → Impl
2. 生成 Wrapper：同签名 + synthetic 参数，body = forward 到 Impl
3. 索引更新：methodKey(public) / methodKey(impl)
4. CallSiteRewriter：凡调用旧符号 → 改为 wrapper，并按新 plan 补全实参
5. 不插入会调用 ko_set(_, nil) 的模板（或 Validator 拒绝）
```

---

## Params 变换（AST 流程）

```
1. Planner 决定：增参 / 打乱 / 包装（仅改 FunctionDecl）
2. KoParamImplForwardRewriter：wrapper → impl 转发
3. sync-calls：全文件 FunctionCallExpr 按 index 重写实参
4. param_use：仅 KoParamBodyInserter + UserDefaults 模板（无 koContext 正则）
```

---

## 配置（ko_ast_config.json → `call_site_v2`）

见 `call_site_v2` 节：

- `use_ast_only_call_rewrite`：为 true 时不跑 regroup 文本调用替换
- `disable_regex_param_use_channel`：为 true 时模板不走 `ko_get` 正则扩参
- `fail_on_unmapped_call`：为 true 时 sync 遇无法映射调用则非零退出
- `disable_legacy_call_fallback`：为 true 时 mapper 失败不回退启发式 builder

---

## 迁移步骤

1. **Phase 0（已完成）**：`call_site_v2` 默认关闭正则/文本路径；`ko-ast-transform-all.py` 暂禁 params。
2. **Phase 1（已完成）**：
   - `KoArgumentMapper` + `KoCallSiteSyntaxSyncApplier` + `KoCallSiteV2Rewriter`
   - `fail_on_unmapped_call` 可选严格模式
3. **Phase 2（已完成）**：
   - `KoRegroupBodyCallContext` + `KoRegroupBodySyntaxRewriter`：搬迁方法体 AST 改调用
   - `use_ast_only_call_rewrite` 时关闭文本 `replaceSelfCalls` / `replaceBareCalls` / `kernelMainMethods` 兜底循环
4. **Phase 3（进行中）**：
   - `ko-ast transform validate`：`nil_storage_placeholder` 仅报「非 teardown」的 `ko_set`/`ko_setHost` nil
   - `KoStorageCallLiteralPolicy`：regroup 路由字面量 / sync mapper / builder 补参禁止 value 位生成 `nil`
   - `KoParamLiteralDefaults.literal(..., permitNil: false)` + `literalForCallFill`：可选类型用 `""`/`0`/`[:]` 等
   - `disable_legacy_call_fallback`：mapper 失败不回退启发式 builder
   - `KoRegroupKernelStorageSyntaxRewriter`：`rewriteKernelStorageReferences` AST 化（`use_ast_only_call_rewrite`）
   - 待做：`rewriteObserverSelfReferences` / delegate 赋值等 observer 文本路径 AST 化（`KoRegroupDelegateAssignRewriter` 已覆盖部分文件级）
5. **Phase 4**：CI 默认 `validate` + `fail_on_unmapped_call`；恢复 params 前跑全量门禁。

---

## AST 迁移审计（`use_ast_only_call_rewrite: true` 时）

原则：**改语义用 AST**；**格式化/粘行/imports** 可保留文本；**裸 token 扫描** 仅在 AST visitor 漏改时作兜底（prefer 扩展 visitor）。

### 已完成（AST 主路径）

| 模块 | 作用 |
|------|------|
| `KoRegroupCallRewriter` | 文件级 `ko_*` 成员/裸调用路由 |
| `KoRegroupBodySyntaxRewriter` + `KoRegroupBodyCallContext` | 搬迁方法体内调用改写 |
| `KoRegroupKernelStorageSyntaxRewriter` | `self`→kernel 属性 / cluster 首参 |
| `KoCallSiteSyncPass` → `KoCallSiteSyntaxSyncApplier` + `KoCallSiteV2Rewriter` | 签名↔实参 sync |
| `KoArgumentMapper` + `KoStorageCallLiteralPolicy` | 补参、禁 nil 占位 |
| `KoRegroupRemovalRewriter` | 删已搬迁方法 |
| `KoRegroupDelegateAssignRewriter` | **文件级** delegate / SKPayment / WKScript `add(self)` |
| `KoParamBodyInserter` | 模板块 AST 插入（params/regroup synthetic） |
| `KoTransformValidator` | 变换后门禁 |

### 仍走文本/正则（建议改 AST）— 按优先级

#### P0（已完成，搬迁方法体 + `use_ast_only_call_rewrite`）

| 原文字模块 | AST 实现 |
|------------|----------|
| `rewriteKernelStorageReferences` | `KoRegroupKernelStorageRewriter`（pipeline 内） |
| `replaceSelf/BareCalls` + `KoRegroupBareAnchorQualifier` | `KoRegroupCallRewriter` + `bareAnchorCalleePrefix` |
| `rewriteObserverSelfReferences` / `rewriteDelegateSelfAssignments` | `KoRegroupBodyDelegateRewriter` + `KoRegroupDelegateSyntaxRules` |
| `normalizeHost*` / `replaceBareKernelPropertyRefs` / `kernelRef` | `KoRegroupBodyHostMemberRewriter` |
| `normalizeStatic/ValueTypeMethodBody` | `KoRegroupBodyCaptureRewriter` + `assistResidualCaptureText`（少量 regex 兜底） |

入口：`KoRegroupBodySyntaxPipeline`（单次 parse）。文件级仍用 `KoRegroupDelegateAssignRewriter`；RegroupPass 写盘后 `BareAnchorQualifier.qualify` 仍作文件级兜底。

#### P1（已完成，AST 模式）

| 原文字模块 | AST 实现 |
|------------|----------|
| `KoRegroupObjcSelectorRewriter` | `KoRegroupObjcTargetRewriter` + `KoRegroupObjcSyntaxRewriter` |
| `rewriteSameClassObjcRegistrations` | `owningClassName` + `sameClassMethodNames`  inbound（`self` + `#selector(method)`） |
| `fixMisqualifiedBareTypeCalls` | 文件级 `KoRegroupCallRewriter.fixMisqualifiedMemberCallee` |

接入：body pipeline、RegroupPass 树改写、layer2 生成块；legacy 关闭时跳过文本 ObjC/qualify/misqualified。

#### P2：文件/容器级（已完成，`use_ast_only_call_rewrite` 时走 AST）

| 文本模块 | AST 实现 | 备注 |
|----------|----------|------|
| `KoRegroupCallSiteRewriter` | 已由 `KoRegroupCallRewriter` 替代 | RegroupPass 已跳过文本 |
| `KoRegroupContainerPatcher` | `KoRegroupContainerSyntaxPatcher` | holder 属性/init 赋值 parse 后插入 `MemberBlock`；init 调用 `KoRegroupKernelInitSyntaxRewriter` |
| `KoRegroupKernelPatcher` | `KoRegroupKernelSyntaxPatcher` + `KoRegroupKernelInitCallRewriter` + `KoRegroupKernelBootstrapStripRewriter` | `shuffleKernelInitBody` 仍文本+seed |
| `ensureBootstrapInLoginRoot` | `KoRegroupBootstrapSyntaxApplier` | `ko_loginRootViewControllerImpl` 函数体首部插入 |
| `KoRegroupHostFacadePatcher` | `KoRegroupHostFacadeSyntaxPatcher` | facade 方法插入/更新 body |

辅助：`KoRegroupSyntaxDeclParser`、`KoRegroupSyntaxTreeSearch`。入口仍在原 patcher，按配置分支到 AST。

#### P3：params / sync 遗留（已完成）

| 模块 | 行为 |
|------|------|
| `KoCallSiteSyncPass` | `use_syntax_call_sync`（`use_ast_only` 或 `disable_legacy_call_fallback`）→ `KoCallSiteSyntaxSyncApplier` |
| `KoCallSiteReplacementApplier` | 同上时委托 SyntaxSync；偏移贴片仅 legacy 调试 |
| `KoCallSiteV2Rewriter` / `KoArgumentMapper` | `disable_legacy_call_fallback` 时不回退 `KoParamCallArgumentBuilder` |
| `fail_on_unmapped_call` | sync 结束汇总 `KoArgumentMapper.Failure` 并 `throw` |
| `KoParamUseStorageChannel` | ko 通道走 `KoParamUseKoStorageSyntaxApplier`；`disable_regex_param_use_channel` 仍强制 UserDefaults |

配置默认：`fail_on_unmapped_call: true`，`disable_legacy_call_fallback: true`。params 子命令仍建议在流水线中保持关闭。

#### P4：split 与其它

| 模块 | 建议 |
|------|------|
| `KoSplitCodegen` 裸 `layer`/`frame` 等 | `MemberAccessExpr` visitor；复杂 glue 用 `KoRegroupFormattingFixer` 类修复 |
| `KoRegroupFormattingFixer` / `KoSwiftSourceFormatter` | **保留文本**（`nilKoR` 粘行、`}.` 空格） |
| `KoRegroupFileMerger.mergeImports` | **保留文本**（import 行集合） |

### 搬迁 body AST pipeline（已实现）

```
KoRegroupBodySyntaxPipeline.rewrite(body, context):
  1. KoRegroupKernelStorageRewriter
  2. KoRegroupCallRewriter(bodyContext)     // + bareAnchorCalleePrefix
  3. KoRegroupBodyDelegateRewriter
  4. KoRegroupBodyHostMemberRewriter
  5. KoRegroupBodyCaptureRewriter           // static / value-type
```

之后：`assistResidualCaptureText`、`KoRegroupObjcTargetRewriter`、`KoRegroupFormattingFixer`。

### 配置建议（逐步收紧）

```json
"use_ast_only_call_rewrite": true,
"disable_regex_param_use_channel": true,
"disable_legacy_call_fallback": true,
"fail_on_unmapped_call": true
```

流水线：`split → regroup → sync-calls → validate`（`ko-ast-transform-all.py --validate`）。

---

## 参考：现有 AST 资产

- `KoCallSiteSyncPass` + `KoCallSiteFunctionCallRewriter`
- `KoCallSiteReplacementApplier`（收集用 AST，写回仍偏移 — 待改）
- `KoRegroupRewriters.visit(FunctionCallExprSyntax)`（部分 regroup 调用）
- `KoParamBodyInserter.parseInsertBlock`（模板转 AST）
- `KoSignatureParamParser` / `KoMethodSignatureIndex`

V2 工作是在此之上**收敛为一条 AST 管道**，而不是继续叠加正则补丁。
