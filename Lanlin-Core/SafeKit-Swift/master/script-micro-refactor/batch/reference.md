# KoAst 批量验证 — 修 bug 参考

每个 stage 流程相同：跑完本批 → 汇总 issues → 修 KoAst → `--stage N` 重跑至全绿 → 下一批。

## 原则

1. **修 KoAst，不修 worker**：worker 在 `batch/project/default/worker-*`，每次 run 会 reset。
2. **最小改动**：能一行 guard 修就不整段重写。
3. **修复后确认无副作用**：`swift test` 全量 + 相邻形态回归 + 负例；不得误伤其他 pass。
4. **禁止硬编码**：不得为单个 seed / 业务类型名 / 方法名写特殊分支（不得已须论证并补负例测试）。
5. **先归类再改**：读 `issues/<seed>.txt` 的 `phase=pipeline|build` 与 error lines。
6. **复现单 seed**：`python3 run.py -p <ios> --seed <seed>`，必要时加 xcodebuild。

**完整规范**：见 [`fix-policy-batch.md`](fix-policy-batch.md)（koast-fix prompt 会自动注入）。

## 常见问题

### Regroup / L2 delegate 嵌套

- delegate 文件用 append 写入；`findMatchingCloseBrace` 需 string-aware。

### Regroup 孤儿文件删太早

- 仅当类型已在别处存在时才删 orphan。

### return-wrap 临时变量重名

- carrier 临时变量用 `retWrap` 等唯一名。

### shuffle / augment / labels

- 查 `KoRegroup*`、`transform params` 与 seed 相关分支；加单测锁定 seed。

### pipeline OK、build FAIL

- KoR 调用签名 sync 漏改、access path 错误、重复 symbol。

## 验证闭环

```bash
cd packages/KoAst && swift test
python3 batch/batch_validate.py -p /path/to/ios -v default --stage N
```
