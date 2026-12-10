---
template_id: arched-window
run: arched-window_20260806-104848_s1
verified_at: 2026-08-06
result: ITERATE
---

# arched-window 视觉验收

## 结论

**ITERATE。** 五张交付图尺寸均正确（`1290×2796`），英文来源约束已生效，背景也已由主题 LLM 生成专用 prompt；但图 2 的标题层级、图 1 主图位置和图 3/5 的底部标题可读性仍未成立。

## P0

### P0-1 图 2 标题被后续情境图遮挡

- 现象：社会证明标题的中部和下部被人物/风景情境图压住，`50K+` 与右侧说明无法完整阅读。
- 可见证据：`01_tiles_2.png`；运行链中 `title2_layer` 先以 `[1290,120]` 贴到 `withtitle2`，之后 `scene1` 通过 `withscene1` 以 `[1290,0]` 叠在它上方。标题层 alpha bbox 为 `x=88..1196, y=17..375`（贴回后约 `y=137..495`），正处于 scene1 的可见区域。
- 置信度：高。
- 最可能的 JSON step/参数：`withscene1.inputs=[withtitle0,scene1]` 的图层顺序，而不是 `scene1_prompt` 本身。
- 最小改法：让 `scene1` 先贴回，然后再叠 `title2_layer`，使标题处于该格最高层；保持 title 现有 `offset:[1290,120]`，不以 prompt 避让替代层级修复。

### P0-2 所有 `gen_layer` 缺少 `layer_scope` 声明

- 现象：5 个标题层均是局部条带，但 JSON 没有单格/跨格范围声明；debug 可量到 title 透明 bbox，却无法将其与模板声明的 scope 对照验收。
- 可见证据：`title0_layer` / `t2_layer` / `t3_layer` / `title4_layer` 为 `1290×519`，`title2_layer` 为 `1290×399`；例如 `t2_layer` alpha bbox 为 `40,45–1261,460`，贴回 offset 为 `[2580,2260]`。所有对应 `gen_layer.params` 仅有 `out_size`，无 `layer_scope`；局部条带也不是完整单格 mask `1290×2796`。
- 置信度：高。
- 最可能的 JSON step/参数：上述 5 个 `gen_layer` 的 `params`。
- 最小改法：为每个标题条带显式声明 `layer_scope.kind:"span"`、连续 tile 范围、实际 mask 尺寸和贴回 anchor/offset；或者改为 `kind:"tile"` 的完整 `1290×2796` mask。复跑须保留 layer alpha bbox 与 final placement bbox。

## P1

### P1-1 图 1 主情境图没有居中，且抠图边缘生硬

- 现象：主图落在左下偏中位置，右侧留白明显大于左侧；人物和车的矩形照片边缘仍然可见，像直接贴上的方图，不是干净的拼贴抠图。
- 可见证据：`01_tiles_1.png` 中主图约位于 `x=185..855, y=1170..2060`，中心约 `x=520`，偏离单格中心 `x=645`；照片四边有直角矩形和浅色边缘残留。当前 `decor0_prompt` 已要求居中，说明仅靠 prompt 没有得到稳定几何结果。
- 置信度：高。
- 最可能的 JSON step/参数：`decor0` 的 `overlay_foreground` 为自由生成层，没有确定性 center/bbox 或独立 alpha-layer debug。
- 最小改法：把图 1 主图改为独立生成的单格图层，明确目标 bbox（中心 `x=645`、近 1:1）并使用 alpha 抠图贴回；小照片才继续走自由装饰层。复跑观察主图左右留白接近，且没有矩形底色/毛边。

### P1-2 图 3、图 5 标题压在深蓝背景上，可读性不足

- 现象：图 3 的 `Quantitate a bag`、图 5 的 `Surmount my peak` 位于下方深蓝波形区，深色标题与背景接近，部分字还被装饰干扰；缩略浏览时不清楚。
- 可见证据：`01_tiles_3.png` 和 `01_tiles_5.png`；`t2_layer` 与 `title4_layer` 均以 `y=2260` 贴回，分别使用 alpha bbox 到 `y=2720`、`y=2744`，正落在背景最深的底部区域。
- 置信度：高。
- 最可能的 JSON step/参数：`t2.params.offset:[2580,2260]`、`wide_final.params.offset:[5160,2260]` 与底部深色背景的组合；不是文案语言问题。
- 最小改法：保留现有标题层样式，在两个底部标题后面增加确定性的浅色/高对比承托带，或将标题整体上移至深蓝曲线以上；复跑须在 25% 缩略尺寸仍可完整读出标题。

### P1-3 标题样式仍未稳定复用

- 现象：图 1 是细衬线+斜体强调，图 2 为粗无衬线，图 3/5 又是另一种粗细和排法；同一套五格的标题视觉仍有漂移。
- 可见证据：`01_tiles_1.png` 至 `01_tiles_5.png`；尽管图 3/4/5 都用 `ref_title0`，其 debug alpha bbox 和最终字形显著不同。
- 置信度：中。
- 最可能的 JSON step/参数：5 个独立 `gen_layer` 都让模型重新解释标题图，而没有确定的共享字形/底板资产。
- 最小改法：图 3/4/5 使用与图 1 同一条标题生成规则、同一条带高度和同一套字体/描边约束；必要时由同一确定性 title handler 渲染文字，只将小图标交给 AI。

## 素材与语言核对

- 仰视机模源素材：`phone-worm.png` 为 `2048×2048`；本次没有 `generation_size`、raw phone layer、`target_size` 或 final phone alpha bbox，因此该素材链仍不可逐段复核。
- 标题示意图源素材：`title0-schema.png=1290×519`、`title2-schema.png=1290×399`；输出标题层尺寸与二者一致，但 scope/贴回 bbox 记录缺失，见 P0-2。
- 背景 raw 为 `853×1844`（请求 `1456×3152`）；绿幕层 raw 尺寸随请求为 `1874×839`、`2172×724`、`1942×809`、`1254×1254`、`1983×793` 等，运行目录未保存透明原层，无法复核各自的 final alpha bbox。
- `theme.json` 含 `copy_language:"English only"`，且 title prompt 消费该字段；本次可见生成文案均为英文，无中文/混排问题。

## 下一步（交给 `refine-collage-template`）

1. 调整图 2 链路，先叠 `scene1` 后叠 `title2_layer`，复跑确认标题完整无遮挡。
2. 将图 1 主图从自由 `decor0` 中拆出，使用居中近方形 alpha 图层；小照片保留为独立装饰。
3. 为图 3/5 底部标题增加浅色承托带或上移到深蓝曲线以上，并统一五格标题的确定性样式规则。
4. 补齐所有 `gen_layer` 的 `layer_scope` 与 raw/target/alpha/final-bbox debug，再复跑验收。
