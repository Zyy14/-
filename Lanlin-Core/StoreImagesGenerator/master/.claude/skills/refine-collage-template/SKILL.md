---
name: refine-collage-template
description: 诊断并最小修改已有 collage_poster 模板的生成结果。当用户说「这套上架图不对」「调一下 collage 模板」「根据生成结果优化模板」「标题/手机/装饰位置不对」或提供模板 id、输出图、debug 图与反馈来要求迭代时使用。
---

# Refine Collage Template

用于已有 `demo/collage_poster/templates/<id>.json` 的迭代，不用于从效果图新建模板；新建走
`new-collage-template`。默认只改该模板 JSON、对应 `references/<id>/` 示意图脚本/资产和该模板测试，
不改其他模板、通用 handler、`build_prompt.py`、layout、provider 或全局样式。

## 入口

```
/refine-collage-template <template-id> <最终输出图或 outputs/<run-dir>> [效果图路径...] [用户反馈]
```

必需：模板 id，以及以下至少一种依据：最终输出/outputs 目录、参考效果图，或用户明确指出的参数级修改。
可选：运行目录中的 `snapshot.json`、`prompts.json`、`dbg_*.png` 和补充反馈。

- **成图诊断**：有输出时按可见证据定位根因并走完整复验闭环。
- **明确微调**：用户直接指定尺寸、位置、角度、颜色字段或 prompt 约束时，可读取现有 JSON 后做最小修改；
  不臆造视觉问题，也不强制补做视觉签名。没有真实复跑时必须报告“静态修改，尚未视觉验收”。
- **模糊反馈**：既无输出/参考，也没有可落到字段的明确要求时，证据不足，先请求最小必要证据。

可直接在新会话中使用，例如：

```text
/refine-collage-template blue-security-suite \
  demo/collage_poster/outputs/<run-dir> \
  <参考图路径> \
  顶部留白过大，图 2 卡片层级不明显，背景需要更接近参考图的编辑感
```

基于参考图做成图诊断时，如果模板目录没有 `01-visual-signatures.json`，先走一次视觉签名初始化，再进入诊断：

1. 用 `prepare_reference_evidence.py` 为参考图生成单格、放大和坐标证据。
2. 独立产出 `01-visual-signatures.draft.json` 与 `01-visual-signatures.review.json`。
3. 用 `compare_visual_signatures.py` 生成 diff，解决阻塞冲突。
4. 写入并运行 `validate_visual_signatures.py` 校验 `01-visual-signatures.json`。

没有参考图时仍可根据最终输出做结果级诊断；没有输出但用户给出明确参数时可做指令级微调。两者都要把缺少
参考证据或真实成图列为残余风险，不能声称已达到参考视觉。

跨会话优化的固定闭环是：读取模板与签名 → 诊断 P0/P1/P2 → 只改模板级 JSON/示意图 → 结构校验 → 真实生成一套 → 检查
最终图、`quality_reports.json`、`prompts.json` 和 `dbg_*.png` → 根据新证据继续迭代。通用 handler 只有在确认是可复用的
能力缺口时才修改，并应单独提出开发任务，不在模板优化中顺手改动。

### 用户反馈账本（自循环的唯一记忆）

每次运行先完整读取 `../new-collage-template/references/user-feedback-contract.md`，再读取
`demo/collage_poster/references/<id>/00-user-feedback.json`；不存在时按契约创建空账本。入口反馈、用户对诊断的
回复及后续 QA 意见必须立即落账，不能只存在于对话。

每轮只选择一个 active 反馈或一组同因反馈为目标，诊断、假设、改动、复跑和接受/回退都引用反馈 id。
用户要求未满足时保持 active，即使模型总分达标也不能结束循环。每轮结束回写账本，并报告“反馈 id -> 改动字段
-> 验证结果 -> 下一步”。

## 自我优化与门槛

这里的“自我优化”是受约束的反馈迭代，不是无限自动改写。每一轮必须按以下顺序执行：

1. **先判门槛**：读取 `quality_reports.json`。有 `quality_gate` 的 AI step 必须满足其 `passed=true`、总分
   `threshold`、所有维度 `min_score` 和 `hard_fail_rules`；没有质量门的 PIL step 用几何检查和最终图检查判定。
   另外必须对最终合成 tile 做一次 P0 复核：逐格对照参考图/视觉签名，检查主体是否被后续层遮挡或裁剪、透明层是否
   真的透出背景、标题/徽章是否有承托底板，以及底部/顶部的信息密度是否符合参考结构。中间层质量门通过不能替代
   这一步；最终 tile 出现明显问题时，视为本轮未通过并继续修模板级几何或接线。
