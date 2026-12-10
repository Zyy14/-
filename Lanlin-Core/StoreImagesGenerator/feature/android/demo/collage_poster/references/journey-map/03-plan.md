---
template_id: journey-map
stage: 3
status: draft
depends_on: ["01-spec"]
---

# journey-map 编排计划

## 一、最终范式与重点映射

采用“单格高清背景 + 五次硬拼 + 宽画布切图 + 背景锁死透明层”。manifest 的 `globe/portraits/route-plane` 映射到 `hero_world_layer` 与 `hero_portrait_cards`；tile-1 的 screenshot/三卡映射到 `g1/p1/collage_cards`；tile-2..4 frame 映射到 `g2..g4/p2..p4`；五个 title zone 映射到 `t0_top/t0_bottom/t2/t3/t4`。步骤编号与分隔带由 `structural_overlay` 本地资产提供。

## 二、step DAG

1. `shot0..3/load_asset` 读取四张运行时截图。
2. `model0..3/pick_person`：同一 `distinct_group:"journey-map-screens"`，index 0..3。
3. `screen0..3/replace_screen_photo`：每张截图各自换人；后续不再消费原始 shot。
4. `theme/analyze_theme(screen0..3)`：唯一主题分析，derive `journey_background/world_metaphor/photo_scene/progress_motifs`，`color_saturation:high`。
5. `bg_prompt/build_prompt(clean_bg)` → `bg_tile/ai_image(size:"1456x3152")` → `wide_bg/stitch_tiles` 重复五次。
6. `hero_world_prompt/build_prompt(semantic_foreground)` → `hero_world_layer/gen_layer(out_size:[1664,1500], layer_scope span[0,1])` → `with_world/overlay_layer(offset:[90,620])`。固定圆形世界、路线穿行与移动物件；具体世界材质/对象消费 `world_metaphor`。
7. `hero_portrait_prompt/build_prompt(foreground)` → `hero_portrait_cards/gen_cards`，三张圆形人物片由 model0..2 生成，整幅 centers `[[0.040,0.36],[0.150,0.45],[0.038,0.68]]`、宽 `[0.050,0.056,0.050]`、angles `[0,0,0]` → overlay。
8. `g1/resolve_layout(screen0,tile:1)` → `p1/place_phone(composite)`；随后 `collage_prompt` → `collage_cards/gen_cards`，centers `[[0.234,0.165],[0.235,0.78],[0.358,0.435]]`、宽 `[0.084,0.118,0.116]`、CSS angles `[17,17,15]`（均为顶部向右），右卡最后绘制 → overlay。
9. `badge/gen_badge` 生成动态社会证明徽章，贴在 tile-1 右下，不写死指标。
10. `g2/g3/g4/resolve_layout` 分别消费 screen1/2/3；tile-2/4 下出血、tile-3 上出血。`p2/p3/p4/place_phone(composite)` 顺序叠入。
11. `structural_overlay/load_asset` → overlay：确定性浅色分隔带与 tile-2/3/4 编号圆圈。
12. `g0_top` 提供 tile-0 合并后的三行主标题中心；`t0_top/t2/t3/t4/gen_title` 顺序叠加，全部 `engine:pil`、`text_style_id:editorial_clean`、`color_mode:theme_title_text_color`，唯一 `slogan_index:0..3`。参考首格上下双标题合并为一个槽，适配运行时按四张截图提供四条 slogans 的输入契约。
13. `tiles/slice_tiles` 输出五张。

旋转口径：三张照片由 `gen_cards.angles` 使用 CSS 顺时针正角，`+17/+17/+15` 均为顶部向右；后三格手机和所有标题为直立，不存在 API 符号转抄。

## 三、素材与输入

- 本地示意资产：`_make_structural_overlay.py` 生成 `structural-overlay.png`，只画 4 条分隔带和 3 个白色线性编号圆圈，不含主题皮肤。
- 截图：4 张；每张严格走独立换人链。若换人失败，运行可降级但 QA 必须标记。
- slogans：4 个外部槽位，首格容量 3 行、后三格容量 2-3 行，非空且两两不同；sample 仅示意。
- 机模：无需外部机模，使用 `place_phone(composite)`。

## 四、AI 降级与质量门

- `bg_tile` P0：threshold 76，最多 3 次 best-of-all；引用 overview；硬失败为可读文字、人物、手机、卡片或大场景占据安全区。失败则整套不可交付。
- `hero_world_layer` P0：threshold 78，最多 3 次 best-of-all；引用 tile-0；硬失败为缺少单一圆形世界/路线、生成 UI/文字、主体不完整。失败则 tile-0 不可交付。
- `hero_portrait_cards` P0：threshold 80，最多 3 次 best-of-all；引用 tile-0 与 model0..2；硬失败为不足三张、人物重复/身份不符、卡片相连。失败可重试，三次后若仍不足则明确降级。
- `collage_cards` P0：threshold 80，最多 3 次 best-of-all；引用 tile-1 与 model0..2；硬失败为不足三张、无白框、相连、人物身份不符、出现 UI/文字。
- `badge` P1：threshold 70，最多 2 次；引用 tile-1；失败可省略，不影响 P0。

## 五、Theme 字段消费表

| 字段 | 角色 | 消费 step / 占位符 |
|---|---|---|
| `journey_background` | 五格共用空气背景 | `bg_prompt:{journey_background}` |
| `world_metaphor` | 首格宏观世界的主题化对象/材质 | `hero_world_prompt:{world_metaphor}` |
| `photo_scene` | 人物卡的当前 App 情境 | `hero_portrait_prompt`、`collage_prompt:{photo_scene}` |
| `progress_motifs` | tile-1 徽章/小物语义 | `badge.category_hint` 由 app_desc + theme 承担；不另留裸占位符 |
| `title_text_color/accent_color/primary_color` | 标题填充/描边/阴影 | 五个 `gen_title(theme_title_text_color)` |
| `icon_motif/vibe_words` | prompt 通用装饰与氛围 | build_prompt 自动注入 |

## 六、Prompt 编排

| step | template | 固定关系 | 主题变化 | 禁止 |
|---|---|---|---|---|
| `bg_prompt` | clean_bg | 明快空气场、边缘浅带、主体/标题安全区 | `{journey_background}` | 人、手机、UI、文字、大地标 |
| `hero_world_prompt` | semantic_foreground | 一个圆形世界、路线穿行、移动物件沿路线 | `{world_metaphor}` | UI、文字、多个世界、矩形底板 |
| `hero_portrait_prompt` | foreground | 三个彼此分离圆形人物片 | `{photo_scene}` + model0..2 | 相连、额外人物、文字、手机 |
| `collage_prompt` | foreground | 三个分离白框照片卡 | `{photo_scene}` + model0..2 | AI 自行排版、相连、UI、文字 |

可见文字只由 PIL 标题或 `gen_badge` 专用逻辑生成；模板 prompt 不让通用出图模型写字。

## 七、自检

- `ai_image` 只打底；之后全部透明层/PIL 合成。
- 每个位置有数字；AI 不决定跨格位置。`gen_cards` 数字按整幅归一化。
- 固定关系完整，主题槽位都有消费者；健身类可把世界改为成长轨迹、照片改为训练场景，但圆形世界、三卡压屏与上下递进不变。
- 四张 screenshot 先换人，theme 只读替换后产物；四个 title index 唯一。
- 质量门只挂非确定性图像 step，所有 asset references 均在模板 reference 目录可解析。
