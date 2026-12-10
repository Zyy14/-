---
template_id: dream-vision-board
stage: 3
status: draft
depends_on: ["01-spec"]
---

# dream-vision-board 编排方案（03-plan）

## 一、最终范式与 P0/P1 映射

采用「单格高清背景 → `stitch_tiles` 宽画布 → PIL 确定性图层 → `slice_tiles`」；画布为
`{w:1290,h:2796,tiles:5}`。P0/P1 分别由：图 1 原机模层、图 2 两次单卡层及路线层、图 3/5
命名布局手机、图 4 双手机层、图 1/4 单格底词层实现。`ai_image` 只用于空白背景。

### 共用步骤

| id | type | inputs | 关键 params |
|---|---|---|---|
| `shot_0`…`shot_4` | `load_asset` | — | `from:"screenshots"`, 仅作为主题分析和可选手机槽；模板不绑定功能语义 |
| `theme` | `analyze_theme` | 五张 `shot_*` | derive: `story_role`,`hero_feature_word`,`create_feature_word`,`context_photo_subject`,`connection_motif` |
| `bg_prompt` | `build_prompt` | `theme` | `clean_bg`；浅色顶部留白、下部主题色场、轻纹理、无文字/手机/人物 |
| `bg` | `ai_image` | `bg_prompt` | `size:"1456x3152"` |
| `wide_bg` | `stitch_tiles` | `bg` × 5 | — |

### 图 1（tile 0）

1. `slice_tiles(wide_bg,index:0)` → `tile0_bg`。
2. `build_prompt(title_decor_layer,text:"")`：只在单格底部生成清晰的 `{hero_feature_word}`，其余纯绿。
3. `overlay_foreground(tile0_bg,title prompt,size:"1456x3152")` → `tile0_word`。
4. `overlay_layer(wide_bg,tile0_word,anchor:"top-left",offset:[0,0])` → `wide_hero_word`。
5. `load_asset(path:"references/dream-vision-board/hero_mockup_layer.png")` → `hero_mockup`；该层由制备脚本原样放置用户 PNG，不旋转、不改透视。
6. `overlay_layer(wide_hero_word,hero_mockup,anchor:"top-left")` → `wide_hero`。

### 图 2（tile 1）

1. 两条 `build_prompt(foreground)`：各自消费 `{context_photo_subject}`，生成分离、无字的圆角主题内容卡。
2. 两次 `gen_cards(count:1)`：小卡 `card_w_frac:0.104,centers:[[0.274,0.35]],angles:[-8]`；大卡 `card_w_frac:0.152,centers:[[0.328,0.68]],angles:[6]`。
3. 两次 `overlay_layer`，大卡后叠，得到 `wide_cards`。
4. `build_prompt(foreground)` → `gen_layer(out_size:[1290,2100])`：仅生成 `{connection_motif}` 的节点与无字进展路线；`overlay_layer(anchor:"top-left",offset:[1290,480])` → `wide_route`。
5. `slice_tiles(wide_route,index:1)` → `tile1_base`；`title_decor_layer(text:"")` 以 `{story_role}` 生成窄胶囊提示条 → `overlay_foreground`；`overlay_layer(offset:[1290,0])` 贴回 → `wide_tile1`。

### 图 3（tile 2）

`resolve_layout(shot,layout_id:"centered_top",tile:2)` → `place_phone(composite)` →
`gen_title(engine:"pil",text_style_id:"block_caps")`。随后一层 `decor_layer`/`overlay_foreground`
仅在第 3 格生成无字主题节点，得到 `wide_tile3`。

### 图 4（tile 3）

1. `slice_tiles(wide_tile3,index:3)` → `tile3_bg`；`title_decor_layer(text:"")` 消费
`{create_feature_word}` → `overlay_foreground` → `overlay_layer(offset:[3870,0])`，得到 `wide_word4`。
2. 两组**已注册** overflow tilt `resolve_layout` + `place_phone(composite)`：后机先贴、前机后贴。
3. 为使两机分别偏左上/右下，阶段 4 通过透明手机层的 `overlay_layer.offset` 精确调整；不传内联布局伪参数、不使用 AI 贴手机。

### 图 5（tile 4）与交付

`resolve_layout(shot,layout_id:"centered_top",tile:4)` → `place_phone(composite)` →
`gen_title(pil,block_caps)` → 限定第 5 格的无字 `decor_layer`/`overlay_foreground`。最后
`slice_tiles` 切分为 5 张，`outputs:["tiles"]`，顺序为 tile 0 至 tile 4。

## 二、素材清单

- 必需：用户提供的图 1 透明机模，阶段 4 原样制成 `hero_mockup_layer.png`。
- 截图：至少 1 张可读竖版截图；图 3/5 用完整黑框承载，图 4 两个手机槽可复用截图但不绑定索引。
- 不需要位置示意图：所有手机、卡片和路线由 PIL 参数定位；AI 只决定卡内情境和连接物外观。

## 迭代修订（2026-08-05，优先于以上历史 step 链）

- 图 1 改为 `load_asset(hero_mockup_source.png)` → `place_phone(mode:"ai", backend:"gemini")`，不得读取
  `hero_mockup_layer.png`。`target_size:[1892,2217]` 固定最终贴回尺寸，再以 bottom-left 锚点与 offset 精确
  取得首格左对齐、垂直居中。
- 图 1/4 撕纸层和图 2 路线层的 `gen_layer.out_size` 一律为 `[1290,2796]`，用 `overlay_layer(anchor:"top-left")`
  按所属 tile 的左上角直接贴回。
- 图 1/3/5 顶部标题走同一份 `title_style_ref` 图层路线，顶边 y 统一为 120；所有可见 AI 文案在 derive 与
  prompt 中双重声明 English only。

## 三、AI 降级

- 背景失败：整套无法交付（无底图）。
- 主题卡失败：保留卡位但可复用有效卡，路线照常交付。
- 路线/装饰失败：不影响手机和主叙事，省略该 P2 层。
- 图 1/4 功能词失败：保留空白底部词区；阶段 4 可换固定 `params.text`，牺牲主题化。

## 四、Prompt 编排表

| step | template | 固定关系 | 主题化槽位 |
|---|---|---|---|
| `bg_prompt` | `clean_bg` | 浅上深下、主体压色块 | `primary_color`,`accent_color`,`vibe_words` |
| `small_card_prompt` / `large_card_prompt` | `foreground` | 分离圆角内容卡 | `context_photo_subject` |
| `route_prompt` | `foreground` | 两卡之间的节点与路径 | `connection_motif`,`accent_color` |
| 图 1/4 词层 | `title_decor_layer` | 底词在机模之后 | `hero_feature_word` / `create_feature_word` |
| 图 2 胶囊 | `title_decor_layer` | 顶部窄单行提示条 | `story_role` |
| 各格装饰 | `decor_layer` | 稀疏环绕且避让主体 | `icon_motif`,`connection_motif`,`vibe_words` |

## 五、自检

- `ai_image` 仅打底；其余 AI 输出均为绿幕/PIL 图层。
- 手机、卡片、路线位置均由 PIL 定义；无 AI 位置示意图依赖。
- 主题变更时，颜色、卡片情境、连接物与功能词改变；五格节奏、卡片递进、双机层级与机模遮字关系保持。