2. **定位失败**：把失败维度映射到最可能的 step 和参数，只选择一个 P0 或一组同因 P1 问题作为本轮目标。
3. **生成改动假设**：明确“观察到的证据 → 要改的字段 → 预期改善的门槛维度”，然后只修改该模板 JSON、示意图或模板资产。
4. **复跑验证**：使用相同项目输入重新生成一套，保留新的 `quality_reports.json`、`prompts.json` 和 debug 图，比较修前修后分数与可见几何。
   必须同时查看参考图证据（优先 `references/<id>/evidence/tile-*.png`）和最终 `01_tiles_*.png`，记录至少一条“参考结构 →
   实际 bbox/遮挡/空白”的可见证据；没有这条对照证据不得判定达到视觉目标。
5. **接受或回退**：只有目标维度改善且没有新的 P0、硬失败或跨图一致性回归，才接受本轮；否则只回退本轮由本次
   agent 产生的模板/示意图 diff，再换下一条假设；不得覆盖或回退用户已有的未提交修改。

默认最多自动迭代 3 轮。达到全部 P0/P1 门槛后停止；3 轮后仍未通过，停止自动修改并报告：未通过的 step/维度、已尝试字段、证据和需要人工决策的选项。
质量模型不可用、报告缺失/无效或无法真实复跑时，不得声称“已优化”，只能标记为静态诊断/未验收；不能用缺失报告
当作质量门通过。

### 门槛建议

- P0 几何（主体数量、位置、遮挡、出血、标题区域）：必须通过，不能用平均分掩盖硬错误。
- P1 模板签名（背景方向、材质、装饰节奏、跨图一致性）：总分建议 `>=80`，关键维度建议 `>=75`。
- P2 氛围细节：可作为改进项，不阻塞交付。

新模板或原模板缺少质量门时，先给 P0/P1 非确定性 AI step 增加模板级 `quality_gate`；P2/低风险 AI step 可省略，
纯 PIL/layout step 不配置质量门，改用确定性几何断言。

## 先读

1. `demo/collage_poster/templates/<id>.json`。
2. `demo/collage_poster/references/<id>/01-spec.md` 与 `03-plan.md`（存在时）。
3. `demo/collage_poster/handlers/HANDLERS.md`。
4. 最终输出；有则读原效果图、`snapshot.json`、`prompts.json`、`dbg_*.png`。

问题涉及主题配色、上架图背景、透明 AI 图层、撕纸或本地人物时，再读
`../new-collage-template/references/visual-prompt-contracts.md`。它是跨模板视觉/prompt 契约的唯一事实源；
本 skill 只规定如何用输出证据定位故障。

## 诊断

先输出短诊断，不立刻修改。按优先级排序：

- **P0 主构图**：Hero、手机、截图、标题和主容器的关系是否成立。
- **P1 模板签名**：场景、材质、装饰节奏、跨图一致性是否仍像同一模板。
- **P2 细节**：边缘装饰、局部色彩、非关键小元素。

每条问题写：现象 / 证据 / 置信度 / 最可能 step / 最小改法。按下表定位，先改最上层可能原因：

| 现象 | 优先检查 |
|---|---|
| 主体位置、大小或相互遮挡不对 | `resolve_layout`、`centers`、`offset`、示意图 |
| 背景或世界观偏离 | 背景 prompt、主题化槽位、背景素材 |
| 装饰压主体、跨格或失控 | `decor_layer` prompt、示意图、`overlay_layer` |
| 标题不清晰、不在预期区域 | `gen_title` / `title_decor_layer`、geom、标题示意图 |
| UI/品牌/特定素材失真 | `load_asset`、PIL 合成；不要让 AI 重画 |
| 某张截图未换人或人物重复 | 从最终 `place_phone` 反向追踪替换后 screenshot、`replace_screen_photo`、`pick_person` |
| 跨图颜色不一致或两个颜色疑似未使用 | theme 值、字段消费表、`prompts.json` 中的实际占位符 |
| 透明层阴影消失或偏绿 | AI raw、抠图结果、后置阴影 step；检查是否烘焙阴影 |

