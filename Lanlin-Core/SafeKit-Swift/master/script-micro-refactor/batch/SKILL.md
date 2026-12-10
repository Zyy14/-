---
name: koast-batch-validate
description: >-
  Runs staged KoAst batch validation in four batches (10/20/30/40 seeds per stage,
  100 unique seeds total). Each stage uses disjoint seeds and the same workflow:
  run all seeds in the batch, fix KoAst bugs after the batch completes, re-run
  until all pass, then proceed to the next stage. Use for default batch validate
  or -v default staged validation.
disable-model-invocation: true
---

# KoAst 分阶段批量验证

四个 **stage**，流程完全相同。**各 stage seed 互不重复**（合计 100 个唯一 seed）：

| Stage | 本批 seed 数 | 累计唯一 seed |
|-------|-------------|---------------|
| 1 | 10 | 10 |
| 2 | 20 | 30 |
| 3 | 30 | 60 |
| 4 | 40 | 100 |

seed 文件：`batch/project/default/staged/stage_N.txt`（由 `anchor.txt` 起连续分钟生成，各 stage 切片不重叠）。

## 每个 stage 的流程（都一样）

1. **跑完本批** — 本 stage 全部 seed 都跑完（单个失败不中断其余 seed）
2. **汇总** — 看 `failures.txt` / `issues/`
3. **修复** — 失败时自动 koast-fix；须遵守 [`fix-policy-batch.md`](fix-policy-batch.md)（最小改动、回归检查、禁止硬编码）
4. **重跑本批** — 重建 `ko-ast` 后自动重跑本 stage，直到 **0 失败** 或达到 `--max-fix-rounds`
5. **下一批** — 本 stage 全绿后，才进入 stage N+1

`--all` 只是把 stage 1→4 串起来：某一 stage 未全绿则停，不自动进下一批。

## 入口

```bash
python3 batch/batch_validate.py -p /path/to/ios -v default --stage 1
python3 batch/batch_validate.py -p /path/to/ios -v default --stage 2
python3 batch/batch_validate.py -p /path/to/ios -v default --all
```

示例（stage 1，10 个 seed）：

```
--stage 1 → 10 个全跑完 → 有 3 个失败 → 自动 koast-fix → 重跑 stage 1 → 10/10 全绿
→ --stage 2（20 个新 seed，不含 stage 1）→ 同样流程 → … → stage 4（40 个新 seed）
```

`-p`：iOS 工程根（含 `Runner/`），或 git 根（含 `ios/Runner/`）。  
`-v`：`1.0` / `1.1` / `default`（`1.3`、`swift13` 为兼容别名）。

同目录还有：`validate.sh`、`init-workers.sh`、`run-default.sh` 等；分阶段入口用 `batch_validate.py`。

## 阶段清单

```
- [ ] Stage 1 — 10 seeds — 跑完 → 修 bug → 全绿
- [ ] Stage 2 — 20 seeds — 跑完 → 修 bug → 全绿
- [ ] Stage 3 — 30 seeds — 跑完 → 修 bug → 全绿
- [ ] Stage 4 — 40 seeds — 跑完 → 修 bug → 全绿
```

## 失败时（Agent）

1. `batch/project/default/batch.log`、`failures.txt`
2. `batch/project/default/issues/<seed>.txt`
3. 修 `packages/KoAst/Sources/`，最小 diff
4. `cd packages/KoAst && swift test`
5. `--stage N` 重跑至通过

详见 [reference.md](reference.md)。

## 安装为 Cursor Skill（可选）

```bash
ln -sf "$(pwd)/batch" ~/.cursor/skills/koast-batch-validate
```
