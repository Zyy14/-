---
template_id: blue-security-suite
stage: 5
status: complete
depends_on: ["01-spec", "03-plan", "outputs/blue-security-suite_20260806-211030_s1"]
---

# blue-security-suite 视觉验收

运行：`outputs/blue-security-suite_20260806-211030_s1`；参考：`20260806-151841.png`。

## 盲读基线

- 输出 p1/p2 读作一组巨大斜置卡片与手持食物图，而非共享手机上的受控外溢卡簇与概览卡。
- p3 是一台可辨认手机加中心装饰，但标题极小；p1/p2 标题极大并停在顶部。
- 输出没有保持参考图的浅蓝安全/科技母题（本 run 的 `tarmis` 输入实际分析为生活饮食主题；这是运行时主题化结果，非模板硬编码错误）。

## P0 / P1 差异

### 1. p1/p2 共享手机倾角方向不一致（P0）
- 现象：输出中的共享手机/其黑色机身线条为左倾视觉；确认骨架要求 p1/p2 为正向右倾 `20°`。
- 证据：`01_tiles_1.png` 与 `01_tiles_2.png` 中跨格机身的顶边向右上倾；`g01.params.layout.tilt_angles:[20]`。
- 置信度：高。
- 最可能 step：`g01` → `place_phone(composite)`。
- 根因：骨架预览的坐标口径与 core layout 口径相反；`core/layouts` 的正角度为顶向左，而骨架脚本将正角度画成顶向右。
- 最小修改：`g01.params.layout.tilt_angles` 从 `[20]` 改为 `[-20]`；p1/p2 前景层的 `overlay_layer.rotation_deg` 也需按同一视觉口径复核，避免手机与前景相反。

### 2. p3/p4/p5 标题尺寸错误（P0）
- 现象：p3 标题实际仅约 220px 宽，远小于参考标题带；p1/p2 标题反而占据顶部大面积。p4/p5 同样使用该标题层路径，存在同一风险。
- 证据：`01_tiles_3.png` 标题“Contract any day”仅位于顶部中心小块；模板 `title3_layer/title4_layer/title5_layer` 使用 `layer_size:[1290,399]`。
- 置信度：高。
- 最可能 step：`title3_layer`、`title4_layer`、`title5_layer`。
- 根因：`gen_title` 的 layer 模式仍按 `ctx.shared.canvas.tiles=5` 执行宽画布字号缩放；但它的实际 base 已是单格 `1290×399`，发生二次缩小。
- 最小修改：layer 模式调用 `_render_pil` 时禁用 `tiles` 缩放（或让 `_render_pil` 接受显式 `tiles_override=1`）；保留 `1290×399` 和旋转逻辑。

### 3. p1/p2 联合 AI 前景不符合骨架（P0）
- 现象：p1/p2 的一次性 AI 层生成了大面积实体卡片、手和饮食照片，遮挡绝大部分两格；没有形成受控的「外溢卡簇 → 概览卡」双节点关系。
- 证据：`01_tiles_1.png`、`01_tiles_2.png`；`generation_requests.json` sequence 2 的原始返回尺寸为 `1207×1303`，后被放大到 `2580×2796`。
- 置信度：高。
- 最可能 step：`p12_foreground_layer`。
- 根因：`gen_layer` 请求档位与目标层宽高比不接近（请求 `2768×2992`，目标为 `2580×2796`），且把整幅 `guide`、宽底图和联合参考同时交给模型；模型没有可靠的 p1/p2 局部几何锚点。该问题是图层尺寸/参考设计，不是单纯 prompt 问题。
- 最小修改：制作专用 `2580×2796` 的 p1/p2 局部示意图（只含共享手机、p1 卡簇 bbox、p2 概览卡 bbox）；`p12_foreground_layer` 只引用这张局部示意图与冻结后的 p1/p2 合成图；将 layer 的实际出图档改为更接近 `2580×2796` 的合法比例，或将层拆为确定性位置的独立 card sprite 后统一在 PIL 合成。

### 4. p2 标题未在右下（P1）
- 现象：p2 标题“Summount any way”出现在顶部；确认骨架要求它在右下。
- 证据：`01_tiles_2.png`；模板 `g_title2` 声明 `title_center:[0.75,0.81]`，但视觉未遵从。
- 置信度：高。
- 最可能 step：`g_title2` → `with_title2`。
- 根因：标题 handler 的 `resolve_layout` 产物在宽画布上得到的中心/宽画布标题缩放没有与预期单格右下几何一致，需用实际 debug/单测确认绝对中心。
- 最小修改：把 p2 改为明确的本地标题层（单格 `1290×399`、`rotation_deg:0`），再用 `overlay_layer(anchor:"top-left",offset:[1290,2066])` 放置；不再依赖 `g_title2` 的整幅直接绘制。

### 5. AI 调试资产缺失（P1）
- 现象：本 run 没有 `dbg_*.png`，无法检查 p12/p3/p4/p5 的原始生图、绿幕抠图和 alpha bbox。
- 证据：输出目录仅含 tiles、snapshot、prompts、theme、generation_requests；模板所有 `gen_layer` 的 `params` 均未设 `keep_debug_layers:true`。
- 置信度：确定。
- 最小修改：为 `p12_foreground_layer`、`p3_layer`、`p4_layer`、`p5_layer` 设置 `keep_debug_layers:true`；下次 run 保存 raw greenscreen、foreground layer 与 alpha mask。

## 可量化图层核对

| step | 声明 scope / out_size | 运行记录 | 判定 |
|---|---|---|---|
| p12_foreground_layer | span `[0,1]` / `2580×2796` | 原始 AI `1207×1303`，无 alpha debug | P0：无法验证最终 alpha bbox 是否只在前两格且严重放大 |
| p3_layer | tile `2` / `1290×2796` | 原始 AI `852×1847`，无 alpha debug | P1：尺寸缩放可接受但缺少图层落点证据 |
| p4_layer | tile `3` / `1290×2796` | 有 AI 请求，无 alpha debug | P1：无法验收 bbox 与屏内关系 |
| p5_layer | tile `4` / `1290×2796` | 有 AI 请求，无 alpha debug | P1：无法验收 bbox 与聚焦卡关系 |

## 结论

**ITERATE**。先进入 `refine-collage-template`，按上述 1–5 做最小 JSON/handler 修订，开启四个 AI 图层的 debug，再复跑同一输入验收。
