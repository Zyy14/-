---
template_id: warm-editorial-style
stage: 3
status: draft
depends_on: ["01-spec"]
---

# warm-editorial-style 编排方案（03-plan）

## 1. 范式与 P0/P1 映射

最终采用**宽画布切图**：先由一次 `ai_image(size:"canvas")` 在 `5160 x 2796` 上生成严格连续的背景，所有后续主体都是 `gen_layer -> overlay_layer` 的透明图层，三台手机由 `resolve_layout -> place_phone(mode:"composite")` 贴回，最后一次 `slice_tiles` 切成四张。四格之间不重生成背景，也不在背景完成后再调用 `ai_image`。

这是四格必须横向连续、且每格随后要有独立确定性内容的唯一合适范式。未采用单格 bg + `stitch_tiles`，因为需求是一次生成一张含跨格浅底/深色承托块轮廓的连续宽图，重复单格只能保证材质一致，不能保证轮廓跨接缝连续。

| manifest element id | 级别 | 最终 step | 定位责任 |
|---|---|---|---|
| `tile-0.hero_scene` | P0 | `hero_layer -> wide_hero` | AI 按骨架画层内拼贴；PIL 固定贴到 tile 0 |
| `tile-0.hero_title` | P1 | `geom0 -> title0` | `resolve_layout` / PIL |
| `tile-0.hero_transition_marks` | P1 | `hero_decor_layer -> wide_hero_decor` | AI 按骨架；PIL 固定贴回 |
| `tile-1.phone` | P0 | `geom1 -> phone1` | `resolve_layout` / PIL |
| `tile-1.round_preview` | P1 | `preview1_layer -> wide_preview1` | AI 按骨架；PIL 固定贴回 |
| `tile-1.title` | P1 | `plaque1_layer -> wide_plaque1 -> title1` | AI 出无字承托；PIL 画 slogan |
| `tile-2.phone` | P0 | `geom2 -> phone2` | `resolve_layout` / PIL |
| `tile-2.result_photo` | P0 | `result2_layer -> wide_result2` | AI 按骨架；PIL 以 -4 度贴回 |
| `tile-2.title` | P1 | `plaque2_layer -> wide_plaque2 -> title2` | AI 出无字承托；PIL 画 slogan |
| `tile-3.phone` | P0 | `geom3 -> phone3` | `resolve_layout` / PIL |
| `tile-3.source_preview` | P1 | `preview3_layer -> wide_preview3` | AI 按骨架；PIL 固定贴回 |
| `tile-3.title` | P1 | `plaque3_layer -> wide_plaque3 -> title3` | AI 出无字承托；PIL 画 slogan |

`01-layout-skeleton.png` 是所有 AI 定位图层共同的 schema 参考图；它钉住的是 tile、区域、遮挡关系和留白，不是任何行业人物、物件或业务流程。

## 2. 共享起始链（整张四联）

| id | type | inputs | 关键 params |
|---|---|---|---|
| `shot0` | `load_asset` | - | `{from:"screenshots", index:0}` |
| `shot1` | `load_asset` | - | `{from:"screenshots", index:1}` |
| `shot2` | `load_asset` | - | `{from:"screenshots", index:2}` |
| `shot3` | `load_asset` | - | `{from:"screenshots", index:3}` |
| `layout_schema` | `load_asset` | - | `{path:"references/warm-editorial-style/01-layout-skeleton.png"}` |
| `theme` | `analyze_theme` | `[shot0, shot1, shot2, shot3]` | 只此一次主题分析；`derive` 见下表。`app_desc` 由 handler 从 shared 自动读取。 |
| `bg_prompt` | `build_prompt` | `[theme]` | `template:"clean_bg"`；消费 `{background_style}`，一次性描述 `5160 x 2796` 横向 App Store 上架图背景，浅色主底、低存在感平面材质、连续的深色有机承托块，明确要求跨四格接缝不断裂、无分栏线、无人/手机/UI/文字。 |
| `bg` | `ai_image` | `[bg_prompt, shot0, shot1, shot2, shot3]` | `{size:"canvas"}`。这是整个 JSON 唯一的 `ai_image`，产出精确 `5160 x 2796` 背景。 |

`theme.derive`：

