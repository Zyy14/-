# 风格化上架图 AI 管线 Demo（collage_poster）

验证「AI 生背景 → 确定性叠手机 → AI 图生图补装饰/画 slogan」这条新管线路的独立 demo。

- **独立可删**：整个 `demo/collage_poster/` 目录随时可删，删了不影响主工具。
- **单向依赖 core**：只 `import` `core/`、根 `config`，绝不修改它们；`core/` 对本 demo 零感知。

目录：`packs/`（风格 prompt 包 JSON）、`renderer.py`（步骤2 确定性叠手机薄封装）、
`pipeline.py`（固定步骤骨架：AI 生背景 → 确定性叠手机 → AI 图生图补装饰/画字）、
`ai_client.py`（AI 两步薄封装）、`server.py`（本地画廊服务器）、
`screenshots/`（手机屏截图）、`outputs/`（产物 + 当次 pack 快照）、`tests/`（只覆盖确定性部分）。

`screenshots/meetup_1.png` 目前是纯色占位图，确保确定性管线与单测不依赖真图即可跑；
可直接替换为真实竖屏（~9:19.5）App 截图。

## 启动本地画廊 demo

```bash
python demo/collage_poster/server.py
```

启动后浏览器打开 **http://127.0.0.1:5057**；同一局域网设备可通过运行机器的 IP 访问，例如
**http://192.168.11.11:5057**。顶部选风格 + 跑几张 → 「生成」（后台异步跑，
单张失败不阻塞其余），下方按跑批分组看画廊、点某张展开 bg→phone→final 三步中间产物，
失败的 run 显示红卡。

**安全约束（务必遵守）**：服务器绑定 `0.0.0.0` 以供可信局域网使用，但**无鉴权**。
**切勿做公网端口映射或暴露到公网**——无鉴权服务暴露公网等于把生成能力/额度拱手让人。

## Android 五图自动规划

工具流模板 `android-social-5` 面向 Android 五张上架图，要求输入五张截图，输出五张
`1242×2208` RGB PNG。用户只选择 Android 模板族；运行时 planner 会根据页面角色和置信度
自动安排 `gallery`、`profile`、`call`、`chat` 等页面，并从 `clean_showcase`、
`tilted_overflow`、`chat_focus`、`large_call` 四个受约束 profile 中选择布局。页面顺序和
角色不需要逐张手选，低置信度页面会回落到通用 showcase 并写入 warning。

每个 collage variant 的 `meta.json` 都保存 `platform`、`canvas`、`page_plan`、
`people_policy` 和 `template_sha256`；`template.json` 保存有效模板与
`runtime_page_plan`，因此重跑会复用同一计划和 seed，而不会静默换位。

## 新增风格只加数据（可扩展性验证）

新增一种风格 **只需在 `packs/` 加一个 JSON**（与 `meetup.json` 同 schema、只换值），
`pipeline.py` / `renderer.py` / `ai_client.py` **零改动**，前端下拉从 `/packs`（扫 `packs/*.json`）
自动列出。`packs/dating.json`（Dating 粉渐变）即此验证载体。

## 新增模板前先读 handler 说明

新管线路（engine + handlers）里，一张图 = 一条模板（`templates/*.json`）的一串 step，
每个 step 按 `type` 落到一个内置 handler。**写新模板 = 只组合这些 handler、不改 Python。**
所有内置 handler 的 inputs / params / 产物契约与组合套路见
**[`handlers/HANDLERS.md`](handlers/HANDLERS.md)**，动手前先读它。

## 机模周边的小型摄影情境图

这类情境图采用“**公共 handler 能力 + 模板级编排 + 运行时语义**”，不是一组供所有 App 复用的固定图片：

- 公共能力：`build_prompt(template:"semantic_foreground")` 根据运行时截图描述生成内容，`gen_layer`
  抠绿得到透明层，`overlay_layer` 确定性贴回画布；不需要为每个模板新增 handler。
- 模板级约束：每个模板自行决定情境图的数量、大小、左右节奏、标题禁区和手机禁区，并在
  `references/<template-id>/` 保存单格线框 guide。不同模板不应共享一套固定位置。
- 运行时内容：真实 screenshot 作为 `gen_layer` 参考，只用于理解当前页面支持的功能和适合的现实场景；
  prompt 不写死某个 App、页面索引、固定安全符号或参考图中的具体物件。

推荐链路：

```text
原始 screenshot + 屏内 local model → replace_screen_photo
                             ↓
换人后的 screenshot + 单格线框 guide + 情境 local models
                             ↓
build_prompt(semantic_foreground) → gen_layer(tile scope)
                             ↓
place_phone → overlay 透明摄影情境层 → gen_title
```

默认所有截图都应先走 `pick_person → replace_screen_photo`，再把换人后的截图交给主题分析、机模和情境生成；
四张截图必须绑定不同模特（同一 `distinct_group`、不同 `index`），不能用同一个人填满整套图。标题 slogans
必须从外部传入的 `slogans` 读取，各标题槽位使用不同 index，不得写死文案或回退单一 `slogan`。
情境层贴在手机上方，以浅层边缘重叠把照片和机模连接起来；标题最后合成。由于情境层位于手机上方，
必须用 guide 和质量门禁止覆盖中央 UI、可读屏幕内容和标题区，不能再依赖手机后贴来兜底。

编排规则：

