# 横向多样性门禁（batch 内跨版本）

> **定位**：纵向（vs **base 分支**，由 batch/run 传入）保证「相对原版已不同」；横向保证**当前版**不与**同 batch 内任一已交付 peer**抄同一合规模板（默认骨架相似度 **≥ 0.85 一票否决**）。两轴叠加 = 当前版相对 base 分支 + 本 batch 其余版本均须实质不同。  
> **脚本**：`horizontal_diversity.py` + `skill_validate`（`peer_sources` 参数）+ `run.py --batch-r`。

---

## 何时介入：**重构阶段规划**，审查只修脚本违规

> ⚠️ 横向差异**不是监督阶段才考虑的事**。`run.py --batch-r N` 会在**阶段 1 重构 prompt** 里
> 自动注入：**1B-select** combo 避让；**1B-apply** 已定 combo + **结构族避开**一行（无 sk hash）。骨架 similar 由 **scan** 验。

| 阶段 | 横向职责 |
|------|----------|
| **阶段 1 重构（主力）** | 读 peer → **1B-select 分析 baseline 选型**（脚本验距离）→ **1B-apply 按定稿 combo 重构** |
| **阶段 1.1 审查（核验）** | 骨架 similar + 脚本违规；**不因 vs peer 配方距离 fix**（换 B/C 仅当 similar FAIL）；**combo 定稿一致**（`combo_locked_mismatch`） |

**目标**：把横向规划前移到重构，避免「重构完 → 审查整段重写 → 后续又改回去」的来回浪费。

---

## 为什么需要

纵向校验（vs **base 分支**）只保证「相对原版改过了」，**不能保证**当前版与同 batch 里**每一个**已交付 peer 互不抄同一套合规模板。  
横向门禁补这一环：**当前文件中每个与 peer 同名的 `ko_` 方法**，须相对 base 分支（纵向）已不同，且相对本 batch 内**全部**已加载 peer 骨架互不高仿、不连续同结构族。

> 历史样本：早期 batch（r2–r16）聚类显示，仅靠纵向时大量同名方法仍会跨 run 收敛到同一模板（见 `logs/version-diversity-r2-r16/`）；规则本身**不绑定**固定 run 数量，peer 集合由 `--batch-r` / `peer_min_r` / 快照目录动态决定。

---

## 硬性规则（脚本一票否决）

**通则（所有方法，无文件特例）**：当前文件中每个 `ko_` 方法，只要在**任一已交付 peer** 里也存在同名方法，就与该 peer 比骨架相似度；**≥ 阈值即 FAIL**。连续 **3** 个 peer 同结构族且当前仍同族 → FAIL。  
（仅在某 peer 被拆成不同 helper 名、两边不再同名时，才不比这一条。）

| 规则 ID | 适用范围 | 条件 | 默认阈值 |
|---------|----------|------|----------|
| `horizontal_method_similar` | **全部**与 peer 同名的 `ko_` 方法 | 与**任一** peer 骨架相似度 | **≥ 0.85** |
| `horizontal_method_streak` | **全部**与 peer 同名的 `ko_` 方法 | 连续 **3** 个 peer 同结构族，当前仍同族 | 禁连续同族 |

骨架归一化与纵向相同：`skill_validate._method_skeleton`（guard↔if、switch↔if、别名内联、标识符抹平）。

---

## 结构族（脚本 streak 检测 · 与 catalog B/D 映射）

脚本用启发式识别主结构族，用于 `horizontal_method_streak`。规划时用 [strategy-catalog.md](strategy-catalog.md) 的 **combo**；下表供对照「选了哪个 B/D 会落入哪族」：

| 族 ID | 识别特征 | catalog 近似 |
|-------|----------|-------------|
| `jobs_queue` | `var jobs: [() -> Void]` + drain | D1 / D7 |
| `pending_drain` | `pending: [() -> Void]` / `pending.forEach` | D7 |
| `string_plan` | `for x in plan { switch x` | C3 + B* |
| `switch_fallthrough` | `fallthrough` | —（避免） |
| `prep_exec` | `let exec:` / `let ctx = (` | B1/B5 + D5 |
| `iife_block` | `= { ... }()` | B3/B4 + D* |
| `guard_chain` | 连续多条 `guard` | C1/C4/G4 |
| `manual_while_pad` | `while x.count < n` 补 key | —（慎用） |
| `padding_api` | `.padding(toLength:` | — |
| `map_flatmap` | `.map` / `.compactMap` 链 | E4 |
| `dual_if_predicate` | 连续 `if pred` + `if pred == false` | —（禁止） |
| `closure_route_table` | `[String: () -> Void]` 闭包路由 | D2/D4 |

**连续 3 版 peer 同为 `jobs_queue`，当前版仍是 `jobs_queue` → FAIL。**

---

## 高风险方法 / 文件（batch 必避让）

0703 batch 实测（`logs/horizontal-compare-ai_0703-r1-r10/`）：**KoData / KoWebLogic / KoDelegateLogic / KoWebScript** 横向最弱；下列同名方法 **max 骨架相似度曾 ≥0.85（或 1.00）**，**1B-select 须强制 vs peer 换 B 或 C（勿只换 D/E）**，禁止「第一直觉」结构族：

