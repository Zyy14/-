# Logo Prompt Studio 设计

**日期：** 2026-09-01
**状态：** 已确认
**涉及仓库：** `StoreImagesGenerator`、相邻 `chatgpt-image`

## 1. 背景

StoreImagesGenerator 已有 Logo 工作台，并通过子进程 bridge 复用相邻
`chatgpt-image` 仓库的 Logo 与启动图生成能力。当前页面只能选择 Logo 主题和生成模式，
不能解释某个主题由哪些模块组成、最终 Prompt 如何合成，也不能让设计人员安全地修改、
验证和发布这些规则。

产品需要一套面向设计人员的 Logo Prompt 调试页，支持：

- 查看不同主题的类别、维度、风格、参考库和合成规则；
- 新增、编辑、复制、停用某个维度中的设计方向；
- 用中文描述与参考图生成英文 Prompt 片段；
- 从一张 Logo 按当前主题的多个维度进行结构化拆解；
- 把拆解结果分别加入维度池，或保存为有关联的“组合方向”；
- 对生产版本、历史版本和未发布草稿做 Prompt 与生成效果 A/B 对比；
- 发布新版本、查看完整修改历史、整主题回滚或局部恢复模块；
- 让发布后的配置直接作用于后续 Logo 生产任务，同时保证运行中任务可复现。

## 2. 当前系统与关键问题

### 2.1 已有跨仓库边界

StoreImagesGenerator 的 `core/logo_runtime.py` 和 `core/logo_jobs.py` 通过
`chatgpt-image/logo_bridge.py` 的 JSON 文件协议启动 Logo 子进程、读取 JSONL 事件、
归档 Logo 和启动图。主项目是任务和最终项目资产的事实源；`chatgpt-image` 负责图片生成。

这条边界继续保留。StoreImagesGenerator 不 import 兄弟仓库代码，也不直接修改兄弟仓库
的配置、版本历史或运行时资产。

### 2.2 当前主题不是单一 Prompt

Logo 主题由多层数据共同产生最终 Prompt：

| 主题 | 类别 / 分支 | 主要维度 |
|---|---|---|
| Cartoon | 7 个母题，并有母题到具体 IP、兼容风格的关系 | 13 个：色温、主色、表情、背景、装饰、手势、社交元素、构图、取景、脸型、环境、文字排版、文字衬底 |
| Beauty | anime 与 silhouette 两个分支 | anime 11 个维度，silhouette 8 个维度；两个分支使用不同矩阵和硬约束 |
| Fruit | 8 个类别，分为 suggestive 与 playful | 两个分支均为 6 个维度，但候选值和质量规则不同 |
| Word | 6 个文字类别 | 8 个：字形、描边、字面处理、填色、效果、构图、装饰、背景 |

每个主题还拥有独立的 `styles.json`、`prompt_library.json`、
`feedback_library.json`、历史优质 Prompt、主题硬约束，以及 App 名、产品描述、Logo 要求等
运行时输入。

### 2.3 CLI 与主项目 bridge 的 Prompt 路径存在分叉

`chatgpt-image` CLI 的完整路径会选择类别、风格和变体组合，并把它们注入 direct 或 llm
合成流程。当前供 StoreImagesGenerator 使用的 programmatic 路径经过简化：

- programmatic direct 主要使用参考 Prompt 加运行时后缀，没有完整注入类别、combo 和 style；
- programmatic llm 没有预分配完整 combo；
- 调试页若在主项目中重新模拟一套合成逻辑，会形成第三套规则。

因此本功能必须先建立 `chatgpt-image` 内部唯一的统一 Prompt Compiler，再让 CLI、现有
生产 bridge 和新调试页共同使用。统一后的生产行为以 `chatgpt-image` 完整主题规则为准，
通过影子比较和 feature flag 分阶段切换，不能一次性无记录地改变现有产出。

## 3. 目标与非目标

### 3.1 目标

1. `chatgpt-image` 成为 Logo 主题定义、版本历史、Prompt 编译和发布的唯一事实源。
2. 调试与生产使用同一个 Compiler 和同一份主题 revision。
3. 页面由主题 Schema 动态驱动，不为四个主题分别硬编码表单。
4. 设计人员可以创建新的设计方向，而不只是修改频率或启用状态。
5. 历史 revision 不可变；所有回滚和局部恢复都产生新 revision。
6. 一张 Logo 可以被拆解成多个维度，并能保留跨维度搭配关系。
7. 参考图可以逐张选择“仅分析”或“同时参与生产生图”。
8. 新主题、新维度和新模块类型都有明确扩展入口。

