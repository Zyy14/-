# 跨工程使用

**无需复制** `ai-refactor/` 到目标仓库。skill 始终留在 SafeKit 工具目录，用 `-p` 指定目标 iOS 工程即可（与 `script-micro-refactor/run.py -p` 相同）。

## 示例

```bash
# 预览
python3 /Users/apple/Work/SafeKit-Swift/ai-refactor/run.py \
  -p /Users/apple/Work/CodeBase-Web-Eva-Swift/ios \
  --dry-run

# 正式跑（在目标仓库当前分支上直接重构）
python3 /Users/apple/Work/SafeKit-Swift/ai-refactor/run.py \
  -p /Users/apple/Work/CodeBase-Web-Eva-Swift/ios
```

注意：在当前分支上直接重构，不自动创建分支。

也可设置环境变量：

```bash
export KO_AST_PROJECT_ROOT=/path/to/ios/
python3 ai-refactor/run.py
```

## 路径解析


| 项                       | 规则                                                                   |
| ----------------------- | -------------------------------------------------------------------- |
| `-p`                    | iOS 工程根（含 `Runner/`）                                                 |
| `core_dir`              | 相对 `-p`，默认 `Runner/src/Core`                                         |
| `skill/`                | 始终在 `ai-refactor/skill`（工具目录内）                                       |
| `script-micro-refactor` | 优先 `{工程}/script-micro-refactor`，否则 `{SafeKit}/script-micro-refactor` |
| git                     | 从 `-p` 向上查找 `.git`                                                   |
| 日志                      | `ai-refactor/logs/{父目录名}-{ios目录名}/`                                  |


## config.json

`config.json` 中的路径均相对 `**-p` 工程目录**，不再写 `ios/` 前缀。