| 文件 | 0703 实测热点 | 易收敛结构族 |
|------|---------------|-------------|
| **KoWebSetup.swift** | **`ko_webUserContent`（max=1.00，十版同款）** | `closure_route_table`、脚本注册样板 |
| **KoWebLogic.swift** | `ko_webScriptOpenAppStoreReview`、`ko_webHandleScriptAuthAndLinks`（≥0.97） | `closure_route_table`、`dual_if_predicate` |
| **KoData.swift** | `ko_ordersSave`、`ko_orderLogFlush`、`ko_cryptoEncryptRisk`（≥0.95） | `switch-case` 调度、`prep_exec`、`string_plan` |
| **KoIAP.swift** | 全文件 `ko_iapHandle*`（**14** 法 vs 基线差异 &lt;0.15） | 全面 `switch+ternary`、`jobs_queue` |
| **KoDelegateLogic.swift** | 仅 **38%** 方法横向「好」；`ko_gestureShouldBegin` 等 | `dual_if_predicate`、锚点外骨架不变 |
| **KoWebScript.swift** | 仅 **27%** 方法横向「好」；**禁止**每版发明不同 `ko_KoWebScript*` 分裂 | 配置脚本拼装、loginConfig 族 |

**整文件重构时**：上表热点仍须体首 `// combo:`；有 peer 时对热点文件优先 `--method-by-method`。

**fix 阶段**：`horizontal_method_similar` FAIL 时 **换结构族重写**，**禁止**从 peer 分支 copy-paste 整方法（会引发 r6←r8 类连锁失败）。

---

## 与 strategy-catalog / patterns 的关系

| 文档 | 横向多样性要求 |
|------|----------------|
| [strategy-catalog.md](strategy-catalog.md) | **规划主入口**：登记 combo；同名禁与 peer **完整 combo** 相同；禁 **(B,D)** 与 peer 相同 |
| [patterns.md](patterns.md) | 禁止写法速查；**不是**规划菜单 |
| [refactor-strategies.md](refactor-strategies.md) | 防趋同：拒绝第一直觉；第 1 候选 B/D 往往 = peer 也会选 |

**避让优先级**：

| 阶段 | 规则 |
|------|------|
| **选型（1B-select）** | AI 给 **5** 个 combo；脚本**本地**选 vs peer 差异最大且合法的一条；底线同 catalog（≤3 次 agent 重选） |
| **交付（scan）** | `horizontal_method_similar` / streak；**不**再查 vs peer 配方撞车 |

（旧 L1/L2 配方撞车已在选型期完成；L3 streak 仍在交付。）

**P27 警示**：`padding(toLength:) ↔ 手动 while 补零` 须语义等价；手动循环易出 bug（见 r2），优先保留 API 或换其他结构族。

---

## 规划阶段必做（batch 第 N 版）

```
□ 读取 peer（--batch-r N 自动加载）
□ 对每个同名方法：列出 peer 已占 combo 与 (B,D)
□ **尽可能选 vs peer 配方差异大的 combo**（优先换 B/C 族；勿只换 D）
□ 本版须满足 catalog §横向 combo 距离底线（脚本 1B-select 验）
□ B/D 候选丢第 1 项；连续 2 peer 同结构族 → 本版 B 或 D 须换族
□ 禁止为过纵向校验照搬固定模板
```

**registry 格式**（协调者/脚本维护，非 agent stdout）：见 strategy-catalog §batch registry。

---

## 启用方式

**config.json**

```json
"horizontal_diversity": {
  "enabled": true,
  "max_similarity": 0.85,
  "hotspot_max_similarity": 0.80,
  "hotspot_streak_limit": 3,
  "method_by_method_files": ["KoData.swift", "KoWebSetup.swift", "…"]
  "batch_start_r": 2,
  "peer_min_r": null,
  "branch_template": "A_Stage/1.{r}_r{r}"
}
```

`peer_min_r`：横向 peer **起始 r**（低于此值的已交付版不参与快照/比对）。  
规则变更前的旧版（如 r17–r27 含换名假重构）应显式设 `peer_min_r: 28`，或 batch 时 `PEER_MIN_R=28` / `--peer-min-r 28`。

**run.py**

```bash
# batch-multi-version.sh 自动传入
python3 run.py -p ios --batch-r 5

# 排除规则前旧 peer
python3 run.py -p ios --batch-r 38 --peer-min-r 28 --only-file KoDelegateLogic.swift

# 手动指定 peer 分支
python3 run.py -p ios --peer-branches A_Stage/1.2_r2,A_Stage/1.3_r3

# 快照目录（离线比对）
python3 run.py -p ios --peer-snapshot-dir logs/version-diversity-r2-r16/KoData --batch-r 10
```

首版（本 batch 尚无 peer）跳过横向检查；纵向仍须相对 base 分支通过。

---

## 失败时怎么改

1. **换 combo**：保持语义，改 B 或 D 维（如 D1→D5、C3→C2+C4）；对照 catalog 各策略 §落地细则
2. **改 A 维**：吸收/拆子方法改变调用图（仍须语义等价）
3. **不要**：只改变量名、guard↔if、双 if 谓词、**从 peer 分支复制整段实现**（fix 时同样禁止）

---

## 参考

- 早期 batch 聚类样本：`logs/version-diversity-r2-r16/COMMON_METHOD_SIMILARITY_CLUSTERS.md`
- 策略目录：[strategy-catalog.md](strategy-catalog.md)
- 审查清单：[refactor-review.md](refactor-review.md) §五