- 一格通常使用 1–2 个分离的小型摄影窗口；手机必须继续是最大、最清晰的主体。
- guide 使用完整单格尺寸 `[canvas.w, canvas.h]`，只画线框，不填充手机、标题或目标区域，避免模型复制色块。
- 目标框放在手机左右外缘并允许少量与手机 bbox 相交，形成覆盖机模边缘的前景层次；不要把目标放到屏幕中心。
- 需要人物情境时，每个窗口分别输入一个 `pick_person` 本地模特；所有窗口使用同一 `distinct_group` 和不同
  `index`，确保一次生成内人物不重复。屏内换图的模特也应加入同一组，避免屏内外撞人。
- prompt 要求 `photographic contextual cutouts / editorial mini-scenes / photo windows`，同时排除 UI 卡片、
  大面板、图标、徽章、抽象符号、3D clip-art、手机、文字和完整海报背景。
- 同一格需要多张照片时，优先采用 `warm-editorial-style` 的 `gen_cards` 编排：AI 只生成彼此分离、可切分的
  带框摄影对象，`card_w_fracs`、`centers`、`angles`、`z_order` 和 `shadow` 由模板/PIL 确定。每个对象使用
  不同模特时，prompt 必须按 refs 输入顺序明确“卡 1 对应模特 1、卡 2 对应模特 2”，质量门同时检查身份映射
  和人物不重复。
- 情境图默认采用完整圆角照片卡：照片外有清晰白色边框，投影由 `post_shadow` 或 `gen_cards.shadow`
  确定性生成，不让 AI 把阴影烘焙进照片。材质层次可参考 `pink-journal` 图 2 左侧小图，但不复制其内容、
  颜色或位置；蓝色模板宜使用冷蓝灰阴影。
- 不照搬参考图的内容或拓扑。参考图只提供密度、节奏和层级方向，具体情境由当前 runtime screenshot 决定。
- 每个非确定性 `gen_layer` 必须配置 `quality_gate`，至少检查手机禁区、小图数量与尺寸、摄影性、透明外部；
  人物情境额外检查本地模特身份保持和跨情境人物去重；将遮挡 UI、人物重复、生成大面板、符号化结果、
  数量不符和内容无关列为硬失败。

`blue-security-suite` 的图 3–5 是这一范式的实例：沿用 `warm-editorial-style` 的 `gen_cards` 数据流，每格用
自己的换人后 screenshot 和单格 guide 生成两张边缘小图，每个小图绑定一个不同的本地模特，再以
“背景 → 换人后的真实手机 → 情境层 → 标题”的顺序合成。
它证明的是可复用编排方式，不是可复用的固定题材。

## phone 段：两种叠手机模式（composite / ai）

pack 的 `phone` 段通过 `mode` 字段在两条叠手机路间分派，**缺省 `composite`**——
老 pack（meetup 等）不写 `mode`，行为零漂移。

### `mode: "composite"`（默认）

现有 PIL 确定性贴图，把 `screenshot` 贴进内置机身/辉光模板。字段：

- `screenshot`：手机屏内容截图路径（相对 demo 根）。
- `anchor`：`"bottom"` 则手机底边对齐到 `(top_frac+height_frac)*画布高`，否则 `top_frac` 作顶边。
- `tilt`：倾斜角（CSS 顺时针为正）。
- `top_frac` / `height_frac`：手机屏区顶边、屏区高各占画布高的比例。

### `mode: "ai"`

先用 `ai_client.phone_screen_replace(mockup, screenshot)` 把 `screenshot` AI 贴进
`mockup` 手机屏（得到透明底手机图），再 `compose_ai_phone` 按几何叠到背景。字段：

- `mockup`：手机 mockup 图路径（相对 demo 根）。**须为透明底 RGBA**——机身外与屏幕外
  区域透明，合成时才能只叠出手机、四周留背景。缺失即抛清晰错误（画廊显示红卡）。
- `screenshot`：要贴进 mockup 屏幕的 App 截图路径（与 composite 同义，此处作屏内容）。
- `scale`：手机宽占画布宽的比例（默认 0.85）；高按 mockup 原图宽高比等比推回，不变形。
- `anchor`：默认 `"bottom-left"`。含 `"right"` → 右边缘出界、否则左边缘出界；
  含 `"top"` → 顶边出界、否则底边出界。
- `overflow_x` / `overflow_y`：出界比例（默认各 0.15，合计约 1/3 露在画布外）——
  左下锚定时约 2/3 手机落在画布内、右上大片留白。
- `rotate`：平躺旋转角（默认 0，CSS 顺时针为正），绕缩放框中心旋转、出界由画布裁切。

`packs/dating.json` 即 `mode: "ai"` 的验证载体（左下平躺、约 2/3 露出，
mockup 用 `phones/iphone_flat.png`）。

## 验证记录（跑完后人眼填写）

### A. 几分像（成品与设计意图的贴合度，10 分制）

| pack | 打分（/10） | 备注 |
| --- | --- | --- |
| meetup |  |  |
| dating |  |  |

### B. meetup vs dating 并排差异（是否明显是两种风格）

| 维度 | meetup | dating | 明显不同？ |
| --- | --- | --- | --- |
| 背景色调 |  |  |  |
| slogan 字风 |  |  |  |
| 装饰元素 |  |  |  |

### C. 同 pack 连跑 4 张（可控性观察，以 dating 为例）

| 观察项 | 结果 |
| --- | --- |
| slogan 崩坏率（拼写错/乱码 张数 / 4） |  |
| 手机被重绘率（手机或屏幕被 AI 改动 张数 / 4） |  |
| 步骤2 `底图_phone.png` 4 张逐像素一致？（应为「是」） |  |