对 AI 生成的标题装饰层，字体重量是可见质量门的一部分：优先使用粗、圆润、友好的展示无衬线，保证完整实心笔画。
纤细、light、hairline、窄体或 condensed 字体在抠图和透明层合成后容易断裂、发虚或显得廉价，应视为失败并回改 prompt/quality_gate。

标题副标题若反馈“糊/发灰”，不能只查模板 JSON 的显式字段：先按
`text_style_id -> core.text_style.get_text_style()` 展开继承值，逐项记录 `sub_size_frac`、
`sub_stroke_frac`、`shadow_blur`、`shadow_alpha`、`shadow_offsets` 和宽画布 `tiles` 缩放。
小字号副标题叠加高斯投影或较粗描边时，常见根因是预设默认值而非模板 prompt；最小修改优先换用已有的
零模糊预设或模板级样式资产，并在最终 tile 以 2x 证据检查字形边缘，不要用提高 AI 质量分替代确定性文字修复。

徽章“变形”要把三个阶段分开量：AI raw 透明层的 alpha bbox、`gen_badge` 处理后的 bbox、最终 tile 中
贴回后的 bbox。`fit_mode:"alpha_contain"` 只能保证后处理等比，不能修复模型在错误生成画幅中预先压扁的构图；
横向徽章不要强制方形 `size`，让生成档由 `out_size` 比例推导，并保留 raw/original debug 以证明是哪一段改变了宽高比。

### 旋转方向核对（P0）

先按最终画面判断元素“顶部向左/向右”，再查 API，不能只比较正负数字：

- `resolve_layout.params.layout.tilt_angles`：正值 = 顶部向左；负值 = 顶部向右。
- `overlay_layer.rotation_deg`、`gen_title.rotation_deg`：正值 = 顺时针 = 顶部向右；负值 = 顶部向左。

同一视觉方向在 layout 与图层 API 之间必须反转符号。共享手机及跟随它的卡片/标题层要作为一组核对；发现方向
反了，优先改对应的确定性角度和示意图标注，不能靠 AI prompt 补救。

对 `gen_title(layer_size:[w,h])` 的标题层，核对实际文字 bbox 与预期局部层字号；它必须按 `tiles=1` 渲染。
最终合成在多格宽画布上并不授权再次缩小字号；若标题小约宽画布格数倍，优先检查 handler 是否错误套用了
宽画布的 tiles 缩放。

LLM/AI 自行生成可见文案时，先查 `analyze_theme.params.derive` 的字段角色和每个消费该字段的 prompt。
若交付语言为英语，必须同时在 derive 字段角色和出图 prompt 写明 `English only` / 不得中文；不能只在
下游某一层暗示语言。验收时将中文、混排或语言约束缺失列为 P0。

`dbg_*.png` 存在时，优先用图层证据定位；必要时量非透明像素包围盒。没有 debug 图时，不把“感觉不对”
直接归咎于某个参数。

### 数据流与颜色角色

- 截图未替换时，从最终 `place_phone`/情境层反向查 inputs，依次确认下游实际使用的 screenshot、
  `replace_screen_photo` 输出和对应 `pick_person`。只有生成过替换图但下游仍引用原图时，修改接线；不要靠
  加长换人 prompt 掩盖数据流错误。
- 为 `analyze_theme` 基础字段和 `derive` 字段列消费清单：字段值、角色、消费 step、最终 prompt。用户询问
  “这些颜色是否使用”时直接报告这张表，不只回答 JSON 中存在字段。
- 跨图同一视觉角色颜色不一致时，优先统一为一个 theme 字段；背景、承托色和承托文字色是不同角色，不能
  为追求一致而全部改成 `primary_color`。文字与承托色同时检查确定性对比度门槛。

### 抠图与后置阴影

阴影消失、残绿或边缘污染时，先比较 AI raw、抠图/透明层和最终合成，确定问题发生的阶段。若阴影由 AI
烘焙，最小修法是禁止模型生成阴影，先抠出实心干净主体，再用 `post_shadow` 或现有 PIL 后处理补阴影；
不要优先放宽绿幕阈值，因为这会同时保留绿色污染。

### 尺寸修改的几何联动

修改 `phone_height_frac`、scale 或 `target_size` 后，必须逐格重新检查 top/center、水平偏移、标题间距、
出血、遮挡和旋转。批量统一尺寸不等于位置应统一；记录每格修改前后参数与 bbox。用户要求“缩小后再往下”
时，尺寸和位置属于同一组几何改动，可以同轮处理，但仍需逐格验收。

