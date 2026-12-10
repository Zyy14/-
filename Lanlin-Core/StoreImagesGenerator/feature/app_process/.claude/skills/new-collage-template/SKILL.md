---
name: new-collage-template
description: 从一张或一组效果图生成 collage_poster 的新模板 JSON（templates/*.json），组合内置 handler 编排出一套上架图。当用户说「新增模板」「照这张图做个模板」「加一个 collage 模板」「生成新的 template json」或要把参考效果图落成可复用模板时使用。
---

# New Collage Template

从效果图造一个 `demo/collage_poster/` 模板 = 只写一个 `templates/<id>.json`（外加必要的
版式示意图脚本），组合已注册的 handler、**不改任何 Python**。

本 skill 是**文件交接流程**的统一入口。每阶段一个干净上下文的 subagent，阶段间只传
文件不传对话，任一阶段可单独重跑。这么拆是因为「效果图 → 模板」每一步都在积累几何数字与
范式判断，塞在一条上下文里会互相污染、且改一处要整条重跑。

**识图先于实现**：1a 只确认意图与用户知识；1b 用单格、放大和坐标网格证据读取视觉签名；1c 由
干净上下文独立复读并比较关键事实。只有元素数量、空间关系、遮挡、倾斜、出血/环绕和背景连续性无
阻塞冲突后，1d 才允许读取 handler 并映射能力。不得因为现有工具容易实现，就把参考图解释成另一种结构。

## 贯穿全流程的转译契约（造的是设计关系，不是行业皮肤）

模板必须保留参考图的构图与辨识度，也必须能随 App 主题变化。对每个参考元素，分成四层：

1. **固定几何**：位置、比例、数量、层级、遮挡、倾角，落到 JSON 的 handler params。
2. **固定视觉关系**：包裹、悬挂、放射、环绕、递进、分栏等设计动作，落到模板专属的
   `prompt_hint` / `instruction` / `content`。
3. **主题化槽位**：具体物件、材质、场景、图标、文案语气。优先用基础 theme 字段；不足时由本模板
   声明最少的 `analyze_theme.params.derive` 字段，并写明实际消费它的 prompt step。
4. **项目输入**：App 名、App 描述、4 张截图与 `slogans`。

不要把参考图的行业物件原样写死，也不要把所有形状抽象成空泛的「主题装饰」。例如「拱窗」可转译为
「包裹 Hero 的主题场景入口」：包裹关系、开口感和位置保留；轮廓、材质、内部场景随主题变化。

**品类替换测试只是检查主题化槽位，不是删除视觉语言的判据。** 同一 JSON 换成不同品类后，应仍看得出
同一套构图、层次与视觉节奏，但具体场景、物件、材质、颜色与文案自然属于新主题。

## 首次成图的决策顺序

先定范式，再写 step；先保 P0/P1，再处理装饰细节。

模板涉及主题配色、上架图背景、透明 AI 图层、撕纸或本地人物时，阶段 3–5 必须读取
`references/visual-prompt-contracts.md`。该文件是这些跨模板 prompt/数据流契约的唯一事实源；阶段文件只写
执行时机，不复制细则。

1. **范式决策（P0）**：从 HANDLERS.md 的组合套路中选背景锁死绿幕层、卡片层分离、宽画布切图或
   基础展示图。写明参考图证据、为什么不用其他范式，以及哪些关键元素由 PIL、示意图或 AI 定位。
2. **视觉重点（P0/P1/P2）**：每张图只列一眼焦点、两三个支撑信息和最多三条不可丢失关系。P0 是
   主构图/主视觉，P1 是模板签名关系，P2 才是可删减的氛围细节。
3. **输入不绑定**：图的意图只指导构图、标题容量和视觉重心；不规定运行时哪张截图或哪句 slogan
   必须放进哪格，也不从截图臆测功能或文案。模板只约束截图承载位置、标题区域、行数与排版方式。
4. **素材边界**：真实截图、品牌资产、复杂机模和需像素级遵循的示意图走 `load_asset` / PIL；场景、
   非关键情境照与装饰才交给 AI。P0/P1 元素若不能由 PIL 定位，必须给示意图，不能只靠文字 prompt。

每个 P0/P1 构图组与背景必须先写成三段：`fixed_structure`（PIL 保骨架）、
`creative_direction`（AI 按当前 App 重译视觉内容）、`forbidden`（容易生成但结构错误的结果）。

模板完成不等于 JSON 能加载。完成标准是：每个 P0/P1 重点有 JSON 消费 step；固定关系和主题变化点
都有去处；运行时输入没有被写死；现有 handler 无法实现的部分已明确降级或列为素材需求。

## 运行时输入硬约束

- **Screenshot replacement**：截图默认都必须先做屏内换人，再进入 `analyze_theme`、`resolve_layout`、
  `place_phone`、`gen_layer` 或其它消费截图的 step。每张截图绑定独立的 `pick_person`，使用同一
  `distinct_group` 与不同 `index`，保证屏内人物彼此不同；换人失败时必须在 plan/QA 报告降级，不能静默
  当作已完成换人。
- **Theme**：只建一个 `analyze_theme`，其 inputs 必须可追溯到 `load_asset(from:"screenshots", index:0..3)`
  的四张不同**换人后**截图；`app_desc` 由 handler 从 `shared` 自动读取。当前 handler 不会读取 `project_name`，所以若
  产品要求 theme prompt 必须带 App 名，停止落盘并列为 handler 能力缺口，不能在 JSON 假装传入。
- **Theme consumers**：为基础字段和 `derive` 字段建立“字段 → 视觉角色 → 消费 step/占位符”表。删除无消费者
  字段；同一跨图角色只允许一个颜色来源。背景/承托/承托文字等不同角色不得全部退化为 `primary_color`。
- **Title slogan**：所有展示项目 slogan 的 `gen_title` / `title_decor_layer` 都必须显式设
  `slogan_index`，从外部传入的 `shared.slogans[index]` 取值；标题槽位的 index 必须互不重复。禁止依赖 `shared.slogan` 的兼容回退，禁止用
  非空 `params.text` 写死 slogan，也禁止 `text:""` 让模型自拟 slogan。索引仅绑定一个版面槽位，不得
  推断或写死该条 slogan 的业务语义。
- **样本输入**：`sample_project.slogans` 仅示意结构，运行时由外部提供；至少覆盖所有 `slogan_index`，
  被使用的条目必须非空且两两不同。单独的 `slogan` 只为旧运行时兼容，不得作为新模板标题来源。

阶段 4 落盘后运行 `$audit-collage-template` 的静态脚本；有 `FAIL` 不得交付。出现 `CAPABILITY GAP`
时，在交付中明确说明所需 handler 改造。
换人失败可以显式降级交付，但 plan、质量报告和最终报告必须标记降级状态；不得把这类输出报告为“全部输入约束通过”。

## 中间图质量门

质量门是 engine 的通用 `step.params.quality_gate`，不是 handler 专属参数。P0/P1 非确定性 AI step 必须配置；
P2 或低风险 AI step 可省略。engine 会把该 step 的候选图交给 `analyze_images` 评分，达到阈值即停止，或最多跑 3 次后
选最高分候选。纯 PIL / 确定性 step 禁止配置，重跑没有价值。

最小配置：

```jsonc
"quality_gate": {
  "threshold": 70,
  "max_attempts": 3,
  "strategy": "stop_on_threshold", // 或 best_of_all
  "instruction": "该 step 的专属可见验收目标",
  "references": ["前序step_id", {"source":"asset", "path":"references/<id>/ref.png"}],
  "rubric": ["具体可见要求"],
  "hard_fail_rules": ["绝不可接受的错误"]
}
```

`references` 的字符串、`source:"product"` 与 `source:"input"` 都引用已完成的 step id；
`source:"asset"` 读取模板参考资产。候选图永远排在评分输入第一张，参考图随后按声明顺序传入。
`instruction` 写候选与参考图必须保持的关系，不是生成 prompt。需要多维评分时用 `dimensions`
（每项含 `id`、`weight`、`min_score`、`references`、`requirements`、`failure_conditions`）；评分报告记录在
`RunResult.quality_reports[step_id]`，选中 PIL 图的 `.info["quality_gate"]` 也带选中次数/分数/全部尝试。

## 为什么不走 plans/ + plan_runner

本流程一行 Python 不改、没有 pytest 可跑（纯 JSON 新增），`_TEMPLATE.md` 的验收段会没东西可填、
`plan_runner.py lint` 也不认这种无验收命令的 plan。所以只**借其形式**（frontmatter、阶段编号、
可断点重跑），在 `references/<id>/` 里自己做文件交接。

## 入口参数

```
/new-collage-template <效果图路径...> [--id <template-id>] [--auto]
```

- `<效果图路径...>`：一张或多张效果图（必需）。这是造模板的唯一起点。裸字符串一律当图片路径。
- `[--id <template-id>]`：kebab/lower，须与最终 `templates/<id>.json` 文件名一致。省略则从效果图
  内容拟一个，落盘前跟用户确认。用显式标志给，免得与图片路径混淆。
- `[--auto]`：免确认，全程不停。给了就四处都不停：**跳过补充关**（1a 后直连 1b）、**阶段 1.5
  结构预演确认**、**阶段 2.5
  自动接受 02-review 建议**（skill 直接照 review 回写 01-spec.md 标 reviewed，冲突以 review 为准）、
  **阶段 3 后直连阶段 4，并在落盘后跑阶段 5**。默认**在补充关、阶段 1.5、阶段 2.5、阶段 3 后停下等确认**。

## 事实源（实现与校验阶段必须先读）

- `demo/collage_poster/handlers/HANDLERS.md` —— 全部 handler 的 inputs/params/产物、编排
  范式、枚举全表。**这是唯一事实源**，枚举值与数目一律以它（及其指向的代码注册表）为准，
  别凭记忆编、也别把清单抄进 skill 文件——枚举会随代码增删，抄一份就多一处要维护。

阶段 1a、1b、1c 是实现无关的意图/视觉证据阶段，禁止读取 HANDLERS、模板和旧 plan；阶段 1d 及之后的能力映射、
编排、落盘和 step 级 QA 才按各阶段说明读取它。
- 现成模板作范例：`templates/card-fan.json`（背景锁死 + 绿幕图层）、
  `templates/pixelart-cards.json`（卡片层分离）、`templates/wide-canvas.json`（宽画布切图）、
  `templates/dating.json`（最基础的展示图编排）。

## 项目标准常量

**画布尺寸标准**: 单格 **1290×2796**；宽画布使用运行时声明的 `tiles>1`，整幅尺寸为
`(1290 × tiles) × 2796`，不限定固定格数。

- 这是项目标准常量(dating/card-fan/pixelart-cards/wide-canvas 全用此尺寸),不随效果图尺寸变化
- 效果图可能是 1242×2688、4968×2688 或任意其他尺寸,**那只是参考图**,模板必须按 1290×2796 标准来
- 宽画布场景：按模板的 `tiles` 生成整幅画布，最后 `slice_tiles` 切成对应数量的 1290×2796 上架图
- 识图阶段的 canvas 声明、resolve_layout 的几何计算、overlay_layer 的 offset 计算,全部以 1290 为格宽、2796 为格高

## 旋转方向是强制口径，不可直接复用数值

先用视觉语言记录方向，再映射到具体 handler；规格、骨架、JSON 和验收报告都写清“顶部向左 / 顶部向右”，
不能只写一个正负角度。

- `resolve_layout.params.layout.tilt_angles` 遵循 core layouts：**正值 = 手机顶部向左**；负值 = 手机顶部向右。
- `overlay_layer.rotation_deg` 与 `gen_title.rotation_deg` 遵循最终画面：**正值 = 顺时针 = 顶部向右**；负值 = 顶部向左。
- 因此同一视觉方向跨这两类 API 时必须**转换符号**，绝不能把 `tilt_angles` 的数字原样复制给
  `rotation_deg`，或反过来复制。
- 骨架图、示意图及其标注必须采用目标 handler 的视觉口径；共享跨格主体与跟随它的前景层要逐一核对
  顶边方向一致。

在阶段 1d 定几何、阶段 1.5 看骨架、阶段 3 编排及阶段 5 验收时，都把“方向 + API 符号 + 是否已换符号”
作为 P0 检查项。若预览脚本无法真实旋转元素，必须在图中/报告中明确标注其不能证明方向，不能把未旋转 bbox
当作方向已验收。

## 局部标题层不参与宽画布字号缩放

`gen_title(params.layer_size:[w,h])` 产出的是一个独立的透明标题层：字号、行距、阴影和字形均以该层的
`w×h` 为唯一坐标空间，**必须按单格（tiles=1）渲染**。即使最终把该层贴回多格宽画布，也禁止再按宽画布
`tiles` 缩小一次。宽画布只决定 `overlay_layer` 的落点，不能影响局部标题层的字体尺度。

## 标题样式与颜色不是默认项

视觉读取必须把参考标题的字形、强调层级、承托/装饰、描边/阴影和配色关系记入 signature。能力映射阶段
须枚举当前全部 PIL 预设、比较至少 3 个候选并优先匹配参考标题；不得因 `big_first` 位于注册表首项而选它。
每个 PIL `gen_title` 必须显式落 `text_style_id` 与 `color_mode`：保留预设原生颜色用 `style_palette`，
按 App 主题生成标题角色配色用 `theme_title_text_color`（标题色填充、强调色描边、主色阴影）。
缺省动态配色仅兼容旧模板，新模板禁用隐式缺省。

## 阶段调度

主上下文（本 skill）只负责：解析入口参数 → 建 `references/<id>/` 目录 → 逐阶段拉 subagent →
每阶段结束报告产物路径与下一步 → 守住**补充关**、阶段 1.5、阶段 2.5、阶段 3 后的确认关口。阶段 4 完成后必跑阶段 5。**阶段细则不写在这里**，
各阶段有独立说明文件，subagent 只读它那份 + 事实源。

```
阶段 1a 意图确认 subagent 读 stages/01a-read-brief.md → references/<id>/01a-brief.md
                  （只确认 App 意图、主题替换边界和用户知识，不做视觉定案）
                  ↓ 默认停下：补充关；入口带 --auto 直连 1b
补充关          主上下文：按意图与主题替换边界报告给用户 → 用户口述补充/纠正 → 回写 01a-brief.md
                  并写 00-user-decisions.json；后续新纠正以稳定 id 覆盖旧 decision
                  ↓
证据预处理       scripts/prepare_reference_evidence.py → references/<id>/evidence/
阶段 1b 视觉读取 subagent 读 stages/01b-read-visual-signatures.md
                  → 01-visual-signatures.draft.json（禁止读 handler/模板）
阶段 1c 独立复核 subagent 读 stages/01c-verify-visual-signatures.md
                  → review + diff + resolution + 01-visual-signatures.json
                  ↓ 有阻塞冲突只重读冲突证据；无冲突才进入能力映射
阶段 1d 能力映射 subagent 读 stages/01-read-reference.md
                  → references/<id>/01-spec.md + 01-layout-manifest.json
                  （只把已验收签名映射为 handler；能力不足不得删改签名）
                  ↓
阶段 1.5 结构预演 subagent 读 stages/01.5-layout-preview.md
                  → references/<id>/01-layout-skeleton.png + 01-layout-overlay.png
                  （纯 PIL 骨架：只验证 P0/P1 几何、层级和占位，不生成风格效果）
                  ↓ 默认停下：用户确认读图结构；入口带 --auto 才直连阶段 2
阶段 2 校验     subagent 读 stages/02-verify.md → references/<id>/02-review.md
                  （以已验收 signature 检查 spec/骨架的能力映射完整性，不自动改）
                  ↓
阶段 2.5 订正   主上下文：逐条报告差异 → 用户拍板 → 回写 01-spec.md 标 reviewed
                  （--auto 时自动照 02-review 建议回写并标 reviewed，冲突以 review 为准，不等用户）
                  ↓（差异过多可回阶段 1a 整体重做）
阶段 3 编排     subagent 读 stages/03-orchestrate.md → references/<id>/03-plan.md
                  ↓ 默认停下等确认；入口带 --auto 直连阶段 4
阶段 4 落盘     subagent 读 stages/04-materialize.md
                  → templates/<id>.json + references/<id>/_make_*.py
                  ↓
阶段 5 成图验收  subagent 读 stages/05-visual-qa.md → references/<id>/05-visual-qa.md
                  （跑一套真实输出，独立识图，给出 JSON 最小修订建议；不自行改 JSON）
                  ↓
阶段 5.5 迭代   主上下文按报告调用 refine-collage-template：最小更新本地 JSON、复跑验收
```

### 各阶段怎么拉 subagent

用 Agent 工具起 subagent，prompt 里给它三样：**它那一阶段的细则文件路径**、**上一阶段的产物
文件路径**（阶段 2 例外，见下）、**模板 id 与效果图路径**。让它先读细则和事实源再动手。

- **阶段 1a**：给 `stages/01a-read-brief.md` + 效果图路径 + 模板 id + `app_desc`（若用户提供）。
  产出 `01a-brief.md`（概念级，不碰几何）。跑完**默认停在补充关**；带 `--auto` 才跳过、直连 1b。
- **证据预处理**：按参考中的实际格数运行 `scripts/prepare_reference_evidence.py`，产出 overview、逐格原图、
  2x 放大和坐标网格。原图若有格间留白，证据会保留它，识图 agent 必须显式报告。
- **阶段 1b**：给 `stages/01b-read-visual-signatures.md` + evidence 路径 + 补充后的 brief；不得给 handler、
  当前模板或旧 plan。产出并校验 `01-visual-signatures.draft.json`。
- **阶段 1c**：用干净上下文给 `stages/01c-verify-visual-signatures.md` + 原参考和 evidence；先独立写 review，
  再运行 diff。解决所有阻塞冲突后产出 `01-visual-signatures.json`。
- **阶段 1d**：给 `stages/01-read-reference.md` + 已验收 `01-visual-signatures.json` + brief + 模板 id。
  此时才读 HANDLERS 并产出 `01-spec.md` + `01-layout-manifest.json`。能力不足按视觉签名契约分流，不能改写观察。
- **阶段 1.5**：给 `stages/01.5-layout-preview.md` + `01-layout-manifest.json` + 效果图路径 + 模板 id。它只运行
  通用 PIL 渲染器产出骨架与叠加图，不重读、不推断也不改 spec。默认停在结构确认关；`--auto` 才直连阶段 2。
- **阶段 2**：给 `stages/02-verify.md` + 已验收 signature/spec/manifest + 模板 id。它只验证能力映射是否
  完整保留 signature，不再自由重读并制造第三套视觉事实。产出 `02-review.md`。
- **阶段 3**：给 `stages/03-orchestrate.md` + 已 reviewed 的 `01-spec.md` 路径 + 模板 id。
  产出 `03-plan.md`。
- **阶段 4**：给 `stages/04-materialize.md` + `03-plan.md` 路径 + 模板 id。产出 JSON + 示意图脚本。
- **阶段 5**：给 `stages/05-visual-qa.md` + 模板 id + 原效果图路径 + 新生成的 `outputs/<run-dir>/`。
  让它先盲读生成结果，再与原效果图及 `01-spec.md` 对照；产出仅含证据与最小 JSON 修订建议的报告。
  P0/P1 不通过时必须进入阶段 5.5，不能把结构校验当作视觉合格。

### 补充关（主上下文做，不交 subagent）

阶段 1a 出 `01a-brief.md` 后，回主上下文：按意图与主题替换边界报告给用户，最后把 brief 里的疑点
逐条抛给用户拍板。用户补充他才知道的（真实 App 意图、纠正某条归档、明确标题走向等）。然后**由 skill
写入 `00-user-decisions.json`，每条使用稳定 `id`、`status:"active|superseded"`、`decision`、`updated_at`；
同一问题的新结论必须把旧条目标成 `superseded`。brief 可保留叙事记录，但视觉 agent 只读取 decisions 文件，
避免历史结论和当前结论同时生效。把 brief 的 `status` 标成 `supplemented`。

`--auto` 时跳过本关（1a 直连 1b），brief 的疑点原样带给 1b 处理。

### 阶段 2.5 订正（主上下文做，不交 subagent）

阶段 2 出 `02-review.md` 后，回主上下文：把每条差异**逐条报告给用户**（哪一项 / 文档说的 ·
我看到的 / 判定 / 建议），用户对每条给结论。然后**由 skill 回写** `01-spec.md`（不让用户自己
编辑，修订记录留在文档里），把 frontmatter 的 `status` 标成 `reviewed`。阶段三读到的就是已订正版。

`--auto` 时跳过逐条拍板：skill **直接照 02-review 的建议回写** `01-spec.md`（review 与 spec 冲突时
以 review 为准），标 `reviewed`，不等用户，直接进阶段 3。

差异过多、或识图整体跑偏，回阶段 1a 整体重做（把用户结论作为额外提示喂给新的阶段 1a subagent）。

### 阶段 1.5 结构确认（主上下文做，不交 subagent）

阶段 1.5 出图后，主上下文向用户报告每张骨架的 P0/P1 元素、定位方式和未表达的 P2 项，让用户只确认
“结构读取是否正确”：元素是否在正确格、相对位置/大小/遮挡是否正确、标题方向是否正确、AI 区域是否越界。
不要要求用户评价颜色、材质、字体或装饰细节。用户确认后才进入阶段 2；若发现读错，回阶段 1b/1c 修订
signature，再由 1d 重生 `01-spec.md` 和 manifest 并重跑 1.5。阶段 2.5 修改了 P0/P1 几何时，也必须重跑 1.5，
再标 `reviewed`。

### 确认关口

- **补充关默认停**：1a 出 brief 后先让用户补充，补充是视觉读取的业务输入。入口带 `--auto` 才跳过。
- **视觉签名硬门**：1b/1c 的关键事实存在冲突、任一 P0/P1 置信度低于 0.8，或缺直接证据时不得进入能力映射。
- **阶段 1.5 默认停**：骨架仅验证 P0/P1 结构读取，用户确认后才让阶段 2 做独立复核；入口带 `--auto` 才跳过。
- **阶段 2.5 默认停**：把 02-review 差异逐条报给用户拍板后才标 reviewed。入口带 `--auto` 时 skill
  自动照 review 建议回写并标 reviewed（冲突以 review 为准），不停。
- **阶段 3 后默认停**：几何数字错会一路带到 JSON，先让用户过一眼 `03-plan.md`。入口带 `--auto`
  才直连阶段 4；阶段 4 后无论是否 auto 都必须跑阶段 5（没有真实成图就不能宣称模板视觉合格）。
- 每阶段结束都报告产物路径和「下一步是什么」，让用户知道进度。

### 用户反馈持久化（跨阶段/跨会话硬约束）

所有用户对骨架、方案、成图或 QA 的意见都必须按
`references/user-feedback-contract.md` 写入 `references/<id>/00-user-feedback.json`，不能只留在对话里。
阶段 1b 至 5.5 都必须先读 active 条目；`--auto` 只跳过确认关，不得跳过已有反馈。每次修改和验收都引用
反馈 id；没有满足其 `acceptance_test` 的新证据不得标记 resolved。

## 进度记录（断点续传）

在 `references/<id>/_state.md` 记各阶段（1a / 1b / 1.5 / 2 / 3 / 4）的状态与产物路径。每份阶段产物自带
frontmatter（`template_id` / `stage` / `status` / `depends_on`）。中断后重跑：读 `_state.md` 看跑到哪，
从下一个未完成阶段续，已完成阶段不重做。

## 收尾

阶段 4 落盘后先跑结构校验（细则里有命令），再在画廊生成一套并执行阶段 5。只有阶段 5 的 P0/P1
通过才可交付；失败则按其报告走阶段 5.5 更新 JSON 后复验。纯 JSON 新增不跑 pytest；该视觉验收会
产生真实模型调用。
