# 批量验证 — KoAst 修复规范

> batch profile `default`（`-v default`）失败时，Agent 修 KoAst **必须**遵守。

## 1. 最小修改

- **只修根因**：能一行 guard / 一处 sync 规则修就不整段重写、不顺手重构。
- **只改对应 pass**：改动落在 `Regroup/`、`Params/`、`ReturnWrap/` 等对应目录，禁止跨 pass 大范围改动。
- **禁止为单个 seed 打补丁**：不得在 Runner、KoR* 或 KoAst 里写 `if seed == "..."` 之类分支。
- **禁止扩大随机改写范围**：优先修 sync / generator / eligibility，不要放宽 eligibility 来「碰运气过 gate」。

## 2. 修复后必须确认「没搞坏原来、没引入新问题」

改完 **未完成下列检查不得视为修复完成**：

### 2.1 单元测试（硬性）

```bash
cd packages/KoAst && swift test
```

- 每个 bug：**复现**（修前失败、修后通过）+ **回归**（相邻正常形态仍通过）+ **负例**（不应改写的站点保持 skip）。
- 用内联 Swift 片段 + `@testable import KoAst`，**勿引用**真实 KoR 路径或 `-p` 工程文件。
- 只跑单个 filter 不够；合入前 **`swift test` 全量 0 failure**。

### 2.2 横向 / 相邻 pass 不回退

确认未引入：

- split 误拆 SDK 锚点（ATT、`ko_registerAnalytics` 等）
- void-merge 合并本应避免的无参 void 链
- control-flow 改写含 `ko_*` 业务调用的站点
- params/regroup sync 漏改或重复 symbol

若改 **sync / routing / 增参 / wrap**：除失败 seed 外，相关 `*SyncTests` / `RegroupRouting*` 须补回归用例。

### 2.3 集成验证由外层 batch 负责

- 本任务内 **禁止**跑 batch / xcodebuild / transform-all（外层会重建 ko-ast 并重跑 stage）。
- 修完后说明：根因在哪一 pass、改了哪些文件、新增了哪些测试用例名。

## 3. 禁止硬编码修复（除非不得已）

**默认禁止**在 KoAst 生产代码中：

- 硬编码 **业务类型名**（如 `KoIAPCallback`、`KoWebScriptDecorateConfigDraft`）作为修复条件
- 硬编码 **具体方法名 / 属性名 / label 字符串** 来绕过 sync 失败
- 针对 **单个失败 seed 或单个 KoR 文件名** 的特殊分支
- 在 sync 逻辑里写死「若缺某参数就填 `nil` / 占位符」而不走通用 AST 推导

**允许（不得已时）**：

- 基于 **Swift 语法形态** 的通用规则（optional、closure、inout、tuple、member access 等）
- 基于 **配置**（`ko_ast_config.json`）调整阈值，且须说明为何通用规则不足
- 若确需类型级特殊处理：必须在 PR/交付说明中 **论证** 为何无法泛化，并配 **负例测试** 证明不会误伤其他类型

**原则**：修 **通用工具链规则**，不是修某次 batch 的 10 个 seed。

## 4. 批次常见问题（优先排查）

| 现象 | 方向 |
|------|------|
| `sync-calls: unmapped` / `missing forwarded argument` | params / wrap call sync、增参 label 映射 |
| `cannot find type 'KoIAPCallback' in scope` | regroup 类型搬运 / 协议 holder / 跨文件引用 sync |
| pipeline OK、build FAIL | KoR 调用签名 sync 漏改、access path、重复 symbol |
| regroup delegate 嵌套 | append 写入 + string-aware `findMatchingCloseBrace` |
| return-wrap 临时变量重名 | carrier 用 `retWrap` 等唯一前缀 |

## 5. 交付清单

- [ ] 根因说明（pass + AST 模式）
- [ ] 最小 diff（文件列表）
- [ ] 新增/更新 `*Tests.swift` 与用例名
- [ ] `swift test` 全量通过
- [ ] 未改 `-p` Runner / 未改 KoR*
- [ ] 无 seed/类型/方法名硬编码（或已论证不得已）
