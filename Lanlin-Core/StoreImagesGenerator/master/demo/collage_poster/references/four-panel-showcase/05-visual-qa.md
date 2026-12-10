---
template_id: four-panel-showcase
stage: 5
status: iterate
run_dir: /Users/hql/Personal_project/Lanlin_Project/StoreImagesGenerator_dev/demo/collage_poster/outputs/four-panel-showcase_20260806-013523_s1
reference_image: /Users/hql/Downloads/图片/新模板/模板3/20260731-200651.png
---

# four-panel-showcase 视觉 QA

## 验收范围与方法

- 最终交付：`01_tiles_1.png` 至 `01_tiles_4.png`，均为 `1290x2796`。
- 调试产物：`dbg_bg.png`、`dbg_lifestyle.png`、`dbg_lifestyle_faded.png`、`dbg_bg_with_lifestyle.png`、`dbg_badge.png`、`dbg_wide_badged.png`；并核对 `snapshot.json`、`prompts.json`、`generation_requests.json`、模板、规格、计划和参考图。
- 先盲读成品，再与参考图及规格比对。没有修改模板 JSON，也没有调用生图。

## 盲读结论

四栏的连续浅色底、窗景主题和「机模 / 生活照 / 机模 / 机模」节奏可读；背景没有明显的硬切线，栏 1 的生活照边缘融合也自然。问题集中在交付切片的完整性和模板签名：栏 0 的大机模切入栏 1 左侧，栏 1 成了被截断手机、生活照和大徽章的拥挤拼贴；标题的粗白字深色描边与参考图的纯黑无描边风格偏离显著；四句标题均为无意义英语短语。

## P0 主构图

### 1. 栏 0 手机越过切片边界，栏 1 成品出现无归属的截断机身

- 现象：`01_tiles_1.png` 是完整的倾斜大机模，但 `01_tiles_2.png` 左侧仍露出同一机模的斜切残片，压住生活照中的落地灯、狗和下方内容。单张上架图独立查看时，栏 1 没有完整主体，画面像切片事故。
- 可见证据：最终图 1/2 在 x=`1290` 接缝处连续；模板 `g0` 明确配置 `phone_h_shift:0.14`、`phone_overflow:true` 与 `tilt_angles:[15.0]`，且 `p0` 在生活照叠入后才合成，因此越界机身覆盖栏 1。参考图的跨栏关系是图 1 手机局部与图 2 人物场景相邻，不应让图 2 独立交付时保留大面积残机。
- 置信度：高。
- 最可能的 JSON step/参数：`g0.params.layout.phone_h_shift`、`g0.params.layout.tilt_angles`、`g0.params.layout.phone_height_frac`，以及 `p0` 的跨格合成语义。
- 最小改法：将 `phone_h_shift` 收至不让旋转后机身进入 tile 1（建议先 `0.00`），保留 15 度倾斜但把 `phone_height_frac` 由 `0.80` 先降至约 `0.72-0.75`；若跨格确为设计硬要求，则应将栏 0/1 作为不可独立的联图交付，不能再以四张独立上架图验收。
- 复跑观察点：图 2 左缘 x=`0-80` 不再出现机框、UI 或黑色斜边；图 1 仍可完整读到首屏和标题。

## P1 模板签名与可复现性

### 2. 标题字形与参考图不一致，且栏 1 的两行标题视觉过重

- 现象：四格标题均为白填充、深绿粗描边、斜体的漫画式字形；参考图要求的是黑色粗无衬线、无描边。栏 1 的两行标题占用高且重，挤压其本已不足的顶部留白。
- 可见证据：成品可直接读到 `Flicker soft sun`、`Yoke four epochs`、`Loom vast vistas`、`Wall local stats` 均使用同一白字描边处理；参考图四栏均为纯黑标题。模板四个 `gen_title` 都声明 `text_style_id:"block_caps"`。
- 置信度：高。
- 最可能的 JSON step/参数：`t0`、`t1`、`t2`、`wide_final` 的 `text_style_id:"block_caps"`；若该预设无法输出纯色黑字，则是标题样式能力与本模板规格不匹配。
- 最小改法：将四个标题 step 换为能稳定输出黑色无描边粗无衬线的既有 `text_style_id`；若现有预设均不满足，先补一个本地 PIL 纯黑标题预设，再在 JSON 中统一引用。保持栏 0/1/2 顶部、栏 3 底部的几何，不通过 prompt 处理此问题。
- 复跑观察点：标题填充为 `theme.title_text_color`（本次为 `#133A36` 或等价深色），没有白填充和外描边；栏 1 两行的总高度不超过参考图相对顶部留白。

### 3. 四句标题语义失真，且 run 无法记录文案来源

- 现象：第二至第四句 `Yoke four epochs`、`Loom vast vistas`、`Wall local stats` 不自然，也没有表达 Tennel 的窗景、季节与观察日记价值。
- 可见证据：最终四图中的可见英文如上；`projects/tennel.json` 的 `slogans` 与之逐项一致。`snapshot.json` 只保存模板和 seed，未保存本次 `ProjectInput.slogans`，因此无法由 run 证实实际消费的项目输入。
- 置信度：高（文案质量），高（快照缺失）。
- 最可能的 JSON step/参数：`t0`-`wide_final` 的 `params.slogan_index:0..3` 消费外部 `ProjectInput.slogans`；并非几何或生图 prompt 问题。
- 最小改法：在项目输入中人工校对四句英文并令本次运行快照保存最终 `slogans`。例如可围绕 `Capture each season`、`Keep the view close`、`Every window remembers`、`Your quiet timeline`；JSON 不必把文案写死。若未来改为自动派生，应在 `analyze_theme.params.derive` 声明仅英语、短句、贴合 `app_desc`，再由可消费该字段的标题 step 使用。
- 复跑观察点：四句均可自然朗读、语义各异且关联窗景观察；不出现中文、混排、拼写错误或无意义组合词。