| 字段 | 运行时角色与消费者 |
|---|---|
| `background_style` | 从实际 App 截图色彩和界面气质提炼的低材质、连续上架图背景语言；`bg_prompt` 消费。 |
| `hero_scene` | 能清楚说明此 App 服务对象、主要价值和使用情境的主题 Hero 场景，不含 UI；`hero_prompt` 消费。 |
| `hero_collage_style` | 左重右轻、异尺度圆形/有机裁切、围绕标题留白的主题化拼贴载体；`hero_prompt` 消费。 |
| `feature_evidence` | 依据四张截图和 `app_desc` 总结当次最值得视觉突出的一项真实能力、输入或结果关系；不得假定参考图的服装、换装、视频或人物语义；`preview1_prompt`、`result2_prompt`、`preview3_prompt` 消费。 |
| `result_scene` | 将 `feature_evidence` 转成可感知的主题化成果/操作对象/使用情境的无 UI 画面；`result2_prompt` 消费。 |
| `preview_scene` | 用于来源、输入、过程或结果关联的小圆预览主题；`preview1_prompt`、`preview3_prompt` 消费。 |
| `decoration_style` | 稀疏、克制、与功能叙事呼应的图标/转换标记语言；`hero_decor_prompt` 和各 `plaque*_prompt` 消费。 |

没有 `project_name` 消费步骤；当前 handler 不提供它给 `analyze_theme`，本模板不把 App 名作为主题分析的隐含输入。

## 3. 各 tile 的 step 链

### Tile 0：phone-free AI theme Hero

范式：宽画布切图中的 tile-scoped 透明前景层。此格严禁出现手机、手机框、真实截图裁切或 UI。

| id | type | inputs | 关键 params |
|---|---|---|---|
| `geom0` | `resolve_layout` | `[shot0]` | `{tile:0, layout:{title_center:[0.31,0.54]}}`，输出标题中心 `(400,1510)`。 |
| `hero_prompt` | `build_prompt` | `[theme]` | `template:"foreground"`；说明 `layout_schema` 是固定版式真源，仅在 tile 0 生成 `{hero_scene}` 的 `{hero_collage_style}`，主体左重右轻，完整保留 `[.08,.40,.48,.25]` 标题安全区，禁止任何文字/手机/UI。 |
| `hero_layer` | `gen_layer` | `[hero_prompt, layout_schema]` | `{out_size:[1290,2796], size:"1456x3152", contain_anchor:"top", layer_scope:{kind:"tile",tile:0}, keep_debug_layers:true, quality_gate:...}` |
| `wide_hero` | `overlay_layer` | `[bg, hero_layer]` | `{anchor:"top-left", offset:[0,0]}` |
| `hero_decor_prompt` | `build_prompt` | `[theme]` | `template:"decor_layer"`；仅在 tile 0 右下 `[.55,.64,.34,.20]` 生成少量 `{decoration_style}` 转换标记，避让 Hero 与标题，禁止字母、文字、手机和 UI。 |
| `hero_decor_layer` | `gen_layer` | `[hero_decor_prompt, layout_schema]` | `{out_size:[1290,2796], size:"1456x3152", contain_anchor:"top", layer_scope:{kind:"tile",tile:0}}` |
| `wide_hero_decor` | `overlay_layer` | `[wide_hero, hero_decor_layer]` | `{anchor:"top-left", offset:[0,0]}` |
| `title0` | `gen_title` | `[wide_hero_decor, geom0, theme]` | `{engine:"pil", text_style_id:"block_caps", slogan_index:0}`。标题直接从 `shared.slogans[0]` 读取；整幅 render 的 handler 会按 4 格缩放字号，目标是 tile 0 内 2-4 行、标题区不越界。 |

`hero_layer` 质量门：`threshold:78`、`max_attempts:3`、`strategy:"best_of_all"`；参考 `layout_schema`。rubric：无手机/无 UI、Hero 只在 tile 0、左重右轻的拼贴关系、标题安全区完整留空。hard fail：其他 tile 有非透明像素、人物或主体盖住标题区、任何可见文字、手机或界面。

### Tile 1：UI 浏览/组织的功能证据

范式：宽画布切图中的确定性手机 + tile-scoped AI 圆预览 + 无字承托层。`shot1` 是该手机的运行时素材槽，不被解释为预设业务页面；AI 层以它与主题分析揭示的实际功能为准。

