# 多布局支持设计文档

日期：2026-06-11
状态：已批准，待实现

## 背景与目标

当前上架图生成是单一固定版式：一台手机 mockup 水平居中、靠上，文案压在手机上方，主题贴纸撒在手机周围，模特（可选）贴右下角。整张图用 PIL 分层合成，背景由 Gemini 生成。

「布局」当前不是一个可切换的概念，而是散落在 7 处的硬编码假设：

- `config.py` 的几何常量（`PHONE_TOP_FRAC`、`PHONE_HEIGHT_FRAC`、`APP_WIDTH_FRAC` 等）
- `_calc_app_frame`（手机位置计算）
- `_composite_app_layer`（手机渲染）
- `_paste_corner_model`（模特右下角）
- `_theme_sticker_slots`（贴纸锚点）
- `text_overlay.add_headline`（文案在手机上方）
- `build_background_prompt`（背景 prompt 假定中央手机）

**目标**：把布局抽象成一套可切换的策略系统，支持手机摆位变体、文案版式变体，以及未来完全不同的模板（双手机、无手机展示图等）。布局由用户**手动指定**。

## 范围

### 做

- 引入 `Layout` 策略抽象（协议 + 基类），每个布局是一个类
- 把现有版式逻辑等价重构为默认布局 `CenteredTopLayout`，行为像素级不变
- 新增 `PhoneBottomLayout`（手机靠下，文案占上方）验证简单继承路径
- `layout` 参数沿现有 `color_family` 透传链一路传到合成层
- 背景 prompt 跟随布局联动（`background_hint`）
- 背景缓存 key 加入 layout 维度
- 前端新增布局下拉选择器，选项由后端 `/api/layouts` 动态提供
- **本地背景上传**：背景来源可选「AI 生成」或「使用上传的背景图」，后者跳过 LLM 调用直接用本地图作为底图；支持每页背景与整项目背景，按页优先回落

### 不做（YAGNI）

- 声明式模板引擎（方案 C）
- 自动选择布局（已确定手动指定）
- 布局参数的可视化编辑器
- 双手机 / 无手机展示图等复杂模板的首批落地（`compose()` 逃生舱口保留在接口中，留待以后）

## 架构

### 新建包结构

```
core/layouts/
  __init__.py        # 对外导出 get_layout(id)、list_layouts()
  base.py            # Layout 协议 + BaseSingleColumn 默认实现
  centered_top.py    # 默认布局，重构自现有代码
  phone_bottom.py    # 手机靠下布局
  registry.py        # LAYOUTS 注册表 {id: class}
```

### Layout 接口

一个布局对象 = 一套版式决策。接口方法：

```python
class Layout:
    id: str
    label: str          # 前端下拉显示用，如 "居中靠上"

    # ① 手机框：给定画布尺寸 + 截图尺寸，返回 (x, y, w, h)
    def app_frame(self, canvas_size, app_size) -> tuple[int, int, int, int]: ...

    # ② 贴纸锚点：给定手机框 + 贴纸尺寸，返回 {slot_name: (x, y)}
    def sticker_slots(self, frame, sz) -> dict[str, tuple[int, int]]: ...

    # ③ 模特位置：给定画布 + 模特尺寸，返回贴在哪（None = 该布局不贴模特）
    def model_anchor(self, canvas_size, model_size) -> tuple[int, int] | None: ...

    # ④ 文案框：给定画布 + 手机框，返回标题往哪放
    def headline_box(self, canvas_size, frame) -> tuple[int, int, int, int]: ...

    # ⑤ 背景 prompt 提示：这套布局希望背景怎么画
    def background_hint(self) -> str: ...

    # ⑥ 完全自定义合成（默认返回 False，复杂模板才重写）
    def compose(self, ctx) -> bool: ...   # 返回 True 表示已接管，调度器跳过 ①~④
```

`BaseSingleColumn` 提供 ①~⑤ 的通用实现，子类按需覆盖坐标方法；`compose()` 默认返回 `False`。

### 调度器

`_finalize_composite` 改为：

1. 通过 `get_layout(layout_id)` 拿到布局对象
2. 先调用 `layout.compose(ctx)`——若返回 `True`，说明布局已整个接管渲染，调度器结束
3. 否则走默认流程，但每一步的坐标都向 layout 对象索取，而非读全局 `config` 常量或写死槽位：
   - `_composite_app_layer` 用 `layout.app_frame(...)`
   - `_paste_corner_model` 用 `layout.model_anchor(...)`；返回 `None` 则不贴模特
   - `_overlay_foreground_elements` 用 `layout.sticker_slots(...)`
   - `text_overlay.add_headline` 用 `layout.headline_box(...)`

### 等价重构（关键风险点）

第一步是一次**行为不变的重构**：把现有 `_calc_app_frame`、`_theme_sticker_slots`、`_paste_corner_model` 的坐标逻辑、`add_headline` 的位置逻辑，原样搬进 `CenteredTopLayout`。重构最大风险在此——必须保证默认布局输出与重构前像素级一致。

## 参数流动

复用现有 `color_family` 透传链，新增 `layout` 与 `background_source` 两个参数：

```
前端 (app.js)
  → POST /api/generate  {.., "layout": "centered_top", "background_source": "ai"}
  → api_generate 解析 + 存进 job
  → _run_job(.., layout=layout, background_source=bg_src)
  → generate_single(..., layout=layout, background_source=bg_src)
  → _finalize_composite(..., layout_id=layout)
  → get_layout(layout) 拿到对象，开始调度
```