### 3.2 非目标

- 第一阶段不建设完整账号系统或复杂 RBAC；
- 不让设计人员选择模型、Provider、凭据、文件路径或 bridge 命令；
- 不使用 Git commit 作为产品侧版本数据库；
- 不允许页面直接修改 Python 常量或任意仓库文件；
- 不在本功能中新增 Logo 主题；现有代码里的 `flat_social` 只作为扩展能力验证，不纳入首期生产范围；
- 不保证图片模型在相同输入下逐像素确定；A/B 对比用于设计判断，不作为像素回归测试。

## 4. 核心设计决策

### 4.1 声明式主题 Schema

每个主题 revision 由声明式模块组成。前端只认识模块的通用结构，不认识
`letter_style`、`pose_type` 等具体业务字段。

首期模块类型：

- `identity`：主题名称、说明、生产启用状态、必需运行时输入；
- `categories`：类别、分支、描述、权重和兼容关系；
- `dimension/<id>`：单个维度的名称、设计人员文案、候选项、权重、依赖和启用状态；
- `styles`：风格名称、Prompt keywords、权重和类别白名单；
- `references`：参考、反馈和历史优质 Prompt，以及启用状态；
- `rules`：主题、分支和质量硬约束；
- `recipes`：跨维度组合方向；
- `direct_template`：direct 模式的合成结构；
- `llm_template`：LLM instruction 的结构与输出约束；
- `img2img_template`：带生产参考图时的合成结构与参考图使用约束。

每个模块带稳定 `module_type` 和 Schema 版本。每个维度和候选项使用不可复用的稳定 ID；
显示名称可以修改，recipe 和历史记录始终按 ID 引用。

前端内置通用 editor renderer：枚举列表、带权候选列表、规则、模板、参考库和 recipe。
新增主题或新增已有类型的维度无需修改前端。新增模块类型时，必须同时注册：

1. Schema validator；
2. Compiler resolver；
3. Analyzer adapter；
4. 前端 editor renderer。

未知模块类型会阻止发布，不会被静默忽略。

### 4.2 不可变 Revision 与模块级内容寻址

历史按整个主题保存完整快照，但内部模块使用 SHA-256 内容哈希去重。运行时数据目录由
`chatgpt-image` 配置 `LOGO_PROMPT_STUDIO_DATA_DIR` 指定，默认位于其
`output/logo_prompt_studio/`。

建议布局：

```text
logo_prompt_studio/
  active.json
  blobs/<sha256>.json
  assets/<sha256>.<ext>
  themes/<theme>/revisions/<revision_id>.json
  drafts/<draft_id>.json
  comparisons/<comparison_id>/manifest.json
  locks/
```

revision manifest 至少包含：

```json
{
  "schema_version": "1.0",
  "revision_id": "word-r000019-a1b2c3d4",
  "theme": "word",
  "parent_revision_id": "word-r000018-9f8e7d6c",
  "created_at": "2026-09-01T10:00:00Z",
  "created_by": "designer-name",
  "change_note": "恢复旧描边并增加果冻字组合",
  "modules": {
    "identity": "sha256:1111111111111111111111111111111111111111111111111111111111111111",
    "categories": "sha256:2222222222222222222222222222222222222222222222222222222222222222",
    "dimension/letter_style": "sha256:3333333333333333333333333333333333333333333333333333333333333333",
    "dimension/outline_system": "sha256:4444444444444444444444444444444444444444444444444444444444444444",
    "styles": "sha256:5555555555555555555555555555555555555555555555555555555555555555",
    "references": "sha256:6666666666666666666666666666666666666666666666666666666666666666",
    "rules": "sha256:7777777777777777777777777777777777777777777777777777777777777777",
    "recipes": "sha256:8888888888888888888888888888888888888888888888888888888888888888",
    "direct_template": "sha256:9999999999999999999999999999999999999999999999999999999999999999",
    "llm_template": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "img2img_template": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  },
  "validation": {"status": "passed", "compiler_smoke": true},
  "evidence_ids": ["cmp_20260901_word_r18_draft_01"]
}
```

draft 是从某个 `base_revision_id` 派生的可变工作区。发布时在主题锁内完成：