| id | type | inputs | 关键 params |
|---|---|---|---|
| `geom1` | `resolve_layout` | `[shot1]` | `{layout_id:"centered_top_bleed", tile:1}`，frame `(1419,671,1031,2236)`，headline `(1935,318)`。 |
| `phone1` | `place_phone` | `[title0, shot1, geom1]` | `{mode:"composite"}`。 |
| `preview1_prompt` | `build_prompt` | `[theme]` | `template:"foreground"`；以 `layout_schema` 和 `shot1` 为参考，仅在 tile 1 `[.60,.19,.27,.16]` 生成圆形 `{preview_scene}`，它可以按实际功能充当输入、操作对象、情境或结果提示，但不能把圆预览强制解释成某种固定业务；禁止文字/UI/手机。 |
| `preview1_layer` | `gen_layer` | `[preview1_prompt, layout_schema, shot1]` | `{out_size:[1290,2796], size:"1456x3152", contain_anchor:"top", layer_scope:{kind:"tile",tile:1}, quality_gate:...}` |
| `wide_preview1` | `overlay_layer` | `[phone1, preview1_layer]` | `{anchor:"top-left", offset:[1290,0]}`。 |
| `plaque1_prompt` | `build_prompt` | `[theme]` | `template:"decor_layer"`；仅在 tile 1 `[.08,.03,.84,.17]` 生成深色圆角无字标题带，颜色可随主题改变但必须保持高对比、避让圆预览和手机；只加少量 `{decoration_style}`，不写字。 |
| `plaque1_layer` | `gen_layer` | `[plaque1_prompt, layout_schema]` | `{out_size:[1290,2796], size:"1456x3152", contain_anchor:"top", layer_scope:{kind:"tile",tile:1}}` |
| `wide_plaque1` | `overlay_layer` | `[wide_preview1, plaque1_layer]` | `{anchor:"top-left", offset:[1290,0]}` |
| `title1` | `gen_title` | `[wide_plaque1, geom1, theme]` | `{engine:"pil", text_style_id:"block_caps", slogan_index:1}`。 |

`preview1_layer` 质量门：`threshold:72`、`max_attempts:3`、`strategy:"best_of_all"`；参考 `layout_schema`。rubric：预览只在右上圆区、清晰完整、与 `feature_evidence` 有主题关联、未遮主 UI 中部。hard fail：出现文字/UI/手机、覆盖标题区或越过 tile 1。

### Tile 2：前景成果/操作对象压手机

范式：宽画布切图中的确定性后置手机 + tile-scoped AI 成果层。此格是为了突出当次 App 的实际能力，AI 不固定为人像、服装、照片或任何具体产出类型；它依据 `app_desc`、四张截图和 `{feature_evidence}`，选择适合的成果、对象、情境或功能可视化。

| id | type | inputs | 关键 params |
|---|---|---|---|
| `geom2` | `resolve_layout` | `[shot2]` | `{layout_id:"centered_top_bleed", tile:2}`，frame `(2709,671,1031,2236)`，headline `(3225,318)`。 |
| `phone2` | `place_phone` | `[title1, shot2, geom2]` | `{mode:"composite"}`，它在成果层后，至少保留顶部状态区与两侧机身可见。 |
| `result2_prompt` | `build_prompt` | `[theme]` | `template:"foreground"`；以 `layout_schema` 和 `shot2` 为参考，只在 tile 2 `[.05,.29,.90,.61]` 内生成 `{result_scene}`。必须从截图实际能力导出，且只表达功能结果/对象/使用情境；保持竖向大幅卡片、白边/轻投影和清晰留白，不生成文字、UI、手机、参考行业物件。 |
| `result2_layer` | `gen_layer` | `[result2_prompt, layout_schema, shot2]` | `{out_size:[1290,2796], size:"1456x3152", contain_anchor:"top", layer_scope:{kind:"tile",tile:2}, keep_debug_layers:true, quality_gate:...}` |
| `wide_result2` | `overlay_layer` | `[phone2, result2_layer]` | `{anchor:"top-left", offset:[2580,0], rotation_deg:-4}`。最终视觉为**顶部向左**；`overlay_layer` 正值是顶部向右，故此处使用 `-4`，已按 API 口径换算。 |
| `plaque2_prompt` | `build_prompt` | `[theme]` | `template:"decor_layer"`；只在 tile 2 `[.08,.03,.84,.17]` 画无字深色圆角标题带；成果层和标题之间保持标题留白。 |
| `plaque2_layer` | `gen_layer` | `[plaque2_prompt, layout_schema]` | `{out_size:[1290,2796], size:"1456x3152", contain_anchor:"top", layer_scope:{kind:"tile",tile:2}}` |
| `wide_plaque2` | `overlay_layer` | `[wide_result2, plaque2_layer]` | `{anchor:"top-left", offset:[2580,0]}` |
| `title2` | `gen_title` | `[wide_plaque2, geom2, theme]` | `{engine:"pil", text_style_id:"block_caps", slogan_index:2}`。 |

`result2_layer` 质量门：`threshold:78`、`max_attempts:3`、`strategy:"best_of_all"`；参考 `layout_schema`。rubric：成果层完整在 tile 2 的 P0 区域、明显大于/压在后置手机前、上方标题区留空、内容确实服务于截图体现的功能。hard fail：生成 UI/手机/文字、成果层进入相邻 tile、成果层小到不能覆盖手机中下部、或无法看出前后遮挡关系。

