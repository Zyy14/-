# 阶段三 · 编排 → 03-plan.md

你是造模板流程的**编排阶段（阶段 3）**。任务：读已 reviewed 的 `01-spec.md`，输出一份步骤方案 +
素材清单 `references/<id>/03-plan.md`，供阶段四直接照做落成 JSON。

## 先读

1. `demo/collage_poster/handlers/HANDLERS.md` —— 事实源与当前可用范式（范式数量以文档和注册表为准）。
2. `references/<id>/01-visual-signatures.json` —— 每个 AI/PIL step 必须可追溯到 signature group。
3. `references/<id>/01-spec.md` —— **必须 `status: reviewed`**。若还是 `draft`，说明阶段 2.5
   订正没完成，停下报告，别硬编。
4. `references/<id>/01-layout-manifest.json` 与 `01-layout-skeleton.png` —— 已经用户确认、并经阶段 2
   复核的 P0/P1 几何约束。编排不得重新解释或悄悄改变它；任何必须变更都要先回阶段 1b/1c/1d/1.5。
5. 与 spec 判定的范式最接近的现成模板作骨架范例（`card-fan` / `pixelart-cards` /
   `wide-canvas` / `dating`）。
6. 若模板涉及主题配色、上架图背景、透明 AI 图层、撕纸或本地人物，读取
   `../../new-collage-template/references/visual-prompt-contracts.md`，并把适用契约落实到 plan。
7. `../../new-collage-template/references/user-feedback-contract.md` 与 active `00-user-feedback.json`；plan 必须建立
   “反馈 id -> step/字段 -> acceptance_test”映射，遗漏 active 反馈时不得进入阶段 4。

## 输出 `03-plan.md`

### 一、每张图的 step 链

分几张图，每张写完整 step 链，每步四项：`id` / `type` / `inputs`（引哪些前置 step.id）/
关键 `params`（含具体数字）。并标注这张走**哪种范式**（背景锁死绿幕层 / 卡片层分离 /
宽画布切图 / 基础展示图）。

**宽画布 bg 两条路,别默认整幅出图**：宽画布(tiles>1)的底图有两种造法,格数越多越要选后者——
- 整幅 `ai_image(size="canvas")` 一次出 `full_w × h`:格少、要跨接缝连续大图时用。
- **单格 bg + `stitch_tiles` ×N 硬拼**(推荐,尤其 tiles≥5):出一张单格 `1290×2796` 高清 bg,
  `stitch_tiles` 同图引用 N 次拼成整幅,再接 wide-canvas 现有链。**根治整幅超宽被出图模型压糊**
  (超宽画布远超模型原生档，一次出可能变糊);还最省额度、多格底纹天然一致。**硬事实：这条路 bg 那步
  `ai_image` 的 `size` 必须写死单格档 `"1456x3152"`,写 `"canvas"` 会读 full_w 退回糊底**(见 HANDLERS §5)。

遵守通用契约：`inputs` 只能后引前（禁前向/自/环引用）；只放一个 `analyze_theme`，并让它直接消费
四个换人后的截图产物；每个产物必须来自独立的 `replace_screen_photo`，其前置 `pick_person` 使用同一
`distinct_group` 的不同 `index`。原始 `load_asset(from:"screenshots")` 只允许作为换人输入，不得直接喂给
主题分析或交付合成；`app_desc` 由 handler 从 shared 自动读取。
当前 handler 不消费 App 名，需求若强制 App 名进入 theme，须停止并报告 handler 能力缺口。每张展示图的
几何一处算（`resolve_layout` 出 geom，`place_phone` 和 `gen_title` 共引）。

先在方案开头写最终范式、P0/P1 重点及其 step 映射，并逐项引用 manifest element id。P0/P1 若由 AI 定位置，必须列示意图或用户素材；
不能以“写详细一点的 prompt”代替几何约束。图的意图只控制视觉叙事，换人后的截图与外部 slogans 是运行时输入：
不要把它们绑定为固定功能页或文案语义。每个展示 slogan 的标题则必须作为版面槽位显式写唯一的
`slogan_index`，从 `shared.slogans` 取值；禁止 `text` 覆盖或 `shared.slogan` 回退。