1. 校验 draft 和 base revision；
2. 把新模块写成不可变 blob；
3. 写 revision manifest；
4. 原子更新 `active.json`；
5. 回读 active revision 并执行 Compiler smoke test。

`active.json` 只保存 `theme -> revision_id`。生产任务启动时立即解析并固定 revision，之后的
发布或回滚不影响运行中任务。

### 4.3 整体回滚与局部恢复

历史 revision 永不原地修改。

- **整主题回滚：** 以目标历史 revision 的全部模块创建新 draft，校验后发布新 revision；
- **局部恢复：** 以当前 active revision 创建 draft，从目标历史 revision 拣选一个模块 blob；
- **单维度恢复：** 因每个 `dimension/<id>` 独立版本化，只替换该维度模块；
- **发布结果：** 无论整体还是局部恢复，最终 revision 都是完整可复现主题快照。

历史页展示 revision、父版本、发布人、说明、模块 diff、验证状态、A/B 证据和恢复入口。

### 4.4 组合方向 Recipe

把参考 Logo 分析出的多个结果完全拆散后随机重组，会丢失原图中各视觉特征的协同关系。
因此 `recipes` 是一等模块。

recipe 包含：

- 稳定 ID、设计人员名称、说明、启用状态和抽取权重；
- `dimension_id -> option_id` 绑定；
- 每个绑定的模式：`hard`、`preferred`；
- recipe 级参考图及其用途；
- 适用主题分支、类别和兼容条件。

生成时先决定是否抽中 recipe：

1. `hard` 绑定必须使用指定选项；
2. `preferred` 绑定优先使用指定选项，冲突时按显式兼容规则处理；
3. 未绑定维度继续从普通候选池抽取；
4. 选择结果、recipe、随机 seed 和所有维度 option ID 写入生成元数据。

这样既能保留一个参考 Logo 的完整设计语言，又不会把生产退化成固定模板。

## 5. 面向设计人员的交互

### 5.1 页面入口与信息架构

在现有 Logo 工作台提供“Logo 主题调试”入口，打开独立页面。页面、静态资源和 API 模块
独立于现有 `templates/index.html` 与大型 `static/app.js`，但复用现有项目列表和 Logo 数据。

默认界面只显示设计语言：

- 主题：卡通、美妆、水果、文字；
- 调整项目：文字造型、描边与层次、颜色风格、背景效果等；
- 候选设计方向；
- 中文描述、参考图、出现频率；
- 单项测试、A/B 对比、历史版本和发布。

默认不显示 module ID、JSON、数值权重、模板引用、LLM instruction 或 Compiler trace。
技术内容集中到“高级详情”，设计人员无需打开即可完成完整工作。

### 5.2 编辑单个维度选项

设计人员进入一个调整项目后，可以：

- 新增候选；
- 编辑名称、中文视觉描述、英文 Prompt 片段和出现频率；
- 复制已有候选作为起点；
- 停用候选；
- 上传多张参考图并逐张设置用途；
- 固定该候选单独测试；
- 与当前生产 revision 生成前后对比。

新增候选的默认流程：

1. 输入中文名称和视觉描述；
2. 上传可选参考图；
3. 逐张选择“仅分析”或“同时作为生产生图输入”；
4. 调用多模态分析生成英文 Prompt 片段；
5. 在高级详情中可人工修改英文片段；
6. 固定新候选做 A/B 出图；
7. 保存到 draft，随新 revision 发布。

“出现频率”在基础界面显示为偶尔、适中、经常。底层保存规范化数值权重，但不要求设计人员
理解数值。

### 5.3 从 Logo 分析多个维度

设计人员上传一张 Logo 后：

1. 系统建议主题，设计人员确认或修改；
2. Analyzer 加载该主题 revision 的分支、类别和动态维度；
3. 对每个维度输出结构化分析；
4. 与现有候选库做语义匹配；
5. 设计人员逐项决定沿用已有、新建候选、编辑或忽略；
6. 设计人员选择拆分加入维度池、保存为 recipe，或同时执行两者；
7. 保存 recipe 时确认哪些维度是必须锁定、优先使用或保持自由；
8. 固定分析结果做整体 A/B 测试。

Analyzer 的单维结果至少包含：

- `dimension_id`；
- 中文观察摘要；
- 建议中文名称；
- 建议英文 Prompt 片段；
- 匹配的已有 `option_id` 和相似度；
- 置信度；
- 图中可见依据；
- 建议动作。