### Tile 3：沉浸式结果收束

范式：宽画布切图中的确定性手机 + tile-scoped AI 来源/结果关联预览。完整手机是实际界面与成果的主证据，AI 圆预览只强化关系，绝不抢占功能本身。

| id | type | inputs | 关键 params |
|---|---|---|---|
| `geom3` | `resolve_layout` | `[shot3]` | `{layout_id:"centered_top_bleed", tile:3}`，frame `(3999,671,1031,2236)`，headline `(4515,318)`。 |
| `phone3` | `place_phone` | `[title2, shot3, geom3]` | `{mode:"composite"}`。 |
| `preview3_prompt` | `build_prompt` | `[theme]` | `template:"foreground"`；以 `layout_schema` 和 `shot3` 为参考，仅在 tile 3 `[.03,.18,.30,.18]` 生成 `{preview_scene}` 的小圆视觉锚点，动态表达实际功能中的来源、输入、过程或结果关联；不能指定头像、人像、品类或固定流程。 |
| `preview3_layer` | `gen_layer` | `[preview3_prompt, layout_schema, shot3]` | `{out_size:[1290,2796], size:"1456x3152", contain_anchor:"top", layer_scope:{kind:"tile",tile:3}, quality_gate:...}` |
| `wide_preview3` | `overlay_layer` | `[phone3, preview3_layer]` | `{anchor:"top-left", offset:[3870,0]}`。 |
| `plaque3_prompt` | `build_prompt` | `[theme]` | `template:"decor_layer"`；仅在 tile 3 `[.08,.03,.84,.17]` 画无字深色圆角标题带，最多一个角落线性 `{decoration_style}`，不遮手机结果主体。 |
| `plaque3_layer` | `gen_layer` | `[plaque3_prompt, layout_schema]` | `{out_size:[1290,2796], size:"1456x3152", contain_anchor:"top", layer_scope:{kind:"tile",tile:3}}` |
| `wide_plaque3` | `overlay_layer` | `[wide_preview3, plaque3_layer]` | `{anchor:"top-left", offset:[3870,0]}` |
| `title3` | `gen_title` | `[wide_plaque3, geom3, theme]` | `{engine:"pil", text_style_id:"block_caps", slogan_index:3}`。 |
| `tiles` | `slice_tiles` | `[title3]` | 无 params；返回从左到右的四张 `1290 x 2796` 图。 |

`preview3_layer` 质量门：`threshold:72`、`max_attempts:3`、`strategy:"best_of_all"`；参考 `layout_schema`。rubric：小圆只在左上许可区、与实际功能主题有关、不遮沉浸屏核心内容。hard fail：文字/UI/手机、预览越 tile、遮住标题或结果主体。

所有质量门在 3 次候选后取最高分；标题、手机、`overlay_layer`、`slice_tiles` 都是确定性步骤，不配置质量门。

## 4. 素材清单

| 素材 | 来源 | 用途 |
|---|---|---|
| `references/warm-editorial-style/01-layout-skeleton.png` | 已有阶段 1.5 产物 | AI 定位图层的 schema：钉死 tile 0 拼贴、tile 1/3 小圆、tile 2 前景卡片、标题带和留白。阶段 4 不需再画新示意图。 |
| 4 张运行时 screenshots | `shared.screenshots[0..3]` | 主题分析的完整输入；tile 1-3 分别作为手机素材，并给相应 AI 层提供实际功能证据。它们不绑定预设业务语义。 |
| 机模 | 不需要独立素材 | `place_phone(mode:"composite")` 使用内置本地机模。 |

截图最低条件：四张均应为可读的竖向 App 截图；tile 1/2/3 的屏幕主体需避开顶部状态栏和底部导航中非关键信息的过度裁切。模板不要求每个索引预先对应某种功能页；主题分析会根据它们的实际内容决定 AI 关联层的角色。

## 5. Prompt 编排表

