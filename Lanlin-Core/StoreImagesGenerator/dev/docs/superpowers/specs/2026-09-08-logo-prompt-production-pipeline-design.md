# Logo Prompt 生产链路设计

## 目标

建立一条独立于现有本地 Logo workflow 的 Logo 生产链路。设计人员在配置台维护可复用的 Prompt 逻辑，生产页面只读取已发布版本并生成 Logo。

本次范围包含三类输入：

1. 全局可复用的本地优质 Prompt 素材。
2. 设计上传的单个 Logo 示例及其多维度分析结果。
3. 设计人员手动新增的维度、方向、组合规则和禁止项。

任何候选内容都不能直接覆盖生产配置，必须经过候选批次、审核和发布。

## 产品边界

### 设计配置台

设计配置台负责维护 Prompt Package：

- 基础 Prompt 和高级模板。
- 主题设计维度及其方向。
- 条件组合规则和禁止项。
- 参考图及其用途。
- Prompt 素材引用关系。
- 候选批次、版本、对比和回滚。

### Logo 生产页

生产页不编辑 Prompt 逻辑，只负责：

- 输入产品名称、描述和 Logo 要求。
- 选择已发布主题。
- 上传参考图。
- 选择少量设计偏好。
- 调用 Prompt Compiler 生成最终图片 Prompt。
- 调用图片 Provider 并保存结果、版本和最终 Prompt。

生产页不得读取设计草稿，不得隐式使用未发布的 Prompt。

## Prompt 素材库

本地已有的优质 Prompt 导入为全局 Prompt Seed，不直接作为某个主题的生产配置。

每条 Seed 至少包含：

- `id`、名称和 Prompt 正文。
- 标签、适用主题和适用维度。
- 质量评分、设计备注和来源。
- 创建时间、更新时间和停用状态。

主题可以引用 Seed；发布时固化 Seed 的内容快照和来源版本，后续全局 Seed 修改不会悄悄改变已经发布的主题版本。

Seed 支持搜索、筛选、复制、停用和版本追踪。设计人员可以以 Seed 为基础创建新的候选方向，但不能修改原始 Seed 的历史内容。

## Logo 示例分析

设计上传单个 Logo 后，系统创建独立的分析记录，不自动修改主题。

分析结果按维度返回：

- 维度名称和稳定 ID。
- 中文视觉观察。
- 英文 `prompt_fragment`。
- 置信度。
- 图片证据。
- 建议目标模块。
- 是否建议创建新方向。

第一版支持两种分析模式：

- **匹配现有维度**：将结果映射到主题已有维度，可选择复用、创建新方向或忽略。
- **重新发现维度**：不继承旧维度结构，从示例重新提出维度和方向，作为新主题候选批次的起点。

当前需求默认使用“重新发现维度”。单图分析的内部数据结构按多图扩展设计，未来可增加共同特征、差异特征和参考图集合分析。

分析结果必须经过设计审核后才能进入候选批次。系统展示分析证据和置信度，避免黑盒结果直接生效。

## 候选批次

候选批次是生产配置和分析结果之间的隔离层：

```text
Prompt Seed + Logo Analysis + 手动编辑
                    ↓
            Candidate Batch
              ├── 方案 A
              ├── 方案 B
              └── 方案 C
                    ↓
              设计审核/对比
                    ↓
             Prompt Package Draft
```

每个候选方向记录来源：Seed、Logo 分析、设计手动编辑或模型合并。每个候选批次支持：

- 方案级保留、淘汰和复制。
- 维度级重新生成。
- 单方向编辑和删除。
- 使用样例输入编译 Prompt。
- 生成少量测试 Logo 并进行对比。
- 局部回滚和批次整体回滚。

## Prompt Package 数据模型

Prompt Package 使用结构化模块作为主模型，同时保留高级模板入口：

```json
{
  "theme": "word",
  "dimensions": [
    {
      "id": "text_form",
      "name": "文字造型",
      "options": [
        {
          "id": "soft_rubber",
          "name": "软胶字",
          "description_zh": "边角圆润，带有柔软的体积感",
          "prompt_fragment": "rounded soft rubber lettering...",
          "sources": ["seed_001", "analysis_001"],
          "enabled": true
        }
      ]
    }
  ],
  "rules": [
    {
      "when": {"text_form": "soft_rubber"},
      "append": "keep letter edges clean..."
    }
  ],
  "template": [
    "product_context",
    "dimensions",
    "rules",
    "negative_constraints"
  ]
}
```

普通模式通过表单维护模块；高级模式允许设计编辑带变量的 Prompt 模板。高级模板只能使用声明过的变量和规则，不能执行任意代码。

## 版本与发布

状态流转：

```text
候选批次 → 草稿 Prompt Package → 测试生成 → 待发布 → active revision
                                                    ↓
                                              历史版本/回滚
```

发布时保存：

- Prompt Package 完整快照。
- Seed 内容快照及来源版本。
- 示例图分析记录和资产 ID。
- 编译规则版本。
- 发布人、变更说明和发布时间。

生产任务保存 active revision ID、维度选择、参考图 ID、最终 Prompt 和图片结果。

## 生成页数据流

```text
生产输入
  ↓
读取主题 active revision
  ↓
按规则选择/组合维度方向
  ↓
编译最终 Prompt
  ↓
调用图片 Provider
  ↓
保存任务、版本、Prompt、参考图和结果
```

生产页允许重新生成当前任务，但不能修改已发布 Prompt。需要改变 Prompt 时，必须回到设计配置台创建新草稿并发布新版本。

## 错误与安全边界

- 草稿、候选和 active revision 使用不同标识，不允许路径或 ID 越权访问。
- Prompt Compiler 对未知变量、循环规则和无效条件返回结构化错误。
- 单图分析失败可以重试，不改变已有候选。
- Provider 失败只影响当前生成任务，不改变 Prompt Package。
- 发布前必须通过模板、规则和 Prompt 编译校验。
- 生产页遇到 active revision 缺失时阻止生成并展示可操作错误。

## 实施阶段

1. 导入并整理全局 Prompt Seed 库。
2. 建立结构化 Prompt Package 和 revision 存储。
3. 将现有设计配置台改造成候选批次和发布流程。
4. 接入单图分析的“重新发现维度”模式。
5. 建立新的 Logo 生产页和独立 Prompt Compiler。
6. 增加测试生成、版本对比和局部回滚。
7. 新生产页稳定后，保留旧 Logo workflow 作为兼容入口，不再作为新流程默认路径。

## 验收标准

- 设计可以导入、搜索、引用和复制本地优质 Prompt。
- 设计上传一张 Logo 后，可以得到多个结构化维度和候选方向。
- 分析结果不会自动覆盖主题或生产配置。
- 设计可以对候选方向进行编辑、删除、重生成和局部回滚。
- 发布后生产页只使用 active revision。
- 每次生成可以追溯到 Prompt 版本、Seed、分析记录和最终 Prompt。
- 旧版本可以整套回滚，单个维度可以局部回滚。
