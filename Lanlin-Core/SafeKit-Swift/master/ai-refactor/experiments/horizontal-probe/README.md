# 单方法横向多样性探针（sandbox）

不依赖 iOS 工程。agent 只改本目录下的 `KoHorizontalProbe.swift`。

## 默认方法：`ko_baseHeadersAttrib`

| 理由 | 说明 |
|------|------|
| 体量 | ~12 有效行，单轮 agent ~2–3 分钟 |
| CFG | 双段 if/else + 可选 `if let`，B/C 维策略空间大 |
| 依赖 | 仅 `ko_get` + `inout` 字典，stub 即可 |
| 无 async | 无 `DispatchQueue` / completion，prompt 更短 |

## 文件

| 文件 | 作用 |
|------|------|
| `KoKernelStub.swift` | 最小 `ko_get`/`ko_set` stub |
| `KoHorizontalProbe.swift` | **探针 baseline**（每轮 agent 从此重置） |

## 跑实验

```bash
# 默认 sandbox，3 轮（无需 -p）
python3 ai-refactor/scripts/horizontal-probe.py --runs 3

# 只看 prompt
python3 ai-refactor/scripts/horizontal-probe.py --runs 2 --dry-run

# 从 iOS 工程重新提取别的方法（可选）
python3 ai-refactor/scripts/horizontal-probe.py -p /path/to/ios \\
  --method ko_postResolveUrl --extract-only
```

结果：`ai-refactor/logs/horizontal-probe/<method>/`（r1.swift、REPORT.md 等）