| build_prompt step | template / JSON 参数 | 固定视觉关系 | 主题化槽位与来源 | 消费素材 / 语言 |
|---|---|---|---|---|
| `bg_prompt` | `clean_bg.prompt_hint` | 4-wide 一张连续背景、浅底与深色有机承托块跨接缝，材质低存在感 | `{background_style}`、`{primary_color}`、`{accent_color}`，均来自 `theme` | 四截图只作 bg 出图参考；无可见文字 |
| `hero_prompt` | `foreground.content` | tile 0 无手机主题拼贴，左重右轻，围绕标题安全区 | `{hero_scene}`、`{hero_collage_style}` | `layout_schema`；无可见文字 |
| `hero_decor_prompt` | `decor_layer.instruction` | tile 0 右下少量转换标记 | `{decoration_style}`、`{icon_motif}` | `layout_schema`；无可见文字 |
| `preview1_prompt` | `foreground.content` | tile 1 右上圆预览压手机上缘，但不盖界面中部 | `{preview_scene}`、`{feature_evidence}` | `layout_schema`、`shot1`；无可见文字 |
| `plaque1_prompt` | `decor_layer.instruction` | tile 1 顶部深色圆角无字承托带 | `{primary_color}`、`{accent_color}`、`{decoration_style}` | `layout_schema`；无可见文字 |
| `result2_prompt` | `foreground.content` | tile 2 前景大竖卡压后置手机，标题区留空 | `{result_scene}`、`{feature_evidence}` | `layout_schema`、`shot2`；无可见文字 |
| `plaque2_prompt` | `decor_layer.instruction` | tile 2 顶部深色圆角无字承托带 | theme 色彩与装饰语言 | `layout_schema`；无可见文字 |
| `preview3_prompt` | `foreground.content` | tile 3 左上圆预览压手机上缘，主证据仍是完整手机 | `{preview_scene}`、`{feature_evidence}` | `layout_schema`、`shot3`；无可见文字 |
| `plaque3_prompt` | `decor_layer.instruction` | tile 3 顶部深色圆角无字承托带 | theme 色彩与装饰语言 | `layout_schema`；无可见文字 |

所有标题都由 PIL 的 `gen_title` 画出，不让 AI 写文本：`title0..title3` 分别且只使用 `slogan_index:0..3`，没有 `text` 参数、没有 `shared.slogan` 回退依赖。sample project 必须提供至少四项 `slogans`。

## 6. 降级预案

| 失败 step | 预案 | 交付结论 |
|---|---|---|
| `theme` | handler 中性兜底；派生占位符移除 | 可继续，背景与 AI 层退回中性但结构仍完整。 |
| `bg` | 没有可接受的连续底图时本次不能交付 | P0 背景缺失，整套废弃并重跑 `bg`。 |
| `hero_layer` | 可暂时保留背景、Hero 标题和装饰，但不得作为正式交付 | P0 phone-free Hero 缺失，重跑该层。 |
| `preview1_layer` / `preview3_layer` | 跳过该层并保留手机、标题和背景 | P1 缺失可降级交付，记录为缺少关系提示。 |
| `result2_layer` | 不能正式交付该套 | P0 前后遮挡动作缺失，重跑该层。 |
| 任一 `plaque*_layer` | 跳过承托带，保留 PIL 标题 | P1 风格弱化但文字与功能证据可交付。 |
| 任一 `gen_title` | PIL 标题本身为可靠本地链；若意外失败，停止而非让 AI 代写 | slogan 是项目输入，不能缺失或改写。 |

## 7. 硬规则与转译自检

1. `ai_image` 仅有 `bg`，它在任何手机、主题层、标题之前；其余 AI 图都走透明层后由 PIL 贴回，已保护背景与真实 UI 像素。
2. 手机框、标题中心、切片和图层 x 偏移全由 PIL/manifest 定；只有拼贴/场景/圆预览/承托带的层内外观由 AI 决定。每个 AI 定位层均引 `layout_schema`。
3. 固定的是连续背景、phone-free Hero、手机与前景的前后关系、圆预览、标题承托和四格节奏。变化的是场景、主体、色彩、装饰和功能关系；`feature_evidence` 将后 3 格的 AI 叙事绑定到实际 App，而非参考图的行业皮肤。
4. 运行时输入只受视觉槽位约束：截图不被当成预设页面，slogan 不被当成预设语义；四个 title 均显式 `slogan_index`。`analyze_theme` 同时读 `app_desc`（handler 自动注入）和 4 张不同截图。
5. 旋转只存在于 `result2_layer`：最终视觉“顶部向左” -> `overlay_layer.rotation_deg:-4`。没有 `resolve_layout.tilt_angles` 与它配对，故不存在跨 API 复制符号问题。
6. P0 AI 层均有可执行质量门和失败策略；所有 `gen_layer` 的 `out_size` 均为单格 `1290 x 2796`，显式 `size:"1456x3152"`，满足图层 scope 与出图尺寸限制。

阶段 4 应只依据本方案落盘 `templates/warm-editorial-style.json` 及必要的示意图/调试辅助文件，然后进入阶段 5 的真实成图验收。