低置信度和疑似重复结果必须人工确认，不会自动写入 draft。

### 5.4 版本与生成效果对比

对比对象可以是：

- 当前生产 revision 与 draft；
- 两个历史 revision；
- 历史 revision 与 draft。

每次对比固定：

- App 输入或手动测试输入；
- 主题、模式和适用分支；
- Compiler 随机 seed；
- 类别、recipe 和维度选项，或明确选择“各版本使用自己的默认值”；
- Provider、尺寸和每侧生成数量。

Compiler seed 只保证选材和 Prompt 编译可复现，不保证图片模型像素确定。每侧允许生成
1 至 4 张。对比记录保存输入、revision、draft hash、所有选项 ID、LLM instruction、最终
图片 Prompt、参考图、Provider、模型、图片和设计评价。

当固定选项在另一个 revision 中不存在时，页面明确标记不兼容，并要求设计人员选择共同选项
或让各版本使用各自默认值，不能静默替换。

## 6. 参考图语义

每张参考图使用内容哈希存储，并独立设置用途：

- `analysis_only`：用于多模态分析、Prompt 生成和设计验收，不发送给生产图片模型；
- `generation_input`：除分析外，在该 option 或 recipe 被选中时作为实际图片输入。

默认值是 `analysis_only`。设计人员不能选择具体 Provider。

Compiler 解析完成后返回需要参与生产的参考图集合。Image Generator 根据集合路由：

- 集合为空：继续走服务器配置的文字生图 Provider；
- 集合非空：使用服务器配置的、支持图片输入的 Provider；
- 环境没有兼容 Provider：草稿验证失败并阻止发布；
- 运行时绝不静默丢弃参考图或降级为纯文字生成。

格式、大小、解码、内容哈希和路径都由服务端校验。外部请求只能使用资产 ID，不能传入任意
绝对路径。

## 7. 跨仓库架构

### 7.1 StoreImagesGenerator 职责

新增独立 Logo Prompt Studio Web 模块，负责：

- 页面与交互；
- 复用项目输入；
- 参考图临时上传；
- API 参数校验；
- 分析和 A/B 任务的异步进度；
- 安全展示对比和历史资产；
- 把结构化请求交给 `chatgpt-image` bridge。

建议边界：

- `web/logo_prompt_studio.py`：Blueprint、页面和 API；
- `core/logo_prompt_bridge_client.py`：受控子进程协议、超时和结果校验；
- `core/logo_prompt_jobs.py`：分析与对比任务编排；
- `templates/logo_prompt_studio.html`；
- `static/logo_prompt_studio.js`、`static/logo_prompt_studio.css`。

具体文件拆分可在实施计划中根据现有模块大小调整，但不得把全部逻辑继续加入现有
`static/app.js`。

### 7.2 chatgpt-image 职责

新增 Prompt Studio 内核，负责：

- Theme Repository；
- Schema validator 和版本迁移；
- Draft、revision、blob、asset、active pointer 和锁；
- Schema-driven Analyzer；
- 统一 Prompt Compiler；
- recipe 解析；
- 参考图用途解析和 Provider 能力路由；
- 分析、编译、对比、发布和恢复 bridge actions；
- 生产生成元数据中的 revision 和 trace。

建议模块边界：

- `logo_prompt_studio/schema.py`；
- `logo_prompt_studio/repository.py`；
- `logo_prompt_studio/compiler.py`；
- `logo_prompt_studio/analyzer.py`；
- `logo_prompt_studio/comparison.py`；
- `logo_prompt_studio/migration.py`；
- `logo_prompt_bridge.py`。

现有 `logo_bridge.py` 的生产协议保持兼容；它在内部改用统一 Compiler，并在结果 metadata 中
增加 revision、recipe、selection trace 和参考图用途。Prompt Studio 使用独立 bridge，避免
把已有生产协议扩展成混合职责的大型 action switch。

### 7.3 Bridge 协议

`logo_prompt_bridge.py` 沿用绝对 request/events/result 文件协议和受控工作目录，支持短操作与
异步长操作。首期 actions：

- `catalog`、`get_theme`；
- `list_revisions`、`get_revision`、`diff_revisions`；
- `create_draft`、`get_draft`、`update_module`、`discard_draft`；
- `ingest_asset`；
- `analyze_logo`；
- `compile_prompt`；
- `compare`；
- `validate_draft`；
- `publish_draft`；
- `restore_to_draft`；
- `resolve_asset`。