### 4. 徽章在栏 1 比参考图更像遮挡性 UI，尺寸和底板权重过大

- 现象：栏 1 底部的 `No.1 Window Diary` 徽章宽约 59% 单格、高约 17%，深色圆角底板覆盖餐桌主体。参考图中的橙色贴纸更轻，主要作为人物场景上的次级标识。
- 可见证据：`dbg_badge.png` 为 `760x480`，使用 `backdrop:true`；最终贴回由 `wide_badged` 的 `bottom-left + [1755,-140]` 完成，即栏 1 内 bbox 为 `(1755,2176)-(2515,2656)`。整层 alpha bbox 为 `(0,0)-(760,480)`，因为 backdrop 覆盖整张层，而非只有麦穗文字。
- 置信度：高。
- 最可能的 JSON step/参数：`badge.params.out_size:[760,480]`、`badge.params.backdrop:true` 和 `wide_badged.params.offset:[1755,-140]`。
- 最小改法：优先关闭 `backdrop`，或改为显式 backdrop dict 将 `alpha` 降至约 `70-95`、`padding_frac` 设为约 `0.10`；同时将 `out_size` 收至约 `[600,380]`，并据新宽度调整 x offset，仍保持右边距约 5%。
- 复跑观察点：生活照人物、狗和餐桌仍是栏 1 主体；徽章只作底部次要标记，不形成深色大卡片。

### 5. 固定截图与徽章的素材事实链没有被本次 run 完整保存

- 现象：可以从工作区找到 `tennel_1.png` 至 `tennel_4.png`（各 `1290x2796`），但 `snapshot.json` 未记录该次的实际输入绝对路径、截图源尺寸、`resolve_layout` 输出 frame，或手机最终 alpha bbox。无法证明最终机模来自这些文件，无法复算其贴回尺寸。
- 可见证据：`snapshot.json` 的 `picked_paths` 为 `{}`，只含模板和 seed；没有 `p0/p2/p3` 调试层。对比之下，徽章链可部分复算：参考素材 `wheat_laurel.png` 为 `924x414`，服务 raw 为 `1607x979`，目标层为 `760x480`，最终落点如问题 4。生活照链为：服务 raw `852x1846` -> `crop_screenshot target_size:[1290,2796]` -> `dbg_lifestyle_faded.png 1290x2796`，其 alpha bbox 为 `(1,2)-(1289,2794)`，落点 `[1290,0]`，完全在 tile 1。
- 置信度：高。
- 最可能的 JSON step/参数：非单一 JSON 几何错误；运行记录机制未保存 `load_asset` 解析结果和 `resolve_layout` 产物。模板侧的 `shot1`-`shot4` 仅写 `from:"screenshots", index`，不足以回放。
- 最小改法：运行层将每个 `load_asset` 的 resolved path、source size、每个 `resolve_layout` 的 frame/headline_center，以及 `place_phone` 最终 alpha bbox 写入 snapshot/debug manifest；为 `p0/p2/p3` 增加可选 debug 输出。模板无需伪造这些事实。
- 复跑观察点：报告可逐段列出 `source -> target/frame -> final bbox`；任一手机跨 tile 时能在 manifest 明确声明并被 QA 判定。

## 一致项

- 宽画布链正确：背景为一张 `5160x2796` 图，末尾切成四张 `1290x2796` 成品；无明显竖向拼接线。
- 生活照层尺寸与落点正确：最终层为整格 `1290x2796`，实际非透明 bbox `(1,2)-(1289,2794)`，以 `top-left + [1290,0]` 贴入 tile 1，不跨格。
- 本模板没有 `gen_layer`；因此不存在 `gen_layer.layer_scope` 缺失或 scope 与 alpha bbox 矛盾的问题。`gen_badge` 不是 `gen_layer`，其落点可由 `wide_badged` 的 anchor/offset 唯一推导。
- 所有可见生成文字均为英语。徽章的下游生成 prompt 明确要求英文；标题来自外部 `ProjectInput.slogans`，其问题是语义和快照记录，不是语言混排。

## 结论：ITERATE

交给 `refine-collage-template` 的最小改动顺序：

1. 收回 `g0` 的跨格机模：先将 `phone_h_shift` 调为 `0.00`，必要时把 `phone_height_frac` 降至 `0.72-0.75`，确保 tile 1 左缘无残机。
2. 将四个 `gen_title` 从 `block_caps` 换为满足参考图的纯深色无描边本地标题样式；四格仍共用同一风格，栏 3 继续落底。
3. 缩小栏 1 徽章并移除或显著减弱深色 backdrop；根据新尺寸重算 `wide_badged.offset`，保留 tile 1 右边距。
4. 不改 JSON 文案机制，只修正 Tennel 项目的四条 `slogans`，并让 run snapshot 记录实际输入和手机的确定性几何事实。

复跑时重点看：四张切片是否各自独立完整；图 2 左缘是否干净；标题是否回归参考图的黑色极简风格；生活照是否继续为图 2 主视觉；以及 manifest 是否足以复算三台手机与徽章的素材链和最终 bbox。
