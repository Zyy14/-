---
template_id: warm-editorial-style
stage: 2
status: draft
depends_on: ["01-spec"]
---

# 阶段 2 审查：warm-editorial-style

## 视觉重点基线（盲读）

参考图为一张 1656 x 896 的横向四格上架图，各格以白底、深巧克力棕的大型有机色块和暖调人物摄影统一。

### 图 1 · 本地 AI 造型师
- 一眼焦点：左侧三张圆角裁切人像构成的前后穿搭对照，以及中央的“YOUR PERSONAL AI STYLIST, LOCAL”文字。
- 优先级：P0 为三张人物图的前后变化与“CLOTHING”/“OUTFIT CHANGE”标记；P1 为中央说明文字及右侧局部手机 Lookbook 界面；P2 为爱心、星形、礼服对话框和箭头贴纸。
- 不可丢失关系：人物拼贴占左约 43% 宽度并与中段手机形成交叠；顶部深棕胶囊“CLOTHING”跨压在第一张图上；底部人物经粗箭头指向中部的人像/Lookbook 结果。
- 最可能范式：PIL 定位的多图拼贴 + 局部设备框，适配固定分栏与明确的叠放顺序。

### 图 2 · UI 浏览证据
- 一眼焦点：居中的完整手机，屏内为多张人物图组成的 Lookbook 网格。
- 优先级：P0 为直立手机及可浏览的内容网格；P1 为顶部深棕双行标题和手机右上缘的小圆预览；P2 为顶部状态栏、数字徽章和底部导航。
- 不可丢失关系：手机约占该格 79% 高度并居中偏下；标题在设备上方；小圆预览跨压手机右上边缘；深棕背景块只在设备后方承托。
- 最可能范式：PIL 定设备、标题和圆预览容器，截图提供 UI 视觉承载。

### 图 3 · 从照片生成穿搭
- 一眼焦点：居中的完整手机，手机内部一张斜置的大幅酒红连衣裙人像作为主内容。
- 优先级：P0 为居中手机与其上前压的斜置人物照片；P1 为顶部深棕双行标题、下方白色 UI 底栏；P2 为顶部状态/隐私条和右下角礼服线稿贴纸。
- 不可丢失关系：手机约占该格 79% 高度并居中偏下；主照片以轻微逆时针旋转，覆盖手机内容区约四分之三高度；深棕背景块从设备后方伸出，不能遮挡手机或标题。
- 最可能范式：PIL 定设备、背景和照片容器，AI/运行时素材只填充已定义的前景范围。

### 图 4 · 照片转风格视频
- 一眼焦点：右格几乎占满高度的完整手机，屏内大幅夜景人像；左上有一张小圆形输入照。
- 优先级：P0 为手机及屏内全屏成片人像；P1 为顶部深棕双行标题和小圆形源照片；P2 为顶部 UI、底部保存/分享面板和背景深棕弧块。
- 不可丢失关系：手机垂直居中、宽约该格 62%；小圆形源图在手机左上角并部分压住设备；标题位于设备上方留白；设备背后的深棕块只作为背景。
- 最可能范式：PIL 定位设备、标题和源图；运行时截图/输入照填充既定容器，不应由 AI 自由决定位置。

## 差异 1：结构预演 manifest · tile 1-3 的坐标系
- 文档说的：`01-spec.md`「画布与模式」将每格定义为 `1290×2796`，并说明 `resolve_layout` 先按单格计算、再以 `tile * 1290` 平移到整幅画布；`01-layout-manifest.json` 同时把每个 scene 的 `canvas` 写为 `{"w":1290,"h":2796}`。但 manifest 的 tile 1-3 `phone.rect` 分别为 `[1419,671,1031,2236]`、`[2709,671,1031,2236]`、`[3999,671,1031,2236]`，三个 `headline_center` 分别为 `[1935,318]`、`[3225,318]`、`[4515,318]`。
- 我看到的：盲读基线中后三格的手机都应在各自单格内居中。结构骨架/叠加图也显示 tile 1-3 的手机框按上述 X 值落在本 scene `1290` 宽度之外，不能作为单格 `ai_region`/frame 的确定性预演；与参考图中每格居中手机不一致。
- 判定：不一致（P0）。
- 建议：确定 manifest 使用的唯一坐标系。若每个 scene 保持单格 `canvas: {w:1290,h:2796}`，将 tile 1-3 的 phone `rect` 全部改为 `[129,671,1031,2236]`，title `headline_center` 全部改为 `[645,318]`，并让所有 `rect_norm` 保持本地坐标；最终 JSON 的 `resolve_layout(tile:1..3)` 继续产出整幅绝对坐标。若 manifest 改为整幅坐标，则每个 scene 的 canvas 必须改为 `5160×2796`，且所有 element 的 X 坐标和 renderer 解释方式统一。按阶段 1.5 现有渲染器和单格结构验收目的，推荐前一种。

## 一致项汇总

