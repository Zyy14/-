# 普通上架图复用工具流：布局系统 + 标题系统 handler 化 — 设计文档

> 日期：2026-07-28
> 状态：设计已确认，待写实现计划
> 前置：`2026-07-23-步骤模板管线抽象-design.md`（engine/handler 三层）、
> `2026-07-24-ai-artword-headline-design.md`（艺术字标题通路）

## 一、背景与目标

`demo/collage_poster` 的 engine 已经把主工具的部分能力包装成了 handler：
`ai_image`+`build_prompt`（生背景）、`place_phone(composite)`（复用 core
`_composite_app_layer_im` 合成手机）。但**普通展示图**（sc2/sc3/sc4、meetup 的
无模特 final）相对主工具的 showcase，还差两块没被包装：

- **布局系统**：主工具里截图位置与标题位置由**同一个 `Layout` 对象**给出——
  `layout.app_frame` 定截图矩形，`resolve_headline_center(frame)` 从该矩形推标题位置
  （取手机上/下更大的空白带居中，保证标题不压手机）。demo 现在是 `place_phone`
  自己用 `top_frac/height_frac` 另算一套手机几何，标题则根本没有系统化定位——靠
  `decorate→ai_image` 让出图模型把 slogan **直接画进画面**。
- **标题系统**：主工具有 PIL（`text_overlay.add_headline`）与 AI 艺术字
  （`core/title_gen`）两条引擎。demo 一条都没接。

本设计把主工具这两块能力**包装成 engine handler**（不是把 `generate_single`
搬进来），让普通展示图靠模板 JSON 组合复用工具流。核心定位：**给系统一个能力，
用数据（模板 + layout_id）驱动，不为每种风格改代码。**

### 已确认的关键决策

- **A. 截图位置也一起 layout 化**：composite 展示图的手机位置从 demo 自算的
  `top_frac/height_frac` 换成 `layout.app_frame`。截图与标题同源于一个 layout
  （否则标题定位失真）。代价：sc2/3/4 手机位置不再逐像素复现旧产物（可接受）。
- **B. 两个引擎都要**：`gen_title` 支持 PIL（`add_headline`）与艺术字（`title_gen`），
  由模板 `params.engine` 选（对齐主工具 `headline_mode` 二选一）。
- **C. 配色内置进 `gen_title`**：复用主工具 `core/text_palette.derive_text_palette`
  （core 公开能力，demo 单向依赖直接 import，同 renderer 用 `_composite_app_layer_im`）。
  不单独成 handler（配色只服务标题，主工具也是在标题步内派生）。
- **方案甲：几何真源单点产出**。新增独立 `resolve_layout` step，产出
  `{layout_id, frame, headline_center}` 存黑板；`place_phone` 与 `gen_title` 都读它，
  天然同源、不在两处重算。
- **倾斜角跟 layout 走**：`place_phone` 把 `layout` 传给 `_composite_app_layer_im`，
  其内部 `_resolve_phone_angle` 自动读 `layout.phone_rotation(pi)`。demo 模板不再写
  `tilt`。（core 早已支持此参数，零改 core。）
- **边界**：只 composite 类「正放/规则单列手机」的展示图走 layout 流；**hero（带模特）、
  `place_phone(ai)` 平躺手机、meetup 特殊 final 保持现状 decorate 流不动**（平躺/旋转
  手机不在 layouts 语义内，硬套会错位）。

## 二、总体架构：三个 handler

```
[resolve_layout]  (新)  几何真源单点产出
    inputs:  截图产物（读 app_size = 原始宽高）
    params:  { "layout_id": "centered_top" }
    动作:    layout = core.layouts.get_layout(layout_id)
             frame  = layout.app_frame(canvas, app_size)      # canvas 取 ctx.shared.canvas
             center = layout.headline_box(canvas, frame)      # = resolve_headline_center
    产出:    { "layout_id", "frame": (ax,ay,aw,ah), "headline_center": (cx,cy) }

[place_phone]  (增强 composite 模式)
    inputs:  { base, screenshot, geom(resolve_layout 产物) }
    动作:    读 geom.frame 摆手机；把 layout 传给 renderer → _composite_app_layer_im
             （倾斜角由 layout.phone_rotation 自动生效）

[gen_title]  (新)  标题系统（PIL + 艺术字双引擎，内置配色）
    inputs:  { base(底图), geom(resolve_layout 产物) }
    params:  { "engine": "pil" | "ai_artword", "style_id": "chat_bubble_gradient"(仅艺术字) }
    动作:    1. 主色/配色：从 base 背景像素派生（core text_palette）
             2. engine=="pil"        → text_overlay.add_headline（在 geom.headline_center 画字）
                engine=="ai_artword" → core.title_gen 出透明艺术字 → demo 自持几何居中贴到 center
             3. 产出叠好标题的 RGBA 图
```

