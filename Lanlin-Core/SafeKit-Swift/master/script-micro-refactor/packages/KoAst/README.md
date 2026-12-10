# KoAst

基于 [SwiftSyntax](https://github.com/swiftlang/swift-syntax) 的 Swift 源码变换工具，面向 `Runner/src` 下的 `ko_*` 代码：分析方法结构、按种子随机改写签名/控制流/文件布局，并在每步之后用 AST 同步调用点。

默认扫描路径：以 `-p` / `KO_AST_PROJECT_ROOT` 为工程根，发现 `**/Core`（含 Ko*）及其上级源码树，再加上 Core 外含 `ko_loginRootViewController(` 的壳文件；不要求存在 `Runner/`。

---

## 环境要求

- macOS 13+
- Swift 5.9+（Package.swift 指定 swift-tools-version 5.9）
- 在 `ios/tools/KoAst` 目录下执行：

```bash
cd ios/tools/KoAst
swift run ko-ast help
swift test
```

---

## 命令总览

| 命令 | 作用 |
|------|------|
| `ko-ast analyze [paths...]` | 解析 Swift 语法树，索引 `ko_*` 方法（只读） |
| `ko-ast transform <子命令> [options] [paths...]` | 各类源码变换（见下表） |
| `ko-ast help` | 打印用法 |

### transform 子命令

| 子命令 | 作用 |
|--------|------|
| `split` | 按 `ko-split` 注释块拆出 helper 方法 |
| `call-chain` | 将方法内连续无参 `ko_*()` 调用封装为新 helper |
| `void-merge` | 将无返回值方法中的条件分支合并为 dispatch 方法 |
| `return-wrap` | 为 void 方法补默认 return，或将返回值经 carrier 间接返回 |
| `params` | 增删/重排/包装方法参数，并插入 param_use 模板代码 |
| `regroup` | 将方法拆到多层 `KoR*` 类（restructure / wrap / full） |
| `func-wrapper` | 为部分方法增加 `ko_xNew` 包装层（增参转发） |
| `instance-static` | 随机将部分无实例状态依赖的 KoR 方法改为 `static`，并同步调用点 |
| `control-flow` | 将 `if/switch/guard` 等改为 Flag + Switch 间接 dispatch |
| `sync-calls` | 按声明索引用 AST 重写全工程 `ko_*` 调用实参 |
| `validate` | 检查改写违规（nil 占位、未映射调用等），失败非零退出 |
| `fix-spacing` | 修正可选类型相关的空格问题 |
| `format` | 对源文件做基础格式化 |
| `param-templates` | 预览 param_use 模板目录 |
| `closure-templates` | 预览 closure 额外参数模板 |

别名：`voidMerge`、`returnWrap`、`controlFlow`、`callChain`；`regroup-wrap` / `regroup-new` 已更名为 `func-wrapper`。

---

## 通用选项

| 选项 | 说明 |
|------|------|
| `[paths...]` | 文件或目录；省略则用 `default_paths.json` |
| `--seed VALUE` | 随机种子，控制当次选取与改写；报告会打印 seed 便于复现 |
| `--dry-run` | 不写回磁盘（部分子命令默认 `--dry-run` 时只输出统计） |
| `--phase PHASE` | 分步子命令阶段（`params` / `regroup` 专用，见各节） |
| `--output-dir DIR` | regroup / func-wrapper 输出目录（非 in-place 时） |
| `--project-path FILE` | regroup 更新 Xcode `project.pbxproj` 时使用 |

### 种子（Seed）

- 省略 `--seed`：每次运行随机（报告里形如 `random-A3F21B9C`）
- `KO_AST_SEED=42`：等价于 `--seed 42`
- `--seed random`：同默认随机
- `--seed time` / `--seed now`：按分钟桶，如 `2026-06-03-14-53`（同一分钟内可复现）
- `--seed 42`：固定整数种子

流水线脚本 `ios/scripts/ko-ast-transform-all.py` 默认用**当前分钟**作为 seed（各步共用，避免跨分钟不一致）。

---

## 配置

运行时参数：`Sources/KoAst/Resources/ko_ast_config.json`

- `call_site_v2`：调用点改写 V2 开关（详见 [Docs/PARAM_CALLSITE_V2.md](Docs/PARAM_CALLSITE_V2.md)）
- `transform_params` / `transform_regroup` / `transform_split` / `transform_call_chain` / `transform_control_flow` / `transform_return_wrap` / `transform_void_merge`：各 pass 的抽样比例、批次上限等

以 `_` 开头的 JSON 键仅为说明，加载时忽略。修改配置后重新 `swift run ko-ast` 即可。

---

## 推荐流水线

完整自动化（与 `ko-ast-full-validate.sh` 中 params 分步一致）：

```bash
# 在仓库 仓库 目录
python3 ios/scripts/ko-ast-transform-all.py --dry-run   # 预览
python3 ios/scripts/ko-ast-transform-all.py --seed 42  # 正式跑并写盘
python3 ios/scripts/ko-ast-transform-all.py --only split --seed 0
```

默认步骤顺序：

1. **split** — 方法内块拆分  
2. **call-chain** — 连续无参 `ko_*()` 封装 helper  
3. **void-merge** — void 方法条件合并  
4. **return-wrap** — 返回值/空返回改写  
5. **params** — 四步：`wrap` → `rename` → `augment` → `shuffle`  
6. **regroup** — `--phase restructure`（L1+L2 搬方法，不包装）  
7. **func-wrapper** — `ko_xNew` 增参包装  
8. **instance-static** — 随机将部分 KoR 实例方法改为 `static`  
9. **control-flow** — 控制流间接化  

每步改签名或搬迁后，脚本会在需要时插入 **sync-calls**；结束时可选 **validate**。

手工等价示例：

```bash
cd ios/tools/KoAst
swift run ko-ast transform split --seed 0
swift run ko-ast transform call-chain --seed 0
swift run ko-ast transform void-merge --seed 0
swift run ko-ast transform return-wrap --seed 0
swift run ko-ast transform params --phase wrap --seed 0
swift run ko-ast transform params --phase rename --seed 0
swift run ko-ast transform params --phase augment --seed 0
swift run ko-ast transform params --phase shuffle --seed 0
swift run ko-ast transform regroup --phase restructure --seed 0
swift run ko-ast transform func-wrapper --seed 0
swift run ko-ast transform instance-static --seed 0
swift run ko-ast transform control-flow --seed 0
swift run ko-ast transform sync-calls
swift run ko-ast transform validate
```

---

## 各功能说明

### analyze

只读分析：解析文件、索引 `ko_*` 方法签名与位置，输出汇总报告。不改磁盘。

```bash
swift run ko-ast analyze
swift run ko-ast analyze ../../Runner/src/Core/KoBusiness.swift
```

---

### split（方法内块拆分）

读取源码中的 `ko-split:start` / `ko-split:end` 注释块，将块内逻辑抽成独立 helper 方法（或 closure 形式），并在原处改为调用。

**标记格式示例**（写在 `//` 注释里）：

```swift
// ko-split:start json_urls  name:ko_webLoginConfigJsonUrls  in:(_ data: inout [String: Any]) out:Void  closure:yes note:inout
var appBaseUrl: [String: String] = [:]
// ...
// ko-split:end json_urls
```

常用字段：`id`、`name`（新方法名）、`in:` / `out:`、`closure:yes|no`、`bind:`（返回值绑定变量）。

跳过 `KoDelegates.swift`；块下游若仍引用块内局部变量则不会拆分。

```bash
swift run ko-ast transform split --dry-run
swift run ko-ast transform split --seed random-A3F21B9C
```

配置节：`transform_split`（抽取比例、closure 额外参数概率等）。

---

### call-chain

在任意 `ko_*` 方法体内，查找**连续 ≥2 行**、无参、standalone 的 `ko_*()` 表达式语句，随机抽取一段封装为新的 void helper（命名 `{parent}Seq` / `{parent}Seq{数字}`），原处改为一行 helper 调用。

不含 trailing closure（如 `ko_autoLogin { ... }` 跳过），避免 closure 捕获外部变量导致抽取不安全。

若方法体**全部**都是此类无参 `ko_*()` 调用，则至少保留 1 行不封装（避免把整个方法体搬进 helper）。

示例（改写前）：

```swift
func ko_loginRootViewController() -> UIViewController {
    ko_configHUD()
    ko_bootstrap()
    ko_ordersLoad()
    return ko_makeNavigation(root: ko_makeLoginHost())
}
```

可能改写为：

```swift
func ko_loginRootViewController() -> UIViewController {
    ko_loginRootViewControllerSeq()
    ko_ordersLoad()
    return ko_makeNavigation(root: ko_makeLoginHost())
}

func ko_loginRootViewControllerSeq() {
    ko_configHUD()
    ko_bootstrap()
}
```

```bash
swift run ko-ast transform call-chain --seed 0
```

配置节：`transform_call_chain`（`min_select_percent`、`min_chain_length` 等）。

---

### void-merge

对返回 `Void` 的 `ko_*` 方法：抽取 `if`/`guard`/`switch` 等分支，合并为「按条件 dispatch 到 helper」的结构，减少方法内直接分支。

```bash
swift run ko-ast transform void-merge --seed 0
```

配置节：`transform_void_merge`（`min_select_percent`、`max_branches_per_method` 等）。

---

### return-wrap

- **void 填充**： eligible 的 void 方法末尾补带类型的 `return`（如 `return ()`）  
- **值包装**：有返回值的方法改为经局部 carrier / collection 再 return  

```bash
swift run ko-ast transform return-wrap --seed 0
```

配置节：`transform_return_wrap`。

---

### params（参数变换）

针对 `KoKernel` extension 等处的 `ko_*` 方法：

| `--phase` | 行为 |
|----------|------|
| `wrap` | 参数包装（外层多一层 synthetic 参数） |
| `rename` | 改参数 label 并同步调用 |
| `augment` | 增加 synthetic 参数 |
| `shuffle` | 打乱参数顺序（closure 一般固定末尾） |
| `full` | 旧版一步跑完（不推荐调试时使用） |

可插入 `Resources/param_use_templates` 中的模板代码（`ko_get`/`ko_set` 等用法）。

```bash
swift run ko-ast transform params --phase wrap --seed 0
swift run ko-ast transform param-templates   # 查看模板
```

配置节：`transform_params`（各 batch 比例、`max_per_template_group` 等）。

---

### regroup（方法重组 / 多层类）

将方法从 `KoKernel` extension 迁到随机生成的 `KoR*` 类树：

| `--phase` | 行为 |
|----------|------|
| `restructure` | **推荐**：L1+L2 搬方法，不改包装（后续由 func-wrapper 处理） |
| `wrap` | 别名：等价于 `func-wrapper` |
| `full` |  legacy 一步（合成参数 + implWrapper），调试困难 |

常用 regroup 选项：

```bash
swift run ko-ast transform regroup --phase restructure --seed 0 \
  --layers 2 --classes-min 8 --classes-max 30 \
  --layer2-min 2 --layer2-max 8
```

- `--layers`：层数（默认 2）  
- `--classes-min/max`：第一层类数量范围  
- `--layer2-min/max`：第二层每父类子类数量范围  
- `--output-dir` + 非 in-place：输出到新目录并可用 `--project-path` 更新工程  

配置节：`transform_regroup`（wrap 比例、随机继承系统父类等）。

---

### func-wrapper

在 regroup restructure 之后，对部分 eligible 方法增加 `ko_xNew(...)` 包装：对外多 synthetic 参数，内部转发原 impl。

```bash
swift run ko-ast transform func-wrapper --seed 0
```

---

### instance-static

在 regroup restructure 之后，从 `KoR*.swift` 中扫描不依赖实例状态/属性的 `ko_*` 方法，按种子随机选取一部分（默认 15%～35%，非全量）加上 `static`，并将实例链调用改为 `KoClass.ko_xxx()` 类型直调。

```bash
swift run ko-ast transform instance-static --seed 0
```

配置节：`transform_regroup.instance_static`（`min_select_percent` / `max_select_percent`）。

---

### control-flow

在方法体内选取 eligible 控制流站点，改写为 **Flag 变量 + switch/if dispatch** 等间接模式（多种 pattern，权重见配置）。

```bash
swift run ko-ast transform control-flow --seed 0
```

配置节：`transform_control_flow`（`enabled_pattern_ids`、`family_weights`、`max_per_method` 等）。

---

### sync-calls

全工程扫描 `FunctionCallExpr`，按 **MethodIndex + ArgumentMapper** 对齐调用实参与当前声明；V2 默认走 SwiftSyntax，失败时可配置 `fail_on_unmapped_call`。

在 **params / regroup / func-wrapper 改签名之后**必须重跑。

```bash
swift run ko-ast transform sync-calls
swift run ko-ast transform sync-calls --dry-run
```

详见 [Docs/PARAM_CALLSITE_V2.md](Docs/PARAM_CALLSITE_V2.md)；params 调用方同步实现见 [Docs/PARAM_CALLSITE_SYNC.md](Docs/PARAM_CALLSITE_SYNC.md)。

---

### validate

静态规则检查（如非法实参、存储 API 误用等）。有违规则时打印前 30 条并 **exit 1**。

```bash
swift run ko-ast transform validate
```

---

### fix-spacing / format

- `fix-spacing`：修正 Optional 等相关空格  
- `format`：对目标 Swift 文件做格式化 pass  

```bash
swift run ko-ast transform fix-spacing
swift run ko-ast transform format
```

---

## 源码布局（维护者）

| 目录 | 内容 |
|------|------|
| `Sources/KoAst/CLI/` | 命令行入口 |
| `Sources/KoAst/Passes/` | 各 transform pass 入口 |
| `Sources/KoAst/Split/` | split 注释解析与 codegen |
| `Sources/KoAst/Transforms/` | params 变换 |
| `Sources/KoAst/Regroup/` | regroup / wrap |
| `Sources/KoAst/CallChain/` | call-chain |
| `Sources/KoAst/VoidMerge/` | void-merge |
| `Sources/KoAst/ReturnWrap/` | return-wrap |
| `Sources/KoAst/ControlFlow/` | control-flow |
| `Sources/KoAst/Validation/` | validate |
| `Sources/KoAst/Resources/` | 配置、模板、默认路径 |
| `Tests/KoAstTests/` | 单元测试 |
| `Docs/` | 设计文档 |

新增 transform 时 typical 步骤：

1. 在对应子目录实现 Planner / Rewriter  
2. 在 `Passes/` 增加 `*TransformPass.swift`  
3. 在 `KoAstCLI.swift` 注册子命令与 `printUsage`  
4. 在 `ko_ast_config.json` 增加配置节（含 `_doc` 说明键）  
5. 在 `Tests/KoAstTests/` 增加测试  
6. 若属流水线一步：更新 `ios/scripts/ko-ast-transform-all.py` 的 `STEPS`  
7. **更新本文「命令总览 / 各功能说明 / 推荐流水线」**

---

## 相关文档

- [Docs/PARAM_CALLSITE_V2.md](Docs/PARAM_CALLSITE_V2.md) — 调用点 AST 改写设计
- [Docs/PARAM_CALLSITE_SYNC.md](Docs/PARAM_CALLSITE_SYNC.md) — params 规划期保存形参与 sync-calls 实现  
- `ios/scripts/ko-ast-transform-all.py` — 一键流水线  
- `Sources/KoAst/Resources/ko_ast_config.json` — 运行参数  

---

## 常见问题

**Q: 改完 params/regroup 编译报调用参数不匹配？**  
A: 运行 `swift run ko-ast transform sync-calls`，再 `validate`。

**Q: 如何复现某次随机改写？**  
A: 使用报告或脚本输出的 `--seed` 原样重跑各步。

**Q: split 标记写了但没拆？**  
A: 块有效代码行需 >1；块不能在 `KoDelegates.swift`；块下游不能仍引用块内局部变量；需成对 `start/end` 且落在某个 `func` 体内。

**Q: regroup 和 func-wrapper 区别？**  
A: `regroup --phase restructure` 只搬方法到 `KoR*` 类；`func-wrapper` 专门做 `ko_xNew` 增参包装。推荐分两步跑。