- **共享段 · 画布与范式：一致。** 参考图是四个等宽竖格构成的连续横幅：首格为无手机拼贴，后面三格以“手机 UI → 前压成果 → 沉浸成果”推进。`tiles:4`、整幅连续背景、最后 `slice_tiles` 的范式与盲读基线一致。
- **视觉重点 · P0/P1：一致。** `01-spec.md` 已将连续背景、首格主题拼贴、tile 1 的 UI 证据、tile 2 的前景成果压手机、tile 3 的完整手机和圆形来源预览列为 P0/P1，并分别给出 JSON 消费 step 和定位路线；没有把仅起点缀作用的星形、箭头或服装图标提到 P0。
- **图 1 · phone-free Hero：一致。** 左重右轻的拼贴、中央偏左标题安全区和右下方向提示吻合参考；不固定服饰、人物或英文标签也正确。Hero 主体虽由 AI 画，manifest 已提供全格允许区、标题区和转换标记区，符合该范式。
- **图 2 · UI 浏览证据：一致。** 直立居中手机、顶部胶囊标题和右上圆形预览的位置/层级与参考相符；手机由 `resolve_layout → place_phone(composite)` 定位，预览由图层贴回。
- **图 3 · 前景成果压手机：一致。** 参考中的大幅倾斜人物照压住后置手机，spec 的 `result_photo` bbox `[.05,.29,.90,.61]`、前景 z_order 4 高于 phone z_order 2 的关系正确。`overlay_layer(rotation_deg:-4)` 在 handler 中按模板口径实现为视觉顶部向左，和描述一致。
- **图 4 · 沉浸式结果收束：一致。** 近满幅直立手机、顶部标题及左上圆形来源图的层级和比例与参考一致；圆形图不会遮挡主屏中部的约束充分。
- **视觉转译与输入边界：一致。** 人物、服装、隐私文案、视频能力和具体页面均没有固化为模板契约；截图仅用于视觉承载和主题分析，标题仅从 `slogans` 取排版内容，满足输入边界要求。

## 能力可行性核对

对照 2026-08-07 本阶段执行 1 次的代码真值命令输出：

- step `type`：spec 声明的 `load_asset`、`analyze_theme`、`build_prompt`、`ai_image`、`gen_layer`、`overlay_layer`、`resolve_layout`、`place_phone`、`gen_title`、`slice_tiles` 均在当前 `HANDLERS` 注册表中。
- `build_prompt.params.template`：`clean_bg`、`foreground`、`decor_layer` 均在当前 `_TEMPLATES` 中。
- `resolve_layout.params.layout_id`：`centered_top_bleed` 在当前 layout 注册表中；首格的内联 `layout:{title_center:[.31,.54]}` 为 handler 支持的内联布局参数，不是不存在的 layout id。
- `gen_title(engine:"pil").text_style_id`：`block_caps` 在当前 text style 注册表中。
- `gen_title(engine:"ai_artword")`：未选用，无 `style_id` 待核。

**能力可行性核对：全部通过。** 未发现 spec 引用不存在的 handler、build prompt 模板、layout id、PIL text style 或 artword style。

## 两条硬规则核对

- **规则一：通过。** `ai_image` 仅在整幅背景尚未有需保护像素时出现；其后 Hero、成果、圆预览、标题承托带和装饰均声明为 `gen_layer → overlay_layer`，手机为 `place_phone(composite)`，标题为 `gen_title`。未发现背景完成后重绘底图的 `ai_image`。
- **规则二：通过，受差异 1 阻断。** 手机和标题本应由 `resolve_layout` / `place_phone` / `gen_title` 确定性定位，Hero、成果照、预览与承托带则由 AI 在 manifest 示意图限定范围内生成。这个分工正确；但 tile 1-3 manifest 坐标系未统一前，示意图不能可靠地承担 AI 定位证据。

## 多实例 handler 与输入长度核对

- 四个 `gen_title` 实例均规定显式、非负的 `slogan_index:0..3`，未使用 `params.text`，也未依赖全局单值 `shared.slogan`；这一项通过。
- 文档未给出将来 `sample_project.slogans` 的实际内容，现阶段无法实测长度；阶段 3 的 sample project 必须提供至少 4 条非空 `slogans`，覆盖最大索引 3。此为待实现前置条件，不是本次 spec 的既有硬错误。

## 结构预演核对（P0/P1）

tile 0 的 Hero、title 与转换标记，以及 tile 2 的 phone/result_photo、tile 3 的 phone/source_preview，都已在 manifest 中列为 P0/P1，并有与 spec 对应的 bbox 和 z_order。tile 1-3 的标题、手机和预览关系本身也齐全。唯一高优先级问题是差异 1 的局部/全幅坐标混用；修正后，预演可作为参考图中分格、手机占比、前压遮挡及 AI 可出现范围的有效验证证据。

## 结论

除 manifest 坐标系不一致外，规格的视觉重点、连续四格范式、P0/P1 消费路径、能力声明、AI 分层和运行时输入边界均与盲读参考和当前代码一致。应先由阶段 2.5 决定并回写差异 1，再将 `01-spec.md` 标为 reviewed。