- `/api/compare`、`/api/retry`（`_run_retry_job`）同样补 `layout`、`background_source` 透传
- retry 时从原 job 取回二者，保证重试图版式与背景来源与原批一致
- 默认值 `layout="centered_top"`、`background_source="ai"`，老调用不传也不会坏

## 背景来源（Background Source）

背景底图有两个来源，由 `background_source` 参数（`"ai"` | `"upload"`）控制。这一步只决定「那张底图从哪来」，产出的背景图喂给 `_finalize_composite` 的后续流程（手机、贴纸、模特、文案合成）完全一致。**背景来源与多布局正交**，互不干扰。

`generate_single` 在生成背景处分叉：

```
背景从哪来？
├─ "ai"     → 走现有 LLM 生成（默认，不变）
└─ "upload" → 直接读本地上传的背景图，跳过整个 LLM 调用与 AI 缓存
```

### 本地背景的存储与粒度

复用现有上传机制，背景图存进项目目录，与 `src_N` 同级：

```
uploads/<project_id>/
  src_1.png ... src_4.png      ← 现有截图
  bg_1.png ... bg_4.png        ← 新增：每页可选的本地背景
  bg_global.png                ← 新增：整个项目共用的背景
```

**按页优先回落**（三级）：

1. 该页有 `bg_N` → 用 `bg_N`
2. 否则有 `bg_global` → 用 `bg_global`
3. 否则 → 回落 AI 生成（并在前端提示该页将用 AI）

`/api/upload` 表单新增 `bg_1..4`、`bg_global` 字段，保存逻辑与现有 `src_N` 一致；`meta.json` 记录每页背景文件名。

**上传入口与时机（方案 B）**：背景图上传入口放在**生成面板**，但走持久化路径而非随生成请求走：

1. 用户在生成面板点「上传背景」选图 → 异步 POST `/api/upload`（带 `project_id`）存进项目目录
2. 上传成功后「背景来源」开关可切到「使用上传背景」
3. 点「生成」时，`/api/generate` 仍是**纯 JSON**，只带 `background_source` 开关，不带文件

这样体感上是在生成面板选图，但底层背景图是持久化的：retry、重复生成都能复用同一张，`/api/generate` 不必改成 multipart。

### 边界

- **尺寸**：本地背景若非 1080×1920，沿用 `_normalize_canvas` 缩放（比例不符会拉伸，前端提示推荐尺寸）。
- **缓存**：本地背景跳过 `get_bg_cache`，不参与 AI 背景缓存。
- **背景与布局的配合**：本地背景的留白由用户自己控制，因此 `layout.background_hint()` 对本地背景**不生效**（那是注入 AI prompt 的）。文档需写明，避免「换布局背景没变」的困惑。
- **replace 模式**：本地背景与「AI 替换截图里的人」是两件正交的事，互不影响。

## 背景 prompt 联动（仅 AI 来源）

当 `background_source == "ai"` 时，`build_background_prompt` 接收 `layout.background_hint()`，把「手机预计在哪、哪片区域留给文案/模特」注入 prompt，使 AI 背景与 PIL 固定层版式预期对齐。

- `centered_top` → "central phone mockup, decorations around the center"（现状不变）
- `phone_bottom` → 手机预计在下半部、上方留给大文案块，装饰避让上方文案区

否则 AI 在中央留白、固定层却把手机挪走，会撞车。`background_source == "upload"` 时此联动不参与。

## 缓存

`get_bg_cache` 当前 key 为 `(product_id, batch_stamp, variant, tag)`，**不含 layout**。不同布局需要不同背景（留白位置不同），key 必须加入 `layout`，否则会命中错误布局的缓存背景导致错位。

## 前端

- 新增 `GET /api/layouts`，返回 `[{id, label}]`（由注册表生成）
- 前端布局下拉动态渲染该列表，以后加布局无需改前端
- 生成面板新增「背景来源」开关：AI 生成（默认）/ 使用上传的背景
- 生成面板新增「上传背景」入口：选图后异步 POST `/api/upload`（带 `project_id`）持久化进项目目录，成功后开关方可切到「使用上传背景」
- 选「使用上传背景」时，若某页缺 `bg_N` 且无 `bg_global`，前端提示该页将回落 AI
- `/api/upload` 表单新增 `bg_1..4`、`bg_global` 字段，存储逻辑复用现有 `src_N` 写法
- `app.js` 两处提交（`/api/generate`、`/api/compare`）仍为纯 JSON，各带上 `layout: selectedLayout()`、`background_source: selectedBgSource()`，不带文件
- 选择器样式参照现有 `color_family` 选择器

## 首批落地的布局

1. **`centered_top`**（默认）— 现状等价重构，`BaseSingleColumn` 子类，行为像素级不变
2. **`phone_bottom`** — 手机靠下、文案占上方大块，纯覆盖坐标方法，验证简单继承路径

`compose()` 逃生舱口保留在接口中但首批不落地复杂模板——等真要做双手机之类时再用。

## 验证

- **回归**：用现有产品跑 `centered_top`，与重构前输出比对，确认默认布局像素级未变（重构最大风险）
- **新布局**：跑若干张 `phone_bottom`，肉眼确认手机位置、文案、贴纸、模特都对且不出画布
- **链路**：确认 retry 单张图时 layout 跟随原批、缓存不串布局
- **本地背景**：上传 `bg_global` 跑一套，确认跳过 LLM 且固定层正常叠加；上传部分页 `bg_N`、留空其余页，确认按页优先 + 缺页回落 AI 的逻辑生效
```
