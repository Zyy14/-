# 重构审查门禁（阶段 1.1 · 快速脚本优先）

> **定位**：核验员，不是第二个重构者。  
> **通过判据**：`skill_validate` **0 违规** → 无需 agent；有违规 → agent **只修列表中的项**。  
> **全量 batch 默认最多 6 轮** review agent（`REVIEW_MAX_ROUNDS=6`）：**0 违规 → 1 轮 scan 即过、不派 agent**；有违规才进入 fix 循环，至多 6 轮。

---

## 零、分工（30 秒读完）

| 阶段 | 做什么 | 不做什么 |
|------|--------|----------|
| **重构** | 脑中选 [strategy-catalog](strategy-catalog.md) combo → 编码 | 不写 stdout 表格 |
| **审查** | 消脚本违规；仅对被点名的方法核对逻辑 | 不重做 combo 规划、不重写整文件 |
| **脚本** | 多样性/横向/配额/骨架 — **客观判据** | — |

**输出禁令**：只保存 swift；末行可写 `REVIEW: PASS` / `REVIEW: FAIL`；**禁止** markdown 报告/逻辑表/吸引子表。

**`REVIEW: PASS` 无效条件**：脚本仍有硬违规时，**不得**因文件末已有 `REVIEW: PASS` 而跳过改代码。PASS **仅**在 `collect_script_hard_violations` 返回 0 条之后成立；流水线会在派 agent 前清除旧 REVIEW 标记。

未违规的方法**原样保留**——动它只会和 KoAst/编译阶段打架。

---

## 一、流程（默认快速路径）

```
run.py autofix
    ↓
skill_validate 扫描（基线/peer 缓存 + 多文件并行）
    ↓
0 违规? ──是──→ PASS（结束，不派 agent）
    ↓ 否
清除文件内旧 REVIEW: PASS/FAIL 标记
    ↓
agent 只修下列违规涉及的方法（全量 batch 默认 ≤6 轮；无违规不进入此步）
    ↓
仅重扫有违规 / 刚被 autofix 或 agent 改动的文件
    ↓
0 违规 → PASS
```

**禁止**：无违规仍大改；用 guard 链/闭包队列凑数；推翻已通过方法换写法。

### 检查执行策略（run.py 自动）

| 场景 | 行为 |
|------|------|
| 逐文件审查已通过（全量 0 违规） | **跳过** 阶段 1.1 批量脚本复核 |
| `--method-by-method` 逐方法后 | autofix + 扫描；0 违规 **不派 agent** |
| 合规门禁 autofix 循环 | 仅重扫 dirty 文件；上限 4 轮（原 12） |
| KoAst 未跑 + 审查已通过 | **跳过** 提交前硬门禁 |
| `--skip-build` 且前置门禁已过 | **跳过** 阶段 4 整体复审 |
| xcodebuild 编译后 | 阶段 4 脚本硬门禁（编译可能改文件） |
| batch 结束后仍有 `fail_r*` | 自动或手动跑 `scripts/fix-failed-gates.py` |

---

## 二、多样性 — 脚本说了算

下列由 `skill_validate` 自动检查，**审查 agent 不必人工重验**：

- `baseline_method_copy` / `near_copy` / `unchanged_method_ratio`
- `local_var_rename`、`*_quota`、`forbidden_family`
- `horizontal_method_similar` / `horizontal_method_streak` / `horizontal_hotspot_family`
- `baseline_method_shallow`（KoIAP 等浅改热点）
- `thin_*` / `split_inflation` 等拆分质量规则

agent 仅在脚本报错时：**similar FAIL 时**换 B 或 D 改实现；**禁止抄 peer 换行/整段复制**；**不因 vs peer 配方距离 fix**（已在 1B-select 验过）。见 catalog、horizontal-diversity。

规划阶段 combo 要求：≥4 维非 0、≥2 HIGH；连续方法 B 不同；有 peer 时 **1B-select** 验配方距离（见 catalog §横向 combo 距离）。

---

## 三、逻辑等价 — 最小核对

**仅核对**：
1. 脚本违规列表里点名的 `ko_*` 方法  
2. 文件内 `SDK_ANCHOR` 方法（ATT/归因/购买链）  
3. 其余方法：**默认信任** 1B 重构 + 脚本扫描，不逐行重做逻辑表

| 标记 | 含义 |
|------|------|
| ❌ | 语义错误 → **必须修** |
| ✅ | 其余情况 |

**快查**（只修 ❌ 时翻）：guard 早退是否漏副作用 / bootstrap `ko_set` 顺序 / 闭包内 `self.ko_*` / B5/B6 时序锚点 — 见 §五。

---

## 四、脚本硬规则（一票否决）

任一 >0 → FAIL，对照 `git show HEAD:<File>`：

`baseline_method_copy`、`baseline_method_near_copy`、`baseline_method_shallow`、`local_var_rename`、`discard_binding`、`dead_computation_island`、`new_memory_layout`、`new_opaque_predicate`、`typealias`、`unchanged_method_ratio`、`local_enum`、`nested_function`、`new_type_decl`、`forbidden_family`、各 `*_quota`、`horizontal_*`、`missing_combo_comment`、`combo_peer_collision`、`combo_bd_collision`、`combo_locked_mismatch`、`combo_consecutive_b`、`combo_bde_duplicate`、`guard_fallthrough`、`inout_escaping_capture`、`g1_flag_loop_missing_exit`、`ko_set_key_removed`、`string_content_missing`、`thin_*`、`split_inflation`、KoAst 规则（`closure_missing_self`、`string_interpolation` 等）…

完整列表与数字见 [refactor-requirements.md](refactor-requirements.md) §十三。

---

## 五、横向 + 常见陷阱速修

**横向 FAIL**（`horizontal_method_similar` / `streak`）：须换 **B/C 结构族**（见 horizontal-diversity.md §结构族），**禁止**抄 peer、禁止只改变量名/guard↔if。fix prompt 会带换族提示；重扫仍 ≥0.85 则继续换族，勿同一模板修多轮。

**纵向 FAIL**（`baseline_method_near_copy` 等）：同样须改 CFG/调用图，禁换皮。

**guard 早退漏副作用**：

```swift
// ❌ guard 失败时未清键
guard let m = ko_getHost("loginMonitor") as? NWPathMonitor else { return }
m.cancel(); ko_set("loginMonitor", nil)

// ✅ 清键留在外面
if let m = ko_getHost("loginMonitor") as? NWPathMonitor { m.cancel() }
ko_set("loginMonitor", nil)
```

**inout → 返回值链**：`x = ko_step(x)` 等价原 `ko_step(&x)`。

---

## 六、阶段 4 · 整体复审

xcodebuild 通过后：**脚本硬门禁复核**即可（`run.py` 自动执行），**不派 agent** 写总报告。逻辑与多样性已在 1.1 + 脚本覆盖。

---

## 七、参考

- combo：[strategy-catalog.md](strategy-catalog.md)
- 横向：[horizontal-diversity.md](horizontal-diversity.md)
- 硬约束：[refactor-requirements.md](refactor-requirements.md)
- batch 收尾：[SKILL.md](SKILL.md) §batch 多版本
