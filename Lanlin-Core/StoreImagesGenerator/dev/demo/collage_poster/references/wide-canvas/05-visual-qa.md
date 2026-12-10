---
template_id: wide-canvas
stage: 5
status: iterate
depends_on:
  - outputs/wide-canvas_20260806-013542_s1
reference_images: []
---

# wide-canvas 视觉验收（20260806-013542_s1）

## 验收范围

本轮读取了模板、最终四张切图、`dbg_*.png`、`snapshot.json`、`prompts.json` 和
`generation_requests.json`。`references/wide-canvas/` 只有手机簇版式素材 `phones.png`，没有
`01-spec.md`、`03-plan.md` 或原效果图；以下以模板注释所定义的四联全景关系为准。

## 盲读基线

四张最终切图均为 `1290×2796`，整幅 `dbg_wide_final.png` 为 `5160×2796`。主构图成立：图 1 的
四屏手机簇压入图 2，图 2 的窗户贴纸簇压入图 3，图 3 的手机压入图 4；四句标题均在顶部留白带且在
手机/贴纸之后绘制。背景连续，无切缝或拼格感。

可见的主要问题是：四句英文虽然没有中文/混排，却是缺少语义的词组（如 `Yoke four epochs`、
`Loom vast vistas`、`Wall local stats`），不适合作为 TenneI 这类静谧记录 App 的上架文案。

## P0

### 1. 两个跨格 `gen_layer` 未声明 `layer_scope`，跨格贴回无法由模板审计

- 现象：`stack` 与 `sticker` 都实际跨越两个 tile，但各自的 `gen_layer.params` 只有 `out_size` 和
  debug 开关，缺少必须的 `layer_scope.kind:"span"` / 连续 `tiles` 声明。
- 可见证据：`stack` 输出层为 `2051×2516`，alpha bbox 为 `(62,70)-(1991,2380)`；以
  `bg2` 的 `bottom-left` 贴回后，最终 bbox 为约 `(62,350)-(1990,2661)`，横跨 tile 0/1。
  `sticker` 输出层为 `1548×2237`，alpha bbox 为 `(1,668)-(1546,2237)`；以 `bg1` 的
  `bottom-left + offset:[1400,0]` 贴回后，最终 bbox 为 `(1401,1227)-(2946,2796)`，横跨
  tile 1/2。两者都没有可由 JSON 直接验证的 scope。
- 置信度：高。
- 最可能 step/参数：`stack.params` 与 `sticker.params` 的 `gen_layer` 配置；其下游分别是
  `bg2`、`bg1` 的 `overlay_layer`。
- 最小改法：为 `stack` 加
  `layer_scope:{"kind":"span","tiles":[0,1]}`，为 `sticker` 加
  `layer_scope:{"kind":"span","tiles":[1,2]}`；保留现有明确的 anchor/offset。复跑时核对
  alpha bbox 仍只影响相应 span，且 `stack` 不越过 x=2580、`sticker` 不越过 x=3870。

### 2. `stack` 的 raw AI 尺寸记录和 raw debug 图互相矛盾，素材链不可复算

- 现象：同一 `stack` 层的运行请求记录为 raw `1792×2400`，而保留的
  `dbg_stack.raw.png` 实际为 `2576×3152`。无法判断哪一个才是服务端原始返回、是否发生了未记录的
  中间缩放。
- 可见证据：`generation_requests.json` sequence 3 的 `request_size` 为 `2576×3152`、
  `raw_size` 为 `[1792,2400]`；磁盘中的 `dbg_stack.raw.png` 却是 `2576×3152`。
  后续透明目标层为 `2051×2516`，最终摆放 bbox 如 P0-1。尺寸比例本身接近目标，但事实记录冲突。
- 置信度：高。
- 最可能 step/参数：`stack` 的 `gen_layer(backend:"gemini", keep_debug_layers:true)` 及其
  raw-debug/请求记录链，而不是版式 prompt。
- 最小改法：修正 `gen_layer` 或运行记录：同一次运行必须同时保存并一致地记录
  `request_size → service raw_size → debug raw 文件尺寸 → target_size → final alpha bbox`；若 debug
  文件已被规范化，改名为 `*.normalized.png`，并另存真实 raw。修好后再复跑一次 stack。

## P1

### 3. 四句标题语义失真，第二至第四格尤其像无意义占位词

- 现象：`Flicker soft sun` 尚可勉强理解，但 `Yoke four epochs`、`Loom vast vistas`、
  `Wall local stats` 不自然且与 App 的「观察窗景、季节和回忆」主题没有稳定关联。
