# AI 艺术字标题 设计文档

日期：2026-07-24
状态：设计已确认，待写实现计划

## 一、背景与目标

当前标题完全由纯 PIL 渲染（`text_overlay.add_headline`），不走 AI——项目当初特意如此，
因为图像模型直接渲染文字的拼写/字体/清晰度不可靠（见 `text_overlay.py` 开头说明）。

本设计新增一条 **AI 艺术字标题** 通路：把标题文案交给图像模型，按参考图风格画出一整块
带效果的艺术字，抠图后作为透明图层贴回主图，**替代**该图的 PIL 标题。新旧两条路
**并存、可切换**，默认仍走 PIL，失败自动回退 PIL。

### 已确认的关键决策

- 形态：AI 画一整块艺术字（主标题 + 副标题一起），抠图后当图层贴回，替代 PIL 标题。
- 文案：英文短标题；接受生成后人工挑图，不做自动文字校验（不引 OCR）。
- 参考图：固定的风格参考图库，按风格 id 选用，零上传 UI；参考图为**透明底**、固定宽高。
- 颜色：喂给 AI 的是完整配色结构——主色（反推）+ 描边/辅色/阴影（配色库那套）。
- 主色来源：从**背景**像素反推（`sample_bg_dominant`），再 `_push_for_contrast` 与背景拉开
  对比，保证「一体性 + 突出」。截图主色不参与（仅背景采样失败时兜底）。不引入品牌色字段
  （项目当前无品牌色色值，只有文字性 `mood_tone`）。
- 取代 vs 并存：新增 `headline_mode` 维度（`pil` | `ai_artword`），默认 `pil`，与 PIL 标题并存可切换。
- 图层尺寸/位置：AI 输出 resize 到**固定宽高**；贴回时**居中锚定到布局标题中心**
  （`resolve_headline_center`），超画布则等比缩入。
- 抠图：AI 在**绿底**上作画，沿用 `_remove_solid_background`（chroma green），零改抠图逻辑。
- 兜底：硬失败（无图/安全拦截/抠图空/异常）自动回退 PIL，保证每张图恒有标题；软失败人工挑图。
- recompose 硬约束：重合成路径零 AI——只贴回缓存的 `__headline_ai.png`，绝不重新调 AI。

## 二、总体架构

新增标题维度 `headline_mode`：`pil`（现状，默认）| `ai_artword`（新）。

核心原则（与贴纸/模特一致）：**AI 只在生成时跑一次，产出透明 PNG 图层落盘；之后所有
recompose 只贴回缓存图层，不再碰 AI。**

### 新增文件

- `core/title_gen.py` — AI 艺术字编排（照抄 `core/sticker_gen.py` 骨架）：
  反推主色 → 拼 prompt → 调 Gemini（带参考图）→ 抠绿底 → resize 到固定宽高 → 返回透明 PNG 字节。
- `core/title_gen_prompt.json` — prompt 模板：`base` + 槽位 `{title}` / `{sub}` /
  `{main_color}` / `{stroke}` / `{sub_color}` / `{shadow}` / `{style}`。
- `core/title_styles.json` — 艺术字风格库（风格 id → `prompt_fragment` + 参考图文件名），
  照抄 `core/sticker_styles.json` 结构。
- `assets/title_refs/` — 固定宽高、透明底的参考图（每风格一张）。
- `tests/test_title_gen.py` — 单测。

### 改动文件

- `core/orchestrator.py` — Step C 按 `headline_mode` 分叉；recompose 分叉；meta 落字段。
- `app.py` + `static/*.js`（+ `static/style.css`）— 生成面板新增 `headline_mode` 开关。
- `core/scheduler.py` — 可选纳入 `headline_mode` 维度（**先不纳入**，默认 pil，仅用户显式选 AI 才走）。

### 复用（基本不新写核心管线）

| 能力 | 复用点 |
|---|---|
| 反推主色 | `core/text_palette.py::sample_bg_dominant` |
| 对比度兜底 | `text_palette.py::_push_for_contrast` / `contrast_ratio` / `enforce_contrast` |
| 取描边/辅色/阴影 | `orchestrator._apply_text_palette` + `TextPalette.to_style_overrides` |
| AI 客户端/模型/安全设置 | `config.get_client` / `config.IMAGE_MODEL` / `prompt_builder._loosest_safety_settings` |
| 取返回图字节 | 照抄 `sticker_gen._extract_image_bytes` |
| 传参考图 | 照抄 `model_gen.py:202` 的 `contents=[prompt, ref_img]` |
| prompt 拼装骨架 | 照抄 `sticker_gen.build_sticker_prompt`（模板 + 槽位替换） |
| 抠图 | `image_utils._remove_solid_background` + `getbbox` 裁白 |
| 定位 | `layouts.resolve_headline_center` |
| 合成 | PIL `alpha_composite` |