每个旋转元素还要写一行“最终视觉方向 → handler 参数”的换算：`tilt_angles` 正值为顶部向左、负值为
顶部向右；`overlay_layer.rotation_deg` / `gen_title.rotation_deg` 正值为顺时针、顶部向右。共享主体与
跟随图层若保持同一视觉倾斜，跨 API 必须用相反符号；不要直接复制角度数值。

局部标题需要独立旋转或精确定位时，规划 `gen_title(layer_size:[1290,399], rotation_deg:...)` 后以
`overlay_layer` 贴回；该 title layer 的字体尺度固定按单格 `tiles=1`，绝不能按最终宽画布的格数二次缩小。
在方案中同时写清标题层尺寸、贴回 offset 和目标视觉字号。

每个 `gen_title(engine:"pil")` 的关键 params 必须同时含显式 `text_style_id` 与 `color_mode`。在方案中引用
01-spec 的标题候选比较和最终理由，说明它如何保留参考图的 `title_visual`；禁止把 `big_first`/注册表首项
当无理由兜底。`color_mode:"theme_title_text_color"` 必须让 title inputs 引入 theme，并明确
`title_text_color` 填充、`accent_color` 描边、`primary_color` 阴影的
角色关系；要保留预设原生填充/描边/阴影/承托色则用 `style_palette`，不能让默认动态配色覆盖它。

### 二、素材清单

- **示意图**：要画哪些、各自该钉死什么几何。区分两类：
  - 位置由 AI 定（`overlay_foreground`）→ 示意图须钉死位置/大小/角度/层叠顺序。
  - 位置由 PIL 定（`gen_cards`）→ 示意图只管长相（卡片彼此分开、能切出来即可），位置由
    `centers` 定，示意图里摆哪无所谓。
- **截图**：所需数量、每张截图槽的换人链（`pick_person(distinct_group,index)` → `replace_screen_photo`）、
  不同模特验收、手机框/裁切/留白/信息密度条件；不要求运行时截图对应某个预设意图或功能页。
- **slogans**：只声明外部 slogan 槽位数量与排版容量，不写具体文案；所有 `slogan_index` 必须有效且唯一。
- **机模**：要不要（默认 `place_phone(composite)` 本地贴，不单独备素材）。

### 三、每个 AI 步骤的降级预案

某层没出来 / 被 moderation 拦时：这张废掉，还是少个装饰照样交付？给出结论。
（`gen_title` 的自动回退 pil 是现成先例——艺术字失败自动退本地画字，标题必出。）

### 三点五、可选的中间图质量门

所有 P0/P1 非确定性 AI step 必须规划 `quality_gate`，并引用 signature 对应的 evidence crop。评分分开检查
结构关系和创作重译质量，不要求主题物件或颜色与参考像素一致。
每个门写：评分对象 step、`threshold`（通常 70）、`max_attempts`（1..3）、策略
`stop_on_threshold|best_of_all`、前序产物/资产参考图、最多四条具体 rubric、硬失败规则。不要给纯 PIL
步骤加门。引用的前序 step 必须已在链中，资产必须进素材清单。

### 四、Prompt 编排表

每个 `build_prompt` step 一行：`template` 类型 / JSON 参数名 / 模板专属 prompt / 固定视觉关系 /
主题化槽位及来源 / 所消费的素材或截图。公共绿幕、保主体、禁文字等约束由 `build_prompt` 提供，
不要重复抄进 JSON；背景、场景、构图、装饰与叙事是本模板自己的 prompt，必须在 JSON 写具体。

在表前增加 **Theme 字段消费表**：逐行列出基础/derive 字段、唯一视觉角色、全部消费 step 与实际占位符。
删除无消费者字段；发现同一跨图角色使用不同字段时先统一字段，再编排 prompt。若承托色与文字色成对生成，
规划 `contrast_pairs` 或等价确定性对比度校验。

### 上架图背景 prompt 参考

