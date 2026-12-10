# 修改 `-m` script-micro-refactor 的规范（门禁兜底）

> 默认 **不修** `-m`：优先 `-p` Core 标准化（见 [koast-friendly.md](koast-friendly.md)）。  
> 仅当 `-p` 已尝试仍失败、且确认是 **KoAst 工具链根因** 时，才改 `-m`（`run.py` 默认 `-p` ≤2 次后自动切 `-m`，或 `--gate-fix-micro`）。

---

## 何时才改 `-m`


| 适合改 `-m`                                              | 仍应改 `-p`                       |
| ----------------------------------------------------- | ------------------------------ |
| regroup **routing / call-site sync** 系统性漏参、占位符 `&[:]` | 元组/inout/插值/SDK 锚点/闭包缺 `self`  |
| 某 pass 对合法 Swift 形态误判（eligibility 过宽/过窄）              | 方法签名形态诱发 sync 失败，Core 可改友好写法规避 |
| 生成代码语法错误且与 Core 形态无关                                  | 单 seed 偶发，换 seed 可通过           |


**原则**：修 **根因、通用规则**，禁止为单个 seed 在 Runner/KoR* 打补丁。

---

## 修改范围（最小 diff）

1. **只改** `-m/packages/KoAst/`（及该包内 Tests）；**禁止**改 `-p` 的 `Runner/src`、**禁止**手改 `KoR*.swift`
2. 改动应落在 **对应 pass** 目录（如 `Regroup/`、`ControlFlow/`、`ReturnWrap/`），不要跨 pass 顺手重构
3. 优先修 **sync / generator / eligibility**，不要扩大随机改写范围
4. **不要**改 `transform-all.py` 阶段顺序，除非全链路评审

---

## 单元测试（改 `-m` 的硬性门槛）

> **没有充分单元测试的 `-m` 改动视为未完成。** 禁止只靠「跑一个 seed + xcodebuild 过了」就合入工具链。

### 原则

1. **先（或同时）写测试，再改实现** — 用失败用例锁定 bug，修到变绿
2. **测试在 `-m` 包内**，不依赖 `-p` 工程里的 `KoR*.swift` 或真实 App 代码
3. **全量 + 定向**：`swift test` 全绿，且本次 pass 相关 `*Tests` 有新增/更新
4. **覆盖「修好」与「别搞坏」**：最小复现 + 相邻形态回归 + 明确 skip/不应改写的负例

### 命令

```bash
cd <micro-refactor-dir>/packages/KoAst

# 全量（合入前必过）
swift test

# 仅跑本 pass（改完立即跑）
swift test --filter RegroupRoutingCallArgumentSyncTests
swift test --filter ControlFlowEligibilityUnitTests
swift test --filter ReturnWrapTransformTests
```

### 按 pass 选测试文件（新增用例写进对应 *Tests）


| Pass / 改动区域              | 优先扩展的测试                                                                                                                         |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------- |
| regroup / routing / sync | `RegroupRoutingCallArgumentSyncTests`、`RegroupProtocolHolderRoutingTests`、`WrapCallSyncTests`、`DelegateSyncTests`               |
| params / wrap / augment  | `WrapCallSyncTests`、param 相关 sync 测试                                                                                            |
| return-wrap              | `ReturnWrapTransformTests`、`ReturnWrapCallSiteTests`、`ReturnWrapIntegrationTests`                                               |
| void-merge               | `VoidMergeTransformTests`                                                                                                       |
| call-chain               | `CallChainTransformTests`                                                                                                       |
| control-flow             | `ControlFlowPerPatternTests`、`ControlFlowEligibilityUnitTests`、`ControlFlowTransformTests`、`ControlFlowSyntaxAnalysisUnitTests` |
| split                    | 补 split 相关 Tests（若无则新建 `SplitTransformTests`）                                                                                   |


### 每个 bug 至少 3 类用例


| 类型          | 说明                    | 示例                                  |
| ----------- | --------------------- | ----------------------------------- |
| **复现**      | 最小 Swift 片段，修前失败、修后通过 | 漏 `charset:` 的 call sync            |
| **回归**      | 历史上正常的调用形态仍通过         | 已有 label 的实参不被打乱                    |
| **负例 / 边界** | 不应改写或应 skip 的站点保持原样   | `ko_`* 在 closure 内、SDK 锚点、inout `&` |