## 三、数据流

### 生成时（`generate_single` 的 Step C 分叉）

```
mode == "pil"（默认）  → 现状 _apply_text_palette → add_headline   ← 完全不动

mode == "ai_artword" →
  1. 反推主色
     bg_rgb     = sample_bg_dominant(背景字节 data)
     main_color = _push_for_contrast(bg_rgb, bg_rgb, 阈值)   # 从背景出发再拉开对比
     （背景采样失败 → 截图主色兜底 → 仍失败 → 中性色）
  2. 取配色库那套（复用现有）
     _, overrides = _apply_text_palette(...)                # stroke / sub_color / shadow
  3. 拼 prompt
     build_title_prompt(title, sub, main_color, stroke, sub_color, shadow, style_id)
  4. 调 Gemini
     client.models.generate_content(
        model=IMAGE_MODEL,
        contents=[prompt, 参考图],                           # 照抄 model_gen
        config=response_modalities=["IMAGE"] + 固定 aspect_ratio + safety)
  5. 抠底色
     _extract_image_bytes → _remove_solid_background(绿底) → getbbox 裁白
  6. resize 到固定宽高 → 落盘 __headline_ai.png
  7. 贴回
     center = resolve_headline_center(画布, app_frame)
     固定宽高图层居中贴在 center（超画布等比缩入）→ alpha_composite
  ↓ 步骤 4/5/6 任一硬失败（无图/拦截/抠图空/异常）
  回退 PIL：走 mode==pil 那条 add_headline，保证一定有标题
```

meta 落盘：`headline_mode` / `title_style_id` / `main_color`（反推主色）/
`headline_ai_layer`（`__headline_ai.png` 路径）。

### 重合成时（recompose，零 AI）

```
meta.headline_mode == "pil"        → 现状：回读 meta.text_palette → add_headline 重画  ← 不动

meta.headline_mode == "ai_artword" →
  读 __headline_ai.png 缓存图层
  → resolve_headline_center 重新定位（布局可能变了）
  → 固定宽高居中贴回（纯 PIL，零 AI）
  ↓ 图层丢失/损坏
  回退 PIL 重画（读 meta.text_palette）
```

## 四、错误处理

- **硬失败自动回退 PIL**：无图 / 安全拦截 / 抠图空 / 任何异常 → Step C 改走 `mode==pil`
  的 `add_headline`，保证每张图恒有标题。AI 分叉整体包 try，失败只 warning 不中断主流程
  （与贴纸/模特「失败不影响产出」一致）。
- **软失败（字错/糊）人工挑图**：不引 OCR，不自动判定；英文短标题 + 生成后肉眼挑。
- **recompose 永不因缺图崩**：`__headline_ai.png` 丢失/损坏 → 回退 PIL 重画。

## 五、测试

遵循项目 `CLAUDE.md`「测试范围」：只测本次触及模块 + 直接上游，不跑全量。

- `core/title_gen.py`（新增）→ 新建 `tests/test_title_gen.py`，用 fake client（仿贴纸测试，
  不打真实 AI）：
  - 主色反推/融合（背景采样 → 对比度拉开；采样失败兜底路径）；
  - prompt 拼装（各槽位正确替换）；
  - 抠图 + resize 到固定宽高（输出尺寸/透明度正确）；
  - 失败路径：无 client / 无图返回 / 抠图后为空 → 返回 None。
- `_apply_text_palette` 复用不改 → 跑 `tests/test_text_palette*.py` 确认无回归。
- orchestrator Step C 分叉 → 跑相关 orchestrator / 标题端点测试；重点覆盖「AI 硬失败回退 PIL」。
- 前端开关（纯 `static/*.js` + 复用 `app.py` 端点）→ `node --check` + 前端行为自检 +
  `git diff` 仅限所改前端文件，不写 pytest。
- 全量回归留到 dev→master 合并前人工统一跑。

## 六、分期

- **第一期（本设计）**：`headline_mode` 维度 + `title_gen` 生成通路 + 生成时/recompose 分叉
  + 前端开关 + 兜底 + 单测。
- **第二期（后续，非本设计范围）**：结果页「换标题风格 / 重生成艺术字」入口——照抄换模特的
  `_run_model_regen_job`，新端点 `POST /api/recompose/headline_regen` → worker 重新调
  `title_gen` → 覆盖 `__headline_ai.png` → recompose 贴回（走 job worker，不走 recompose 零 AI 路径）。

## 七、相关文档

- 新增一种艺术字风格的操作指南（放参考图 + 加 `title_styles.json` 条目 + 写 prompt 的踩坑项）：
  见 `docs/AI艺术字标题-新增风格指南.md`。