- 可见证据：最终宽图顶部四格均可直接读到上述英文；没有中文或混排。标题顶边约为
  `y=142–145px`，所以问题是文案来源而非几何落点。第二格因两行折行视觉重量也高于其余三格。
- 置信度：高（成品文案）；中（具体上游输入未在 snapshot 落盘）。
- 最可能 step/参数：`t0`–`wide_final` 的 `gen_title(slogan_index:0..3)` 消费
  `ProjectInput.slogans`；本 run 的 `snapshot.json` 未保存项目文案，`analyze_theme` 也没有
  `params.derive` 来约束/产出英文标题来源。
- 最小改法：在调用模板前传入已人工校对的四条 `slogans`（每条 2–4 个英语词，并设定相近字数），
  例如围绕 `Quiet moments`、`Seasons in view`、`Keep every window`、`Your window story`；同时让
  run snapshot 记录最终 `slogans`。若要自动派生，则先扩展可消费的标题字段，再在
  `analyze_theme.params.derive` 明确“仅英文、自然短句、贴合 app_desc”的来源约束。

### 4. `sticker` 的落点与模板说明不一致，且贴纸簇在图 2/3 的视觉比重偏重

- 现象：模板注释写的是 tile 1 左缘 `offset:[1290,0]`，实际 JSON 为 `[1400,0]`；这会留下
  110px 的图 2 左侧空带，并将贴纸右缘推至图 3 的 366px。成品中大面积高对比窗户贴纸成为图 2/3
  最强视觉主体，削弱了图 2 被手机簇延续、图 3 展示单机的层次。
- 可见证据：实际最终 bbox 为 `(1401,1227)-(2946,2796)`；其左缘不是 tile 1 起点 x=1290，右缘比
  tile 2/3 接缝 x=2580 多出 366px。`dbg_sticker.png` 也显示一个高密度、近满宽的贴纸堆。
- 置信度：高（配置/落点）；中（视觉权重判断）。
- 最可能 step/参数：`bg1.params.offset:[1400,0]`，以及 `sticker.params.out_size:[1548,2237]`。
- 最小改法：先统一文档与 JSON。若设计目标真是“从 tile 1 左缘开始、仅轻压 tile 2”，将 offset 改回
  `[1290,0]` 并把 `out_size` 宽度收至约 `1410–1450px`（或降低贴纸簇占比）；复跑观察图 2 是否仍被
  手机簇和图 3 单机清楚地主导。

## 尺寸与落点事实表

| 图层 | 来源 → raw AI | `target_size` | 最终 alpha bbox / 贴回 |
|---|---|---:|---|
| `stack` 手机簇 | `references/wide-canvas/phones.png` `2051×2516` + 4 张 `1290×2796` 截图 → 记录 `1792×2400`，但 raw debug 为 `2576×3152`（冲突） | `2051×2516` | bbox `(62,350)-(1990,2661)`；`bottom-left`，跨 tile 0/1 |
| `sticker` | 纯 prompt（无固定源）→ `1042×1509` | `1548×2237` | bbox `(1401,1227)-(2946,2796)`；`bottom-left + [1400,0]`，跨 tile 1/2 |
| `p2` 手机 | `tennel_3.png` `1290×2796` → 无 AI raw | 由 `resolve_layout g2` 决定 | 模板注释为 x=`2967–4062`，跨 tile 2/3 |
| `p3` 手机 | `tennel_4.png` `1290×2796` → 无 AI raw | 由 `resolve_layout g3` 决定 | 模板注释为 x=`4257–5352`；最右 192px 被最终切片裁掉 |

## 成对元素与跨格基线

- 四格均使用 `block_caps`，标题顶边约同为 `y=142–145px`，没有跨格基线漂移。
- 图 1/4 并非同一内容的成对元素；同样式标题的字形、白填充与深描边一致。
- 所有可见生成文案均为英语；本轮问题是语义质量，不是中文/混排。语言约束缺失于
  `analyze_theme.params.derive`，但当前标题实际来自 `ProjectInput.slogans`，应优先修正文案输入与其
  快照记录。

## 结论：ITERATE

交给 `refine-collage-template` 的最小修改与复跑观察点：

1. 给 `stack` / `sticker` 添加上述 `span layer_scope`，复跑检查 alpha bbox 不越出 `[0,1]` / `[1,2]`。
2. 修复 stack 的 raw-size 记录与 raw debug 文件的一致性，再复跑确认五段尺寸链可复算。
3. 传入并快照四条已校对的英文 `slogans`；观察四格是否仍共用约 `y=143px` 顶边且不出现异常折行。
4. 统一贴纸的说明与 offset；若降低其占比，观察图 2 的手机簇和图 3 的单机是否重新成为各自主角。
