# script-micro-refactor

KoAst 微重构工具包：流水线脚本 + `packages/KoAst` 编译器。可独立成 git 仓库，通过 `-p` 指定目标 iOS 工程目录。

原 `ios/scripts` 与 `ios/tools` 保持不变；本目录为重组后的副本。

## 目录结构

```
script-micro-refactor/
  run.py                  # CLI 入口（默认跑完整流水线）
  lib/
    paths.sh              # PROJECT_ROOT / KO_AST 路径解析
    ko-ast-lib.sh         # release 二进制构建与运行
  packages/KoAst/         # Swift 工具链
  scripts/
    transform-all.py      # 完整流水线
    format-runner.sh
    validate/             # 单步 / seed 验证
  temp/
    batch/                # 多 seed 批量测试与验证
    regroup/              # regroup 调试闭环
    agent/                # Cursor Agent 自动修复
  var/                    # 运行时日志与缓存（gitignore）
```

## 用法

**PROJECT_ROOT** = 含 `Runner/` 的 iOS 工程根目录（当前 monorepo 中为 `ios/`），不是 git 仓库根。

```bash
cd ios/script-micro-refactor

# 指定目标工程，跑完整流水线
python3 run.py -p /path/to/ios/
python3 run.py -p ./ --seed 88

# 嵌入 monorepo 且 cwd 在上级 ios/ 时可省略 -p（默认上级 ios/）
python3 run.py --seed 88
```

路径解析优先级：`-p` → `KO_AST_PROJECT_ROOT` → 本包上级目录。

辅助子命令（验证、批量测试等）仍可通过 `validate`、`batch`、`regroup` 调用，见 `python3 run.py --help`。

## 环境变量

| 变量 | 说明 |
|------|------|
| `KO_AST_PROJECT_ROOT` | 目标 iOS 工程根目录 |
| `KO_AST_SEED` | 默认 transform seed |
| `KO_AST_PROFILE=1` | regroup 性能分析 |
| `KO_AST_CURSOR_MODEL` | cursor-fix 使用的 agent 模型 |