三层依赖不破（沿用步骤模板抽象设计）：engine 零感知；handler 是唯一碰 core 的地方；
模板纯数据。`resolve_layout`/`gen_title` 只调 core **公开** API（`get_layout`/`app_frame`/
`headline_box`/`resolve_headline_center`/`add_headline`/`title_gen`/`text_palette`），
不 import core 私有函数（守 demo 隔离约定）。

### 复用 core 一览（基本不新写核心逻辑，只包装）

| 能力 | 复用点（core 公开 API） |
|---|---|
| 取布局对象 | `core.layouts.get_layout(layout_id)` |
| 截图矩形 | `layout.app_frame(canvas_size, app_size)` |
| 标题中心 | `layout.headline_box(...)` / `layouts.resolve_headline_center(...)` |
| 布局预设参数 | `_LAYOUT_PRESETS`（centered_top / centered_top_bleed / phone_bottom …，摆位+title_center 全调好） |
| 手机倾斜 | `layout.phone_rotation(pi)`（`_composite_app_layer_im` 自动读，零改 core） |
| 合成手机 | `renderer.compose_phone` → `core.image_utils._composite_app_layer_im`（已在复用） |
| PIL 标题 | `text_overlay.add_headline`（根模块，吃 `TextStyle` + 可选 `text_palette`） |
| 艺术字标题 | `core.title_gen.generate_title_bytes` / `derive_main_color`（公开） |
| 配色派生 | `core.text_palette.derive_text_palette(bg_rgb, mood_tone, client)`（公开） |
| 文字样式预设 | `core.text_style.get_text_style(id)`（PIL 引擎所需 TextStyle） |

## 三、数据流

### resolve_layout：几何真源

```
读截图产物尺寸 app_size = (aw0, ah0)
canvas = (shared.canvas.w, shared.canvas.h)
layout = get_layout(params.layout_id)          # 未知 id 回退 DEFAULT_LAYOUT_ID
frame  = layout.app_frame(canvas, app_size)     # (ax, ay, aw, ah)
center = layout.headline_box(canvas, frame)     # (cx, cy) —— 从 frame 推空白带中心
产出   = { layout_id, frame, headline_center }
```

同一个 `layout_id` + 同一张截图 → 确定性同一个 frame/center。存黑板供下游共读。

### place_phone（composite 增强）

现状：`phone_cfg_to_app_box` 用 `top_frac/height_frac/anchor/tilt` 自算 app_box。
改造：composite 模式改为**读 `geom`**——用 `geom.frame` 折成 `_composite_app_layer_im`
的 app_box（x_frac/y_frac/w_frac 由 frame ÷ 画布得到），并把 `layout` 一并传下去让
倾斜角走 `phone_rotation`。`ai` 模式**完全不动**（平躺手机不吃 layout）。

### gen_title（双引擎，内置配色）

```
base（底图，已叠好手机）+ geom（含 headline_center）
title = shared.slogan（主/副拆分沿用主工具 _split_headline_text 口径）

# 配色（内置，两引擎共用）
bg_rgb  = text_palette.sample_bg_dominant(base 背景)
mood    = analyze_theme 的 vibe_words（若模板有 theme 产物）/ 缺省中性
palette = text_palette.derive_text_palette(bg_rgb, mood, client)   # 描边/辅色/阴影

engine == "pil":
    style = text_style.get_text_style(params.text_style_id)        # 默认预设
    add_headline_im(base, title, style=style, text_palette=palette.to_style_overrides(),
                    layout_obj=layout, app_size=app_size, ...)      # 在 center 画字

engine == "ai_artword":
    main_color = title_gen.derive_main_color(base 背景字节)
    main, sub  = 拆标题
    data = title_gen.generate_title_bytes(main, sub, main_color=main_color,
                 stroke/sub_color/shadow=palette 派生, style_id=params.style_id, client=..)
    透明 PNG → demo 自持：按 geom.headline_center 居中贴回 base（等比缩入，纯 PIL）
    ↓ 艺术字任一环硬失败（无图/拦截/抠图空/异常）
    回退 engine=="pil" 的 add_headline（保证恒有标题，对齐主工具兜底）
```

**贴回几何 demo 自持**：不引入 `orchestrator.paste_ai_headline_layer`（那是文件路径版 +
拉 core 布局系统），改用黑板已有的 `geom.headline_center` 在内存里居中贴（超画布等比缩入），
符合 demo「内存流、只调 core 公开 API」的隔离约定。

## 四、模板形态

普通展示图链（sc2/3/4、meetup final）：