对 `place_phone(mode:"ai")` 的特殊机模，尺寸诊断必须分开写：源素材尺寸、JSON 的
`generation_size`、`dbg_*.raw.png` 实际尺寸、JSON 的 `target_size`、`dbg_*.fg.png` 实际尺寸和最终
摆放 bbox。缺少显式尺寸口径时，先补模板 JSON 中可用的显式尺寸参数，不用 `scale` 猜测；若现有 JSON/handler 契约无法表达，
停止模板修改并报告 handler 能力缺口，另提开发任务。

所有 AI 装饰/标题/路线的 `gen_layer` 也要声明 `layer_scope`：不跨格一律 `kind:"tile"` 且生成完整
单格 mask `[canvas.w,canvas.h]`；跨格才用 `kind:"span"`，明确连续 tile 范围、实际 mask 尺寸与贴回
anchor/offset。span 可以是 1.5 格宽或局部高度，不能为填满范围硬加透明 margin；局部条带不得伪装为
单格 mask。

### 机模周边的小型摄影情境图

当用户认为“手机 + 标题”过空、但现有增强像大卡片、图标或参考图复刻时，优先考虑小型摄影情境图；
不要在“保留失败增强”和“完全移除增强”之间二选一。

先区分三层职责：

- 公共 handler 提供 `semantic_foreground → gen_layer → overlay_layer` 的通用透明层能力。
- 当前模板规定数量、边缘位置、尺寸层级、guide 和质量门；不要把一套几何推广到其他模板。
- runtime screenshot 只提供当前功能语义；不写死页面索引对应的功能、参考图物件或固定行业符号。

采用此范式时：

1. 每格默认生成 2–3 个分离的小型 `photographic contextual cutouts`、`editorial mini-scenes` 或
   `photo windows`，放在手机左右外缘；手机继续占主导。混合圆形与圆角方形，并至少使用两档尺寸，避免
   三张同形同大形成规则图标列。若页面信息密度高或可用边缘不足，可降为 2 张，不为凑数覆盖中央 UI。
2. 为每格提供完整单格 `[canvas.w,canvas.h]` 的线框 guide，标出标题禁区、手机禁区和外围目标框。
   guide 不填色；填充色块会诱导模型生成橙色/蓝色面板。
3. 若截图内含可替换的真实照片，先走 `pick_person → replace_screen_photo`；后续主题分析、`place_phone` 和
   情境层都消费替换后的 screenshot。找不到合格照片时允许 handler 安全保留原截图，但必须在 plan、质量报告和
   交付报告中显式标记降级，不得静默当作已完成换人。
4. 先确定人物连续性策略：若整套要求同一女主，屏内替换、Hero 和所有情境图复用同一个 `local_model`，并在
   prompt 与质量门要求每个窗口保持同一可识别身份；若需求明确要求多人多样性，才为各情境位分别
   `pick_person`，使用同一 `distinct_group`、不同 `index`，并逐对象声明人物映射。不要默认用不同人物破坏
   跨图连续性，也不要只写“使用这些模特”而不说明对象与 ref 的对应关系。
5. 让目标框轻微进入手机 bbox，然后按“背景 → `place_phone` → 情境层 → 标题”合成。情境层应盖在机模
   上方，只允许浅层覆盖外框或低优先级边缘；不得覆盖中央 UI、可读屏幕内容或标题。
6. prompt 明确排除大面板、UI 卡片、手机/截图复制、文字、logo、图标、徽章、抽象符号、插画和
   3D clip-art；明确“不复制参考内容或固定拓扑”。
7. 同一格需要多个带框摄影对象时，优先参考 `warm-editorial-style` 的 `gen_cards` 实现：AI 在纯绿背景上只
   生成彼此分离、可独立切分的摄影对象，最终 `card_w_fracs`、`centers`、`angles`、`z_order` 和 `shadow`
   由模板/PIL 控制。prompt 明确每个对象的形状数量（如“两张圆角方形 + 一张圆形”）、完整白色描边、对象间
   留宽绿幕间隔、不烘焙阴影；禁止第四个对象、共享底板或相连拼贴。注意 `gen_cards` 在切出的 sprite 少于
   `count` 时会循环复用已有 sprite 填满位置；因此“切出数量不足、重复照片、对象相连”必须列为质量门硬失败，
   不能因为最终位置数量看似正确而放行。