所有 action 使用严格 Schema、结构化错误码和安全资产 ID。分析与对比通过 JSONL 事件报告
阶段和单侧结果；短查询直接返回 result。StoreImagesGenerator 不解析 stdout 文案判定状态。

## 8. 统一 Compiler 与生产数据流

统一 Compiler 接收：

- theme revision 或 draft snapshot；
- App 名、产品描述、Logo 要求和显示开关；
- direct / llm / img2img 模式；
- 可选 recipe、类别、维度固定值；
- Compiler seed。

输出：

- 解析后的主题、分支和类别；
- recipe 选择；
- 每个维度的 option ID 与 Prompt 片段；
- 风格和参考样例；
- LLM instruction；
- 最终 image prompt；
- production reference asset IDs；
- revision ID、snapshot hash、Compiler seed；
- 可安全持久化的完整 selection trace。

生产顺序：

1. Logo 任务启动并固定 active revision；
2. 根据配置决定是否抽 recipe；
3. 应用 hard、preferred 和自由维度；
4. 统一 Compiler 生成 Prompt 与 trace；
5. 收集 `generation_input` 参考图并去重；
6. 根据是否有参考图选择服务器配置的 Provider；
7. 生图；
8. 把 revision、recipe、选项、Prompt、参考图和 Provider 写入现有 Logo meta；
9. 启动图继续复用现有流程。

CLI、`generate_logo_programmatic` 和调试 bridge 均委托该 Compiler，不能再各自拼 Prompt。

## 9. 错误、并发与安全

### 9.1 用户可恢复错误

- Analyzer 置信度低：标记需要确认；
- 疑似重复候选：展示已有项，由设计选择；
- 分析或 A/B 一侧失败：保留 draft、上传图和成功侧，可只重试失败步骤；
- 参考图不能用于当前生产环境：允许改成仅分析后重新校验；
- 历史固定项在另一 revision 不存在：要求重新选择比较策略。

### 9.2 阻止发布的错误

- Schema 或模块引用非法；
- 必需维度没有启用候选；
- recipe 引用失效或存在不满足的兼容关系；
- direct / llm 模板引用不存在的字段；
- production reference 没有兼容 Provider；
- draft base revision 已不是当前 active 且未显式合并；
- 发布人、修改说明或验证结果缺失。

错误在对应调整项展示设计人员可理解的中文信息；完整结构化诊断放高级详情和日志。

### 9.3 并发与原子性

- draft 记录 `base_revision_id` 和自身更新版本；
- 更新使用乐观锁，防止同一 draft 的旧页面覆盖新修改；
- 发布在主题级锁内执行；
- active 已变化时返回冲突，要求基于新 active 合并；
- blob、revision 和 active 都使用临时文件加原子 rename；
- active 只会指向完整且已验证的 revision。

### 9.4 Active 不可读

运行进程可以继续使用最后一次已验证的内存快照并产生高优先级告警。新进程如果无法读取任何
安全快照，则 Logo 任务明确失败；不能静默退回隐藏的旧 Python 规则。

### 9.5 权限与审计

首期按内部工具部署，不新增完整 RBAC。读写能力由服务端配置开关控制：

- 读模式允许查看、编译和历史对比；
- 写模式允许创建 draft、上传参考图和发布；
- 发布必须填写发布人和修改说明；
- revision 记录所有模块 diff 和证据；
- 预留 `actor_provider` 接口，未来接入真实登录身份后替换手工发布人字段。

## 10. 发布验证

发布前必须自动完成：

1. 主题、分支、类别、维度、候选项和稳定 ID 校验；
2. 每个必需维度至少一个启用候选；
3. recipe 绑定和跨维度兼容校验；
4. 各适用模式至少一组离线 Compiler fixture；
5. 模板占位符和输出结构校验；
6. 参考图格式、哈希、用途和 Provider 能力校验；
7. base revision 冲突检查；
8. 发布人、修改说明、模块 diff 和测试证据检查；
9. 原子发布后回读；
10. 新 active revision 的 Compiler smoke test。

真实图片 A/B 是强烈建议的发布证据，但不作为所有小型纯文案修正的硬门槛，以免把外部模型
可用性变成配置发布的单点阻塞。涉及新候选、recipe 或 production reference 的发布必须至少
保存一次 A/B 或固定候选测试结果。