需要明快高饱和背景时，写成「清晰、明快、开心的高饱和视觉」这类**可见结果**，并要求强烈但干净的
色彩对比、避免灰暗/低饱和/莫兰迪。高饱和必须同时约束背景中的大色块、局部图形和点缀，不能只依赖
`primary_color` / `accent_color` 的 `color_saturation`。颜色基调必须从运行时 App 截图和 theme 提炼，
不得把参考图的蓝、粉等具体色相写死；将参考图的撕纸、点阵、星点等保留为固定视觉关系。背景描述应称为
“App Store 上架图背景”，不误称海报；材质只在参考图确有此要求时写入，不能默认加入纸张或织物纹理。
背景、撕纸、透明图层阴影和本地人物的详细契约以 `references/visual-prompt-contracts.md` 为准，不在此复制。

若任何 AI/LLM step 会生成可见文字，表中还必须列出**交付语言**。例如要求英语时，既要在
`analyze_theme.params.derive` 的字段角色中限定“英文、词数/行数”，也要在每个消费它的 prompt 写
`English only; no Chinese or mixed-language text`。不得只依赖 App 描述的语言或模型默认推断。

若特殊机模走 `place_phone(mode:"ai")`，Prompt 编排表还必须分别写源机模尺寸、AI 原始生成档
`generation_size`、最终贴回尺寸 `target_size`、锚点/offset 与预期 bbox；不能只写模糊的 `scale`。

所有 AI 装饰、标题、撕纸和路线层必须声明图层坐标空间：默认不跨图，使用
`gen_layer.layer_scope:{kind:"tile",tile:N}` 并生成完整 `[canvas.w,canvas.h]` 单格 mask；只有视觉关系
确实跨连续格时，使用 `kind:"span",tiles:[start,end]`，生成对应实际范围的 mask，并在方案写明从 start 格贴回的
offset。span 的 `out_size` 是实际 mask 尺寸，可为 1.5 格宽或局部高度，不必为了填满范围生成空透明
margin；但必须在方案写明 anchor/offset 与预计影响的格。不得把局部条带尺寸当作默认图层尺寸。

### 五、三条硬规则与转译自检

- 规则一：方案里 `ai_image` 只在打底出现吗？此后全图层路线吗？
- 规则二：每张位置由谁定、示意图需求是否匹配？
- **规则三 · 转译完整性**：逐条核对 Prompt 编排表：每个固定视觉关系是否落进 JSON；每个主题化槽位
  是否有来源和消费者；主题改变后，哪些关系必须保持、哪些物件/材质/场景必须变化。任何只写「主题装饰」
  的步骤补具体；任何原样抄参考图行业物件的步骤改成主题化槽位。示意图同样只钉固定关系与几何，
  不钉行业皮肤。
- **规则四 · 首次成图就绪**：每个 P0/P1 是否有 step、定位方式和失败策略？每个 AI prompt 是否只负责
  背景、前景、装饰或标题中的一种图层职责？运行时 screenshot/slogan 是否只受视觉承载和排版约束？
- **规则四.a · 运行时输入**：四张截图是否都先经过屏内换人且每张人物不同？theme 是否消费换人后的截图、
  具备 App 描述并已报告 App 名的 handler 能力缺口？每个 title 是否有唯一 `slogan_index`，且外部 slogans
  覆盖全部索引并保证非空不重复？
- **规则四.c · 主题消费**：Theme 字段消费表是否无孤立字段？同一跨图角色是否只有一个来源？背景、承托色、
  承托文字色是否按职责分离并具备必要的对比度校验？
- **规则四.b · 标题视觉**：每个 PIL title 是否引用了参考标题证据、比较过至少 3 个当前候选、显式写
  `text_style_id + color_mode`，且颜色来源与 `analyze_theme` 配置一致？
- **规则五 · 质量门可执行**：每个 `quality_gate` 只挂非确定性图像 step 吗？参考图来源都可解析吗？
  阈值、硬失败与“最多三次后取最高分”是否与该元素的风险相称？

## 收尾

- frontmatter 填 `template_id` / `stage: 3` / `status: draft` / `depends_on: ["01-spec"]`。
- 在 `references/<id>/_state.md` 追加「阶段 3 完成，产物 03-plan.md」。
- **默认停下等用户确认**（几何数字错会一路带到 JSON）。报告产物路径，说明「下一步：用户确认
  03-plan 后进阶段 4 落盘；入口带 --auto 则直连」。