测试数据用 **内联 Swift 源码字符串** + `SwiftParser`/`@testable import KoAst`（与现有 `RegroupRoutingCallArgumentSyncTests` 同风格），不要引用 `Runner/src/Core` 整文件。

### 充分性自检（合入 `-m` 前）

```markdown
- [ ] 本次 bug 有独立 `testXxx` 复现用例（非只改断言糊弄）
- [ ] 至少 1 个相邻场景回归用例
- [ ] 至少 1 个「不应误伤」负例（eligibility / skip）
- [ ] `swift test` 全量通过（0 failure）
- [ ] 若改 eligibility / 随机逻辑：相关 `*AuditTests` / `*Eligibility*Tests` 已更新
```

**禁止**：只改生产代码、不补测试；只跑单个 filter 就宣称完成；用 `-p` 手改 KoR 代替工具链测试。

---

## 必做检查（避免「修好了这里，坏了别处」）

改 `-m` 后 **未完成下列检查不得视为修复完成**：

### 1. KoAst 单元测试（见上节 · 硬性门槛）

```bash
cd <micro-refactor-dir>/packages/KoAst
swift test
```

### 2. 复现 seed 闭环（`-p` 工程 · 集成验证）

在 **已 restore、无 KoR** 的 `-p` HEAD 上：

```bash
# 与 run.py 相同
python3 <micro>/scripts/transform-all.py --project-root <ios> --seed <FAIL_SEED>
cd <ios> && xcodebuild -workspace Runner.xcworkspace -scheme Runner \
  -destination 'platform=iOS Simulator,name=iPhone 16' CODE_SIGNING_ALLOWED=NO build
```

- **原失败 seed 必须通过**
- 修完后 `run.py` 会 **restore -p**，不要把 transform 产物 commit 进 `-p`

### 3. 横向回归（sync / routing 类改动必做）

若改动涉及 **调用同步、routing、增参、wrap**，除失败 seed 外至少再抽 **2 个不同 seed** 跑 `transform-all` + `xcodebuild`（可用 `run.py --regroup-gate-only -s 3` 或 `-m/scripts/batch/cf-seeds.sh` 思路）。


| 改动类型                                 | 单元测试                       | 最少集成验证                         |
| ------------------------------------ | -------------------------- | ------------------------------ |
| `KoRegroupRoutingCallArgumentSync` 等 | **必补** sync 复现+回归+负例       | 3 seed × 全流水线 + build          |
| `control-flow` eligibility           | **必补** `ControlFlow*Tests` | `cf-seeds` 或 3 seed            |
| `params` / `return-wrap`             | **必补** 对应用例                | 2 seed + `swift test` 全量       |
| 仅纯函数小修                               | 至少 1 复现 + 1 回归             | `swift test` 全量 + 1 seed smoke |


### 4. 不破坏其他 pass

确认未引入：

- split 误拆 SDK 锚点（ATT / `ko_registerAnalytics`）
- void-merge 合并本应避免的无参 void 链
- control-flow 改写含 `ko_`* 业务调用的站点（见 `KoControlFlowSyntaxAnalysis`）

### 5. `-m` 与 `-p` 提交分离


| 仓库                   | 提交内容                   |
| -------------------- | ---------------------- |
| `-p` CodeBase        | **仅** Core 标准化（无 KoR*） |
| `-m` SafeKit（或工具链仓库） | KoAst 修复 + Tests       |


不要在 `-p` commit 里夹带 `-m` 路径变更。

---

## Agent / 人工交付清单（改 `-m` 时）

```markdown
- [ ] 说明根因（哪一 pass / 哪类 AST 模式）
- [ ] 改动文件列表（packages/KoAst/...）
- [ ] **单元测试**：新增/更新的 `*Tests.swift` 与用例名列表
- [ ] **复现 + 回归 + 负例** 三类用例已覆盖
- [ ] `swift test` 全量通过（附 filter 命令若只先跑子集）
- [ ] 原失败 seed：transform-all + xcodebuild 通过
- [ ] 横向 ≥2 seed（routing/sync 类 ≥3）通过
- [ ] 未改 -p Runner / 未改 KoR*
```

---

## 相关路径

- `-m` 包文档：`packages/KoAst/README.md`
- regroup seed 脚本：`scripts/regroup/seed-test.sh`（思路同 run.py 阶段 5）
- control-flow 批量：`scripts/batch/cf-seeds.sh`

