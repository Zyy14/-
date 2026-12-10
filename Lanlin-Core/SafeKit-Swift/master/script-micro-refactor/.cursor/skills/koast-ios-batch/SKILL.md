---
name: koast-ios-batch
description: >-
  KoAst default 三阶段批量（20→30→50）：自动生成 seed、跑批、按类型自动修 KoAst；
  iOS 标准化只改用户指定工程路径并在此仓库提交，batch worker 仅从该工程复制。
  Use for koast-ios-batch、验证 + iOS 路径、default 三批自动 seed。
disable-model-invocation: true
---

# KoAst iOS 三批验证（自动 seed + 自动修复）

## 触发

- `koast-ios-batch 验证 /path/to/.../ios`
- 记下用户给的 **`IOS`**（ios 目录）与 **`REPO`**（git 根 = `IOS` 的父目录）。
- `MICRO` = `script-micro-refactor` 根目录。

**默认行为：不等用户确认**——跑批失败 → 归类 → 修 → 验 → 提交 → 继续，直到本批清零或需用户决策。

## 工程边界（必须遵守）

| 位置 | 用途 | 能否改业务 Swift | 提交 git |
|------|------|------------------|----------|
| **`REPO` / `IOS`**（用户给的路径） | 唯一真相源；标准化、临时联调 | ✅ 只在这里改 | ✅ 只在这里 commit iOS |
| **`MICRO/batch/project/default/worker-*`** | 跑批用拷贝品 | ❌ **禁止**手改 | ❌ 不提交（在 .gitignore） |

- Worker 每个 seed 会 `git reset --hard`：**未在 `REPO` 提交的 iOS 改动不会进 batch**。
- 标准化或联调完成后：在 **`REPO` 内 commit** → 再 **`init-workers --force` 从 `REPO` 整库复制** 刷新 8 个 worker。
- KoAst / skill / batch 脚本改动：在 **SafeKit 根**（含 `script-micro-refactor/packages/KoAst`）提交。

**不要**在 worker 里改完再往回拷；**不要**对 `batch/project/` 做业务修复。

## 1. 刷新 batch 工程（从源复制）

```bash
REPO=<用户给的 git 根>
SEED_PROFILE_DEFAULT_REPO="$REPO" bash "$MICRO/batch/init-workers.sh" default --repo "$REPO" --force
```

何时必须 `--force`：

- 首次跑 default；
- **`REPO` 有新的 iOS commit**（含标准化）；
- 用户换了分支 / 工程路径。

仅 KoAst 变更、**`REPO` HEAD 未变**：可跳过 init（worker 每 seed 仍 reset 到拷贝时的提交，需与源 HEAD 一致；若源已前进请先 init）。

## 2. 自动生成三批 seed（互不相交）

```bash
GEN="$MICRO/.cursor/skills/koast-ios-batch/scripts/generate-seeds.sh"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
SEED20="$MICRO/batch/.generated_${STAMP}_20.txt"
SEED30="$MICRO/batch/.generated_${STAMP}_30.txt"
SEED50="$MICRO/batch/.generated_${STAMP}_50.txt"

"$GEN" 20 "$SEED20"
KOAST_SEED_CHAIN_FILE="$SEED20" "$GEN" 30 "$SEED30"
KOAST_SEED_CHAIN_FILE="$SEED30" "$GEN" 50 "$SEED50"
```

`batch/.generated_*.txt` 不必提交。

## 3. 按 20 → 30 → 50 跑批

```bash
cd "$MICRO"
bash batch/run-default.sh --seed-file "$SEED20"
# 本批 0 失败后再 30、50
```

失败：`batch/project/default/issues/<seed>.txt`、`failures.txt`。

## 4. 自动修复流程（每批）

1. 汇总失败，**按错误类型归类**。
2. **能靠 iOS 标准化一类解决的** → 只改 **`IOS` 下源文件** → **`git commit` 在 `REPO`** → **`init-workers --force`** → 用失败 seed 重跑 batch（仍在 worker 上跑，勿改 worker 源）。
3. 其余 → **KoAst 最小根因** + 单测 → SafeKit **`git commit`** → 重跑失败 seed。
4. 本批全绿 → 下一批（30 / 50）。

### iOS 标准化示例（改 `REPO` only）

| 症状 | 改法（`IOS/Runner/...`） |
|------|-------------------------|
| `ko_webUserContentHandlers.ucc: missing forwarded argument` | `func ko_webUserContentHandlers(ucc:…, vc:…)` + 调用点 `ucc:…, vc:` |
| `ko_ctxKey==` / 换行 `nil` | `(ko_ctxKey == nil)`；必要时 KoAst `repairKernelPropertyEqualitySpacing` |

跑批前清理源工程里误留的 **`KoR*.swift` 未跟踪文件**（`find IOS/Runner -name 'KoR*.swift' -delete` 或 `git clean`），避免 init 把脏产物拷进 worker。

## 5. 单 seed 快验（可选，在源工程）

仅在需要快速验证 **未跑 full batch** 时，可对 **`IOS`** 跑 `run.py`（会 in-place 改写，**跑完 `git restore` 源 `ios`**，避免污染 `REPO`）。常规验证应用 **worker + batch**。

```bash
KO_AST_PROJECT_ROOT="$IOS" python3 "$MICRO/run.py" -p "$IOS" --seed <seed>
```

## 脚本

`script-micro-refactor/.cursor/skills/koast-ios-batch/scripts/generate-seeds.sh`
