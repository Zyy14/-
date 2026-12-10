---
template_id: journey-map
stage: 2
status: draft
depends_on: ["01-spec"]
---

# journey-map 阶段 2 映射审计

## 差异

### 差异 1：图 1 · 上下标题输入
- 文档说的：上下标题属于同一标题层，不另取 slogan；共享段又声明五个唯一标题槽 `0..4`。
- 我看到的：accepted signature 明确是两个不同 title 元素与不同字形处理；运行时约束要求每个展示 slogan 的标题实例有独立非负 `slogan_index`。
- 判定：不一致（P0 输入边界）。
- 建议：tile-0 上标题用 index 0、下标题用 index 1；tile-2/3/4 分别用 2/3/4，五项非空且两两不同。

### 差异 2：图 2 · `gen_cards` 几何口径
- 文档说的：使用 tile-1 局部归一化 bbox/centers，可直接传给 `gen_cards`。
- 我看到的：`gen_cards.card_w_fracs` 与 `centers` 都以整幅 6450x2796 画布归一化；局部单格比例直接传入会把卡放大/推偏 5 倍。
- 判定：文档漏了关键换算（P0）。
- 建议：局部 x 按 `(tile + x_local)/5`，局部宽按 `w_local/5`；三卡中心约 `[0.234,0.165]`、`[0.235,0.78]`、`[0.358,0.435]`，宽约 `[0.084,0.118,0.116]`；CSS 正角保持“顶部向右”。

### 差异 3：共享背景 · 分隔带
- 文档说的：同一单格背景重复五次并保留窄浅色分隔带。
- 我看到的：`stitch_tiles` 是无羽化硬拼，不会自动增加 gutter。
- 判定：不一致。
- 建议：背景 prompt 将左右边缘设计为同一浅色天空/云带，或增加确定性分隔层；首版采用边缘浅带并在背景质量门检查接缝。

### 差异 4：首格地球跨格
- 文档说的：manifest 中地球 bbox 截止 tile-0 右缘，spec 保留右出血。
- 我看到的：accepted signature 是逻辑对象跨入 tile-1；manifest 的单 scene `rect_norm` 无法表达大于 1 的 bbox，叠加图只能证明 tile-0 内部占位。
- 判定：表现力限制，spec 一致但骨架证据不完整。
- 建议：阶段 3 用 `gen_layer(out_size=[1574,1426])` + `overlay_layer(anchor:"top-left", offset:[90,640])` 明确跨缝；最终 QA 检查逻辑对象连续性。

### 差异 5：截图布局几何
- 文档说的：内联 `resolve_layout` 参数直接等同 accepted screenshot bbox。
- 我看到的：`resolve_layout` 的 frame 仍由截图纵横比与 phone sprite 计算，参数是高度/锚点，不保证 bbox 宽度精确等于签名。
- 判定：需真实运行验证，不是不存在能力。
- 建议：阶段 4 后以 debug frame 实测；偏差超过参考比例约 8% 时只调内联 layout，不改签名。

## 一致项

- 五格画布、tile-0/1 复杂构图、tile-2/3/4 上下交替节奏、背景锁死图层路线与 accepted signature 一致。
- manifest 覆盖全部 P0/P1；出血 bbox 在预演图中按画布裁切并有文字标注。
- 三张 tile-1 人物卡都为顶部向右；`gen_cards.angles` 使用 CSS 顺时针正值，不复用 `resolve_layout` 的相反符号口径。
- 每个 AI P0/P1 将在计划中同时携带 reference crop、rubric 与 hard-fail。

## 能力可行性核对

2026-08-16 现场读取代码注册表。`stitch_tiles`、`semantic_foreground`、`replace_screen_photo`、`editorial_clean` 均真实存在；spec 中引用的 handler、prompt template、PIL title style 全部合法。HANDLERS.md 的静态数量说明少于当前代码注册表，但本次以代码真值为准。

## 两条硬规则

- 规则一通过：`ai_image` 仅用于空底图；地球、人物卡、装饰均走透明层 + PIL 合成。
- 规则二通过（订正后）：截图使用 `resolve_layout`；照片卡使用 `gen_cards` 整幅坐标；地球和局部装饰使用固定尺寸 layer + 像素 offset。

## 输入边界

- 四张截图必须各自 `load_asset -> pick_person -> replace_screen_photo`，theme 与所有截图消费者只读替换后产物。
- 五个标题槽显式使用唯一 `slogan_index 0..4`，sample project 必须提供五条不同非空文案。
- 不绑定截图业务页面与 slogan 语义，只绑定承载位置、行数和视觉层级。

## 结论

接受以上 5 项订正后可进入阶段 3；没有 handler 能力缺口。截图 frame 的精确宽度与首格跨缝方向留到真实 debug/QA 复核。
