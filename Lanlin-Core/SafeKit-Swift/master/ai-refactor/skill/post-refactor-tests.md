# 重构后行为回归测试（独立步骤 · post-refactor-tests）

> **定位**：`run.py` 流水线**之外**的独立步骤。AI 重构 + xcodebuild 通过后执行：**RunnerTests 是行为回归探针**，暴露 Core 中的 bug；失败时参考 `--base-branch` 检出的 `Core_test_temp` **修当前 Core**，而非改弱测试。
>
> **入口**（直接指定 iOS 工程目录）：
> ```bash
> python3 ai-refactor/post_refactor_tests.py -p /path/to/ios
> # 或
> ./ai-refactor/post-refactor-tests.sh -p /path/to/ios
> ```

---

## 一、前置条件（自动检查）

脚本启动后**先检查** iOS 工程是否已配置单元测试，**不满足则直接 SKIP**（exit 0，不跑后续步骤）：

| 检查项 | 要求 |
|--------|------|
| `RunnerTests/` | 目录存在 |
| `RunnerTests/KoPostTests.swift` | 文件存在（作为「已支持单元测试」的简单标记） |

仅当检查通过时，才执行 plan / scaffold / test / fix 全流程。

---

## 二、在整体流水线中的位置

```
run.py（不变）: 重构 → 审查 → KoAst → xcodebuild → 复审
                        ↓ 重构完成后另起一步（本 skill）
post-refactor-tests:
  plan → scaffold → 静态校验 ko_* 引用 → build-for-testing
                                              ↓ 编译失败
                                    按当前 Core API 修 RunnerTests → 重编译
                                              ↓ 编译通过
                                    xcodebuild test → 收集结果
                                              ↓ 有用例未 pass
                                    参考 Core_test_temp 修 Core → 重跑 test
                                              ↓ 超时仍未全过
                                    写入 PostRefactorTestNotes.swift
```

**RunnerTests 的角色**：固定行为标准（登录能进 Web、config+login 返回 code 0 等）。**不为通过测试而改弱断言**。

**`--base-branch`**：检出重构前 Core → `Core_test_temp`（只读参考；测试失败时 agent 自行查阅对应逻辑；流程结束删除）。

```bash
python3 ai-refactor/post_refactor_tests.py -p /path/to/ios --base-branch A_Stage/1.0
```

---

## 三、测什么（优先级）

| P | 套件 | 验证的 Core 行为 |
|---|------|------------------|
| P0 | `KoPostTests` | 真实 config → login，`code == 0` |
| P0 | `KoRequestParamsTests` | 请求参数字段格式正确 |
| P1 | `KoLoginFlowTests` | Start → 登录 → Web 页展示 |

---

## 四、写在哪、改哪

```
ios/
├── Runner/src/Core/              # 测试失败时主要修改此处
├── Runner/src/Core_test_temp/    # --base-branch 检出的 base 参考（只读，结束删除）
├── RunnerTests/                  # 回归标准；编译失败时改这里，用例失败时不改
└── ...
```

| 场景 | 改什么 |
|------|--------|
| **RunnerTests 编译失败** | 按当前 Core 最新 `ko_*` **只改 RunnerTests**，直到编过 |
| **RunnerTests 跑完有用例未 pass** | **只改 Core**，参考 `Core_test_temp` 的 base 逻辑 |

### 5.1 编译失败

对照当前 Core 最新 `ko_*`，**只改 RunnerTests** 里的调用/类型直到编过。

**不要改** `KoRequestParamChecks.swift` 的 `FieldSpec`（与编译无关）。例如 `oauthType` **只校验长度 1**，不校验必须是 `0` 或 `4`。

### 5.2 用例未 pass

1. 到 `Core_test_temp` 查 base 逻辑，**修 Core**
2. **例外**：Core 已对、仅 `KoRequestParamChecks` 规则写错（如 oauthType 被改成 `^0$`）→ 只修 `RunnerTests/Support/KoRequestParamChecks.swift`

---

## 六、与 run.py 的关系

| 步骤 | 工具 | 改 Core？ | 改 Tests？ |
|------|------|-----------|------------|
| 重构 | `run.py` | ✓ | ✗ |
| 行为回归（编译失败） | `post_refactor_tests.py` | ✗ | **✓** |
| 行为回归（用例未 pass） | `post_refactor_tests.py` | **✓** | ✗ |