## 11. 测试策略

### 11.1 chatgpt-image

- Theme Schema 解析、未知类型拒绝和 Schema 迁移；
- 模块 hash 去重、资产 hash、revision 完整性；
- draft CRUD、乐观锁、发布冲突和原子 active 切换；
- 整体回滚、模块恢复和单维度恢复；
- 四个主题 direct / llm 的 Compiler 固定 seed 快照；
- CLI、programmatic 与调试入口的 Compiler 一致性；
- recipe hard / preferred / free 绑定与兼容校验；
- 参考图两种用途、去重和 Provider 路由；
- Analyzer 结构化输出、低置信度和已有候选匹配，使用 mock 多模态模型；
- comparison 部分失败和单侧重试；
- `logo_prompt_bridge.py` Schema、事件、路径和资产安全；
- 现有 `logo_bridge.py` 兼容和新增 revision metadata。

### 11.2 StoreImagesGenerator

- Prompt Studio Blueprint 和 API 参数；
- 临时上传类型、大小、解码和路径安全；
- Bridge Client 命令列表、超时、结构化错误和禁止直接写兄弟仓库；
- 分析和对比异步任务、进度、部分结果与重试；
- 安全历史资产读取；
- 项目输入复用；
- 现有 Logo API、任务中心、归档和启动图流程回归。

### 11.3 前端与人工验收

- 主题切换后调整项目和动态维度正确；
- 新增、编辑、复制和停用候选；
- 中文描述生成英文 Prompt；
- 逐张参考图用途设置；
- 单 Logo 多维分析、已有候选匹配和人工确认；
- 拆分加入维度池与 recipe 创建；
- 固定候选测试和 A/B 对比；
- 自动保存、历史 diff、整体和局部恢复；
- 发布冲突和设计人员可理解的错误；
- 桌面与移动 viewport 的 Playwright 截图、文本溢出和交互检查；
- 每个生产主题至少一次受控真实 smoke test，避免放入常规 CI。

## 12. 迁移与上线

### 阶段 1：统一 Compiler

- 从现有 `logo_workflow.py` 提取单一 Compiler；
- 用固定随机源锁住四主题的选择和 Prompt 结构；
- CLI 与 programmatic 调用同一入口；
- 保留生产 feature flag。

### 阶段 2：声明式初始版本

- 把当前代码常量和主题 JSON 导出成每个主题的初始 r1；
- r1 记录导出源提交和 snapshot hash；
- 进行旧 CLI、新 Compiler 和当前 programmatic 路径的 Prompt 差异报告；
- 不覆盖 `chatgpt-image` 当前未提交修改，迁移以实施时工作区确认后的真实主题定义为输入。

### 阶段 3：调试、分析与版本页

- 上线 Theme Repository、Prompt Studio bridge 和主项目独立页面；
- 开放 draft、候选 CRUD、参考图、Analyzer、recipe、A/B、历史和发布；
- 写能力受 feature flag 控制；
- 生产仍可继续使用旧入口。

### 阶段 4：生产切换

- 影子记录旧 programmatic 路径与统一 Compiler 的 Prompt；
- 人工检查各主题代表性样本；
- 让现有 Logo bridge 在任务开始时解析 active revision；
- 生成 meta 写入 revision 和 selection trace；
- 保留紧急关闭 feature flag，但不以旧隐藏规则作为自动回退。

## 13. 成功标准

1. 设计人员无需理解 JSON 或 Python，即可新增并测试一个主题维度候选。
2. 设计人员可以上传 Logo，获得当前主题所有适用维度的结构化分析。
3. 设计人员可以选择沿用已有候选、新建候选、忽略结果或保存 recipe。
4. 调试页与生产任务对同一 revision、输入和 seed 产生相同 Compiler trace。
5. 每个生产 Logo 都能追溯到 revision、recipe、维度选项、Prompt 和参考图用途。
6. 可以查看任意两个版本的 Prompt 和生成效果，并保留比较证据。
7. 可以整主题回滚或恢复单个维度，且历史 revision 不被修改。
8. production reference 不会被静默丢弃，Provider 能力不足时发布被阻止。
9. 新增已有模块类型的主题或维度不需要修改 Prompt Studio 页面。
10. 当前四主题 CLI 与主项目 bridge 不再维护两套独立 Prompt 拼装规则。