```jsonc
{ "id": "sc2_shot", "type": "load_asset", "params": { "from": "screenshots", "index": 1 } },
{ "id": "sc2_geom", "type": "resolve_layout",
  "inputs": ["sc2_shot"], "params": { "layout_id": "centered_top" } },
{ "id": "sc2_bg",   "type": "ai_image",
  "inputs": ["sc_bg_prompt", "sc2_shot"], "params": { "size": "canvas" } },
{ "id": "sc2p",     "type": "place_phone",
  "inputs": ["sc2_bg", "sc2_shot", "sc2_geom"], "params": { "mode": "composite" } },
{ "id": "sc2",      "type": "gen_title",
  "inputs": ["sc2p", "sc2_geom"],
  "params": { "engine": "ai_artword", "style_id": "chat_bubble_gradient" } }
```

变化点：
- `place_phone(composite)` 的 `top_frac/height_frac/anchor/tilt` **删除**，改吃 `geom`。
- **不再走 `decorate→ai_image` 画 slogan**；标题由 `gen_title` 出。
- 若仍要 AI 补装饰/母题图标：保留一个 `decorate` 步，但 instruction **删掉「写标题文案」**
  那句，只留装饰（可选，第一版可先不加，先看纯标题图层效果）。

**不动的**：dating 的 `heroF`（带模特、`place_phone(ai)` 平躺）、meetup 若定为特殊
final 的那张——保持现有 decorate 流。

## 五、错误处理与隔离

- **艺术字硬失败自动回退 PIL**：无图/安全拦截/抠图空/异常 → `gen_title` 内改走 PIL
  `add_headline`，保证每张图恒有标题（对齐主工具）。整段包 try，失败只 warning。
- **配色失败降级**：`derive_text_palette` 返回 None / 抛错 → 用 `get_text_style` 预设的
  默认配色（不派生），标题照出。
- **单 step 失败不炸整套**：沿用 server `_run_one_set` 语义，落 `.error.txt` 画廊红卡。
- **隔离不破**：core 对 demo 零感知；demo 单向依赖 core 公开 API、不改 core、不 import
  core 私有函数；demo 仍可随时删。

## 六、测试范围（遵守 CLAUDE.md）

demo 内新增/增强 handler，**不改 core**，无主工具回归面，不跑全量。

- `resolve_layout`（确定性）→ 新增 `test_handler_resolve_layout.py`：固定截图尺寸 +
  layout_id → 固定 frame/center；未知 id 回退 DEFAULT；canvas 从 shared 取。
- `place_phone`（几何增强）→ 扩 `test_handler_place_phone.py`：composite 读 geom 摆手机
  的落点可复现；`ai` 模式行为不变（回归）。
- `gen_title`（分派 + 配色 + 贴回）→ 新增 `test_handler_gen_title.py`：monkeypatch
  掉真实 AI/PIL 内核，只测 engine 分派（pil/ai_artword 各走哪条）、艺术字失败回退 PIL、
  配色失败降级、贴回几何用 geom.center。**不打真实出图**。
- engine 无回归 → `test_engine.py`（真实 HANDLERS 表跑通最小链）。
- 全量回归留 dev→master 合并前人工统一跑。

对应命令（写 plan 时逐个列出，禁裸全量）：
`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py demo/collage_poster/tests/test_handler_place_phone.py demo/collage_poster/tests/test_handler_gen_title.py demo/collage_poster/tests/test_engine.py`

## 七、实施顺序（供写 plan 拆分参考）

1. `resolve_layout` handler + 注册 + 单测（几何真源，无 AI，先立地基）。
2. `place_phone` composite 改吃 `geom`（含倾斜跟 layout）；`ai` 模式零改 + 回归单测。
3. `gen_title` handler：先 PIL 引擎（含内置配色）+ 单测。
4. `gen_title` 接艺术字引擎（`title_gen`）+ 失败回退 PIL + 单测。
5. 迁移 sc2/3/4（+ 视情况 meetup final）模板为 layout 流；画廊人眼验收艺术字/PIL 两档效果。

每步以「相关 handler 单测 + engine 无回归」为锚点；AI 出图效果交画廊人眼。

## 八、明确不做（YAGNI）

- ❌ 改 `core/`、改主工具 `app.py`。
- ❌ 把 hero / 平躺手机 / 特殊 final 也 layout 化（平躺不在 layouts 语义内）。
- ❌ 单独的 `derive_palette` handler（配色内置 gen_title，将来贴纸要复用再拆）。
- ❌ 复用 `orchestrator.paste_ai_headline_layer`（文件路径版，改用 demo 内存贴回）。
- ❌ 贴纸/母题 handler 化（本设计不含，登记为后续）。
- ❌ 前端选 layout/engine 的 UI（demo 阶段写死在模板 params，先验证能力）。