8. 小型情境图默认做成完整圆角照片卡：要求清晰可见的白色外边框，并通过 `post_shadow` 或
   `gen_cards.shadow` 确定性添加与模板色系一致的柔和投影。不要让 AI 烘焙阴影；可借鉴 `pink-journal`
   图 2 左侧小图的材质和层次，但不得复制其题材、位置或配色。
9. `centers` 和 `card_w_fracs` 都按**整幅宽画布**归一化，不是按单格归一化。先把第 `i` 格换算为
   `[i/tiles,(i+1)/tiles]`，再为旋转、白边和阴影预留安全 gutter；不要把卡片中心贴在 tile 边界。保守检查可用
   `center_x ± 0.72 * card_w_frac` 仍落在 tile 内，并在真实层上量该 tile 裁片的 alpha bbox，四边应留可见空隙。
   情境图可以浅压机模边缘，但照片、白边和主要阴影不得被 `slice_tiles` 截断。
10. 给每个非确定性 AI step 配质量门。建议维度：`phone_preservation`（关键，min 88）、
   `small_context_images`（关键，min 82）、`photographic_quality`（min 78）、
   `transparent_exterior`（min 82）；同一女主增加 `same_model_identity`（关键，min 90），多人方案增加
   `distinct_model_identity`（关键，min 85）。总阈值建议 82–84，`max_attempts:3`、`best_of_all`。
11. 硬失败至少包含：生成/复制手机、UI、截图或可读文字；覆盖中央 UI/标题；人物重复或未保持指定本地模特；
   中心大面板；仅有抽象符号、平面图标或 3D clip-art；对象数量超过 guide；内容与 runtime screenshot 无关。

验收时同时看 `dbg_<step>.raw.png`、摆位后的 `dbg_<step>.png` 和最终 tile：raw 应有正确数量且彼此分离的
摄影对象；摆位层应只有透明外部、完整描边和 PIL 阴影；最终图逐张检查标题、中央 UI、tile 四边与相邻格，不能只
看质量总分。若仅修改 `centers/card_w_fracs/angles/shadow`，可复用已通过质量门的 raw/sprites 做离线 PIL 重排，
验证几何后再决定是否烧额度整套复跑；若修改 prompt、人物、形状或语义，必须真实重生成。参考图只用于判断
信息密度、视觉节奏与层次，不要求复刻题材。

## 修改

一次只处理一个 P0 或一组同因 P1 问题。保持 step id、输入顺序和既有范式，除非诊断证明范式本身错误。

- 几何问题：先调 layout、几何 params 或示意图；不要以更长的 AI prompt 替代确定性定位。
- prompt 问题：只改该模板 JSON 的 `prompt_hint`、`instruction` 或 `content`，保留 `build_prompt` 的通用约束。
- 素材问题：增加/修正该模板 `references/<id>/` 中的素材或示意图。
- runtime screenshot 与 slogan：只检查它们是否在预留区域内可读；不把某个索引、功能页或文案语义写死进模板。

若根因是 handler 缺能力、全局 layout、provider 或 `build_prompt`，停止修改，报告能力缺口与需要的新开发任务。

## 验收

1. 运行模板结构校验：

```bash
.venv/bin/python -c "from demo.collage_poster.engine import load_template; from demo.collage_poster.handlers import HANDLERS; t=load_template('demo/collage_poster/templates/<id>.json', HANDLERS.keys()); print('OK', t['id'], len(t['steps']), 'steps')"
```

2. 若改示意图脚本，运行脚本并确认 PNG 生成。
3. 若本地生成能力、原项目输入和运行额度可用，使用原 run 的 `snapshot.json` 或等价项目输入复跑**一套**，
   对照修前最终输出和目标 P0/P1；同时保留新的 `prompts.json`、`dbg_*.png` 作为证据。不得为复跑改动
   项目输入的截图/slogan 语义。
   若运行器支持按输出或 tile 复跑，且改动只影响部分图，优先局部复跑；否则明确说明只能整套生成。
4. 无法复跑（缺凭据、原始输入或用户授权）时，明确报告「仅完成结构/静态验证，尚未验证视觉效果」，并列出
   下一次需要观察的 debug 图或视觉重点。
5. 报告：改了哪些 step、解决哪个 P0/P1/P2 问题、证据、仍存风险，以及下一次应观察的 debug 图或视觉重点。

不在本 skill 内重做整套效果图转译；发现模板的 P0 设计前提整体错误时，建议回到 `new-collage-template`。
