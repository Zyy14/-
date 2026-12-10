---
template_id: <与最终 templates/<id>.json 一致>
stage: 1
status: draft            # draft → reviewed（阶段 2.5 订正后）
depends_on: ["01a-brief"]
reference_images:        # 效果图路径列表，几张写几行
  - <path/to/hero.png>
---

# <id> 识图规格（01-spec）

> 本文档是阶段一识图产出，供阶段二逐项核、阶段三照做。几何**以数字为准**，
> 数字来自 `resolve_layout`（从 layout 全集挑最接近的、取它返回的 frame/headline_center），
> 没有对应 layout 的（如卡片簇）才自己给归一化 `centers`/`angles`。**不许人肉量像素**。
> （handler / layout / 各类枚举的全集一律以 HANDLERS.md 为准，不在本骨架里抄清单。）
>
> 每一项四字段：`观察`（图里看到什么）/ `分档`（固定几何 · 固定视觉关系 · 主题化槽位 · 项目输入）/
> `落地`（哪个 handler + 关键参数含具体数字）/ `备注`（折损、降级、做不到的部分）。

## 一、共享段（四张图共用的约束）

### 画布与模式
- 观察：
- 分档：
- 落地：`canvas: {w:, h:, tiles:}`。宽图多格用 `tiles>1` + `slice_tiles`；单图 `tiles` 省略（=1）。
- 备注：

### 范式决策与视觉重点
- 最终范式：
- 效果图证据与未选范式的原因：
| 视觉重点 | 优先级 | 图面证据 | JSON 消费 step | 定位方式（PIL / 示意图 / AI） | 缺失后果 |
|---|---|---|---|---|---|
|  | P0/P1/P2 |  |  |  |  |

### 背景策略
- 观察：（四张共用一张底图 / 各出一张 / 宽画布整幅一张）
- 分档：
- 落地：（`build_prompt(clean_bg|portrait_bg)` → `ai_image`；或 `photo_collage`；或宽画布 `size="canvas"`）
- 备注：

### 视觉转译 → JSON 表
> 一行对应一个设计关系。固定几何落 params；固定关系落模板专属 prompt；主题化槽位必须有实际消费者。
| 参考表现 | 设计作用 | 固定几何 / 视觉关系 | 主题化槽位与来源 | JSON 消费 step / 参数 |
|---|---|---|---|---|
|  |  |  |  |  |

### 标题风格
- 观察：
- 分档：
- 落地：见「四、title 两条路」，选定走哪条 + 具体 style_id / text_style_id
- 备注：

### 四张之间的一致 / 变化约束
- 必须一致：（如背景色系、字体、装饰母题——靠单个 `analyze_theme` 喂全部截图保证）
- 该变化：（如每张 layout、每张标题区域和排版节奏；不预设运行时标题文案）
- 默认输入硬约束：四张截图均先做屏内换人；每张使用不同模特（同一 `distinct_group`、不同 `index`），
  再交给主题分析和手机合成。标题 slogans 由外部传入，所有 `slogan_index` 唯一且对应非空不同文案。

## 二、逐张段

> 每张一个小节。「意图」是全文档唯一不能从像素读出、须从 `app_desc` 推的一层
> ——它决定构图重心、标题容量和视觉叙事，不决定运行时截图或标题内容。

### 图 1 · <主视觉 / 展示图>
- 意图：（这张要让用户看懂这款 App 的什么；只指导构图与视觉叙事，不绑定运行时截图/slogan）
- 前景主体：
  - 观察 / 分档 / 落地 / 备注：
- sticker / 装饰：
  - 观察 / 分档 / 落地 / 备注：
- 标题区域与排版：
  - 观察 / 分档 / 落地（标题区域、行数、路线；`headline_center` 来自哪个 geom）/ 备注：
- 截图承载条件：
  - 观察 / 落地（手机框、裁切、留白、信息密度；不要求预设功能页面）/ 备注：
- 几何数字：
  - 落地：`layout_id: <...>`（或卡片簇 `centers/angles/card_w_frac/z_order`），数字附来源
- AI 产物落地方式：（见「三、编排硬规则」——图层贴回 or ai_image 打底）

### 图 2 · ...
（同上结构）

## 三、编排硬规则的自检结论

- **规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底**：本 spec 里 `ai_image` 只出现在
  「还没有需要保护的底图」那步吗？此后是否全走图层路线（`overlay_foreground` / `gen_cards`+
  `overlay_layer` / `gen_title(ai_artword)` / `place_phone(ai)` / `gen_theme_photos`）？
  - 结论：
- **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要**：每张的最终位置由谁定？
  - 位置由 PIL 定（`resolve_layout` frame / `gen_cards` 的 `centers`）→ 示意图只当长相参考。
  - 位置由 AI 定（`overlay_foreground`）→ 示意图须钉死位置/大小/角度/层叠 + prompt 压「严格保持版式不变」。
  - 结论：
- **规则三 · 转译完整性**：逐条说明固定关系如何保留、主题化槽位由谁提供且由哪个 JSON prompt 消费；
  用一个跨品类例子说明具体物件/材质/场景如何变化而布局与视觉节奏如何保留。
  - 结论：
- **规则四 · 首次成图就绪**：每个 P0/P1 是否有 JSON 消费 step、确定性定位或示意图/用户素材？运行时
  screenshot/slogan 是否只受视觉承载条件约束、没有被模板写死具体索引或语义？
  - 结论：

## 四、title 两条路的选定

- [默认] `gen_title(engine=ai_artword)`：AI 画整块透明艺术字 → PIL 按 `headline_center` 贴回，
  失败自动回退 `pil`。可选 `style_id` 见 HANDLERS.md §五，选一个填这里：__
- 仅当标题必须与装饰咬合：`title_decor_layer` + `overlay_foreground`（标题字形/落点不可控）。
- 纯本地：`gen_title(engine=pil)`，`text_style_id` 见 HANDLERS.md §五，选一个填这里：__
- 配对：本地画字 → 配 `decor_layer`（绝不让 AI 再写字）；AI 写字 → `title_decor_layer`。
- 本模板选：__，理由：__

## 结构预演 manifest（阶段 1b 另存 `01-layout-manifest.json`）

只放 P0/P1 的可见结构，供阶段 1.5 的通用 PIL 脚本绘制；不放 prompt、主题词、具体文案或 P2 细节。
每张图一项。坐标均为当前模板画布的像素；归一化区域用 `rect_norm: [x, y, w, h]`（范围 0..1）。

```json
{
  "template_id": "<id>",
  "scenes": [{
    "id": "tile-0",
    "canvas": {"w": 1290, "h": 2796},
    "elements": [
      {"id": "phone", "label": "Phone", "role": "P0", "kind": "frame", "rect": [99, 575, 1093, 2171], "z_order": 2},
      {"id": "title", "label": "Title", "role": "P1", "kind": "title_zone", "rect_norm": [0.08, 0.08, 0.84, 0.14], "z_order": 4},
      {"id": "decor", "label": "Decor region", "role": "P1", "kind": "ai_region", "rect_norm": [0.03, 0.35, 0.22, 0.30], "z_order": 5}
    ]
  }]
}
```

`rect` 为 `[x, y, width, height]`。`kind` 只用 `frame`、`title_zone`、`region`、`ai_region`、`card`、`group`；
复杂轮廓宁可用保守 bbox。所有 P0/P1 都必须各有一个元素；AI 定位元素必须用 `ai_region` 标记其允许范围。

## 五、订正记录（阶段 2.5 回写，初始留空）
