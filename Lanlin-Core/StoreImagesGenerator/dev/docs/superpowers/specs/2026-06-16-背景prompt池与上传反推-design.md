# 背景 Prompt 池 + 上传反推入池 设计文档

日期：2026-06-16
状态：设计待实现

## 背景与目标

当前 AI 背景底图的 prompt 由 `core/prompt_builder.build_background_prompt()` 拼出，其「可变描述」三段（配色 `theme_palette`、光效 `theme_backflow`、背景装饰 `theme_decorations`）全部来自 `_get_ai_theme()` 的 LLM 主题分析（或本地按 `product_id` / 关键词的硬编码兜底）。也就是说**背景长相强绑定产品主题**，用户无法自由选择背景风格，更无法沉淀一套可复用的背景描述库。

**目标**：把背景描述与主题彻底解耦，做成一个可下拉选择、可持续扩充的「背景 prompt 池」：

1. 背景 prompt 的「可变描述」不再来自主题分析，改为从池子里按所选条目取片段。
2. 整批生成页提供背景描述下拉（与 layout / text_style / model_spec 同构）。
3. 平台支持上传背景图，用多模态模型反推出描述片段，追加进池子（用户条目）。
4. 池子 = 内置条目（写在代码）+ 用户条目（本地 JSON 持久化），合并供下拉。

关键语义钉死：**上传的背景图是「风格样本」不是「成品」**——它只用于反推描述片段入池，下拉选中后仍由 AI 据片段重新生成背景，与既有的 `background_source=upload`（把上传图直接当背景成品贴底）是两条不同的链路，互不干扰。

## 范围

### 做

- 新建 `core/bg_prompt.py`：`BgPrompt` frozen dataclass + 内置 `_BUILTIN` 列表 + 用户 JSON 合并读取 + `get_/list_/add_` 查找写入（与 `core/text_style.py` 同构，多一层「内置 + 用户合并」）。
- 新建 `core/bg_prompt_infer.py`：`gemini-3.5-flash` 多模态喂背景图，强制 JSON schema 出 `{label, fragment}`，校验后调 `bg_prompt.add_user_bg_prompt` 入池。
- 改 `core/prompt_builder.build_background_prompt()`：去掉 `theme_palette/backflow/decorations` 三段对主题的依赖，新增 `bg_fragment` 入参，把所选片段塞进「可变描述」槽位；结构铁律（9:16、禁画 UI/文字、连续无缝、留给 PIL 贴手机）原样保留。
- 改 `core/orchestrator.generate_single()`：新增 `bg_prompt_id` 入参，解析为片段后下传；`_get_ai_theme` 调用保留但其产出只供 `theme_stickers`（贴纸仍按主题），不再喂背景 prompt。
- 改 `app.py`：新增 GET `/api/bg_prompts`（列池子）+ POST `/api/bg_prompts/infer`（上传图反推入池）；`generate / retry / recompose` 三处接线透传 `bg_prompt_id`；job 字典按现有约定记录该值（generate/retry 线用不带下划线的 `"bg_prompt"`，与 `"layout"`/`"text_style"` 一致）。
- 改 `static/app.js`：整批生成区加背景描述下拉（仿 `selectedLayout()` 一套）；新增上传反推的交互（上传 → 调 infer → 刷新下拉）。
- 改 `core/layers_store.py` 的 meta 快照：新增 `bg_prompt_id` 字段，供结果页 recompose 下拉回填初值。
- 测试：新建 `tests/test_bg_prompt.py`（池子合并/默认/原子写）；扩 `tests/test_recompose.py` 守护 `bg_prompt_id` 快照回填。

### 不做（YAGNI）

- 不做每页 override 级背景下拉（仅整批级；与本次确认一致）。
- 不删 `_get_ai_theme`：它继续供 `theme_stickers`，只摘掉三段背景描述的消费。
- 不动既有 `background_source=upload`（上传图直接当成品贴底）链路——那是独立功能。
- 不做池子条目的编辑 / 删除 / 排序 UI（仅「列出 + 上传新增」；后续按需再加）。
- 不把内置条目写进 JSON（内置入代码、用户入 JSON，两来源清晰分离）。

## 架构

### 数据流总览

```
整批生成：
  前端下拉选 bg_prompt_id ──► /api/generate ──► job["_bg_prompt"]
    └─► generate_single(bg_prompt_id=...)
          └─► bg_prompt.get_bg_fragment(id) ──► fragment
                └─► build_background_prompt(bg_fragment=fragment, ...)  # 结构铁律 + fragment
                      └─► gemini-3.1-flash-image 出背景底图
          └─► _get_ai_theme(...) ──► 仅取 theme_stickers 供 PIL 贴纸

上传反推入池：
  前端上传背景图 ──► /api/bg_prompts/infer
    └─► bg_prompt_infer.infer(image) ──► gemini-3.5-flash 出 {label, fragment}
          └─► bg_prompt.add_user_bg_prompt(label, fragment) ──► 追加 OUTPUT_DIR/bg_prompts.json
    └─► 返回新条目；前端刷新 /api/bg_prompts 下拉
```

### 新模块 core/bg_prompt.py

与 `core/text_style.py` 对称的纯数据抽象，只依赖标准库 + `config`（用其 `OUTPUT_DIR` 定位 JSON），不 import PIL / image_utils。

条目结构：

```python
@dataclass(frozen=True)
class BgPrompt:
    id: str            # 稳定标识；下拉 value、meta 快照都存它
    label: str         # 中文下拉显示名
    fragment: str      # 塞进背景 prompt「可变描述」槽位的英文片段
    source: str = "builtin"   # "builtin" | "user"，仅用于前端分组/标识
```

两个来源：

- **内置** `_BUILTIN: list[BgPrompt]`：几条与主题无关的通用背景描述。第一条即全局默认。初拟：
  - `clean_gradient`（默认）：「纯净渐变、无装饰」——平滑连续渐变，中心干净，无 3D 装饰元素。
  - `warm_pink`：暖粉到香槟金的柔光渐变 + 细碎星芒。
  - `cool_minimal`：冷调极简，低饱和蓝灰，studio 柔光。
  - `lux_gray`：高级灰 studio 背景，弱暖光晕。
  - （内置条目均不含手机/UI/文字描述，只描述底板色彩与光效氛围。）
- **用户**：上传反推产生，追加进 `config.OUTPUT_DIR / "bg_prompts.json"`，形如 `[{"id","label","fragment"}, ...]`（不含 `source`，读时统一补 `"user"`）。`outputs/` 已被 `.gitignore` 覆盖，与 `layers_store` 同盘。

公开 API：

```python
def list_bg_prompts() -> list[dict]
    # 内置 + 用户，顺序：内置在前、用户在后（按入池时间）。
    # 返回 [{"id","label","source"}, ...]（不含 fragment，下拉无需）。

def get_bg_fragment(bg_prompt_id: str | None) -> str
    # 按 id 取 fragment（先查内置再查用户）；None/空/未知 → _BUILTIN[0].fragment（默认）。

def add_user_bg_prompt(label: str, fragment: str) -> dict
    # 原子追加进 JSON（.tmp → replace，仿 layers_store.save_meta）。
    # 自动生成 id；返回新条目 {"id","label","source":"user"}。

def get_default_id() -> str
    # _BUILTIN[0].id，供前端/快照需要显式默认时取用。
```

实现要点：

- **id 生成**：内置用语义 id（`clean_gradient` 等）；用户条目用 `user_<YYYYMMDD_HHMMSS%f>`，天然唯一且不撞内置。
- **JSON 读取容错**：文件缺失 / 损坏 / 非 list → 视作空用户池（仅内置），不抛（仿 `layers_store.load_meta`）。
- **原子写**：`add_user_bg_prompt` 先读现有 list，append 后写 `.tmp` 再 `replace`，避免并发写坏文件。
- **校验**：`label` / `fragment` 去空白后非空才入池；`fragment` 截断到合理上限（如 800 字符）防超长。

### 新模块 core/bg_prompt_infer.py

只负责「背景图 → {label, fragment}」的反推，不碰池子存储（存储交给 `bg_prompt.add_user_bg_prompt`）。复用 `_get_ai_theme` 已验证的 `gemini-3.5-flash` + `response_mime_type="application/json"` + `response_schema` 模式，但喂的是图片。

```python
def infer_bg_prompt(image_path: str, client=None) -> dict
    # 喂背景图，出 {"label": str, "fragment": str}。
    # label：≤12 字中文风格名（如「暖粉星芒」）。
    # fragment：英文背景描述片段，风格与内置 fragment 一致——只描述底板色彩/光效/氛围，
    #           显式排除手机/UI/文字/人物（这些由结构铁律和 PIL 合成负责）。
    # 失败（拦截/无返回/JSON 解析失败）抛 RuntimeError，由 app.py 转 4xx/5xx。
```

Prompt 设计要点（写进模块常量）：

- 明确告诉模型：这是一张 App Store 背景底板样本，请描述其**配色、渐变方向、光效氛围、装饰元素风格**，输出可直接喂给图像生成模型的英文片段。
- 强制约束：**不要**在 fragment 里描述任何手机、UI、屏幕截图、文字、人物——只描述抽象背景。
- 输出 schema：`{label: STRING, fragment: STRING}`，`required` 两者。

### 改 core/prompt_builder.build_background_prompt()

签名变化：

```python
def build_background_prompt(
    product, page, variant=0, ref_mode="background_only",
    palette_index=0, force_corner_overlay=False,
    ai_theme=None,            # 保留入参以兼容调用点，但内部不再用其三段背景字段
    background_hint=None,
    bg_fragment: str | None = None,   # 新增：池子里选中的背景描述片段
) -> str:
```

内部改动：

- 原先 `if ai_theme: theme_palette/backflow/decorations = ai_theme[...]` 与 `else: 本地硬编码` 的整块分支**移除**对主题的依赖。
- 新增：`fragment = bg_fragment or get_bg_fragment(None)`（`get_bg_fragment(None)` 返回 `_BUILTIN[0].fragment`）。实际调用中 orchestrator 已解析好片段传入；这里对空入参回退默认片段，保证函数独立可用。
- 把 `fragment` 塞进「可变描述」槽位：原 `background_color_block` / `rule_2_backflow` / `rule_3_decorations` 三处合并/替换为由 `fragment` 驱动的描述段。具体：
  - `background_color_block`：保留 `BACKGROUND_COLOR_GUIDANCE` 公共前缀 + 「BATCH CONSISTENCY」一致性约束，中间的 `theme_palette` 换成 `fragment`。
  - `rule_2_backflow` / `rule_3_decorations`：不再各自取主题字段；统一由 `fragment` 覆盖其语义（fragment 本身已包含光效与装饰风格描述）。规则编号与结构文案保持，避免大改 prompt 骨架。
- **结构铁律完全不动**：9:16、CRITICAL 连续无缝、禁画 UI/手机/文字、`rule_1_band`（由 `background_hint` 来）、`rule_5_mist`（由 `force_corner_overlay` 来）、Output 收尾。
- `palette_index` / `BACKGROUND_PALETTES`：fragment 已自带配色，调色板不再主导描述。保留入参签名兼容，但 `palette` 在描述里降级为辅助（或仅用于 `palette_label` 记录）。实现时以 fragment 为主、palette 不再注入冲突的色彩指令。

> 注：`generator.py` 兼容导出层 re-export 了 `build_background_prompt`，新增**带默认值**的 `bg_fragment` 入参不破坏既有导入与外部调试脚本。

### 改 core/orchestrator.generate_single()

- 新增入参 `bg_prompt_id: str | None = None`（放在现有 `model_spec_id` 之后，保持位置参数向后兼容）。
- 在解析 layout/text_style/model_spec 附近，新增：
  ```python
  from .bg_prompt import get_bg_fragment
  bg_fragment = get_bg_fragment(bg_prompt_id)
  ```
- `build_background_prompt(...)` 调用加 `bg_fragment=bg_fragment`。
- `_get_ai_theme(...)` 调用**保留**，但其返回只用于 `theme_stickers`（贴纸链路）；不再把 `ai_theme` 当背景描述来源。`build_background_prompt` 调用点**继续传 `ai_theme=ai_theme`**（保持调用点最小改动），由 `build_background_prompt` 内部不再消费其背景三段来落实脱钩——避免删调用点引发的连锁改动。
- `input_meta` 与 `layers_store.save_meta` 的快照新增 `bg_prompt_id`，供结果页 recompose 下拉回填初值（与现有 `layout_id/text_style_id/model_spec_id` 并列）。

### 改 app.py

新增两个端点（仿 `/api/layouts` 一组）：

```python
@app.route("/api/bg_prompts")            # GET：列池子
def api_bg_prompts():
    from core.bg_prompt import list_bg_prompts
    return jsonify({"bg_prompts": list_bg_prompts()})

@app.route("/api/bg_prompts/infer", methods=["POST"])   # POST：上传图反推入池
def api_bg_prompts_infer():
    # 1. 接收上传文件（multipart，仿 /api/recompose/bg 的落盘方式）。
    # 2. 存到临时/uploads 路径。
    # 3. infer_bg_prompt(path) -> {label, fragment}。
    # 4. add_user_bg_prompt(label, fragment) -> 新条目。
    # 5. 返回 {"ok": True, "item": 新条目}；失败返回 {"ok": False, "error": ...} + 合适状态码。
```

接线透传（三处，仿 `text_style_id`）：

- `/api/generate`：`bg_prompt_id = (data.get("bg_prompt") or "").strip() or None`；存 job `"bg_prompt": bg_prompt_id`（不带下划线，与 `"layout"`/`"text_style"` 同约定）；`_run_job(... bg_prompt_id ...)`。
- `/api/retry`：同上。
- `/api/recompose`：payload 加 `"bg_prompt_id"`；recompose 走纯 PIL 不重生背景，故 `bg_prompt_id` 此处仅用于**快照一致性回填**，不触发 AI（recompose 默认复用已落盘的 `__bg.png`）。若用户在结果卡改背景描述并希望重生背景，属于 `/api/retry`（含 AI）范畴，不在 recompose 内。
- `_run_job` / `_generate_one` / `_batch_*` 的函数签名加 `bg_prompt_id` 透传到 `generate_single`。注意批量 `_run_job` 用**带下划线**的 job 键约定（如 `job.get("_text_style")`），故批量线若接入需存 `job["_bg_prompt"]` 并以 `job.get("_bg_prompt")` 读取——与 generate/retry 线的不带下划线键各自独立，不要混用。

> 批量导入页（`/api/batch_generate` 一线）：本次按整批级处理，批量页可沿用默认（不选即第一条内置），或后续补一个批量下拉；本设计不强制改批量页 UI。

### 改 static/app.js

整批生成区（仿 layout/text_style/model_spec 下拉）：

- 新增 `loadBgPrompts()`：`fetch('/api/bg_prompts')` → 填充下拉。
- 新增 `selectedBgPrompt()`：读下拉值。
- `/api/generate`、`/api/retry` 的 body 加 `bg_prompt: selectedBgPrompt()`。
- `window._BG_PROMPTS` 缓存，供结果卡 recompose 下拉 `optList` 回填（仿 `window._LAYOUTS`）。

上传反推交互：

- 背景描述下拉旁加「上传背景图入池」按钮 → 选图 → `POST /api/bg_prompts/infer`（multipart）。
- 成功后 toast 新条目 label，重新 `loadBgPrompts()` 刷新下拉并默认选中新条目。
- 失败提示 error。

### 改 core/layers_store.py

`save_meta` 写入的快照、`read_meta` 回填，均自然透传 `bg_prompt_id`（meta 是自由 dict，无需改 schema 函数；只需 orchestrator 写入时带上该键，结果卡读取时 `optList(window._BG_PROMPTS, m.bg_prompt_id)`）。`META_SCHEMA` 可保持不变（新增可选键，向后兼容：老快照缺 `bg_prompt_id` → 下拉回退默认）。

## 测试

### tests/test_bg_prompt.py（新增）

- `list_bg_prompts`：仅内置时 = `_BUILTIN`；第一条是默认。
- `get_bg_fragment`：已知 id 取对应片段；None / 空 / 未知 → `_BUILTIN[0].fragment`。
- `add_user_bg_prompt`：追加后 `list_bg_prompts` 含新条目且 `source="user"`；JSON 文件原子落盘；id 唯一不撞内置。
- JSON 容错：文件损坏 / 非 list → 退化为仅内置，不抛。
- 用 `tmp_path` + monkeypatch `config.OUTPUT_DIR`，避免污染真实 outputs。

### tests/test_recompose.py（扩充）

- 守护 `generate_single` 落盘的 meta 含 `bg_prompt_id`。
- 老快照（缺 `bg_prompt_id`）→ recompose 不报错、回填默认。

### 回归

- `tests/test_layouts.py` 几何 golden 不漂移（背景 prompt 改动不触及 PIL 文案带坐标）。
- `bg_prompt_infer` 走真实模型调用，单测中 mock client，仅校验 JSON 解析 / 校验 / 失败抛错路径。

## 关键约束与边界

- **样本 vs 成品**：上传反推（`/api/bg_prompts/infer`）只产生描述片段入池，永远走 AI 重生；与 `background_source=upload`（上传图直接贴底成品）是两条独立链路，端点、落盘、语义均不交叉。
- **主题脱钩但保贴纸**：`_get_ai_theme` 保留，只供 `theme_stickers`；背景描述不再读其三段。删任何一个会断贴纸链路，故只摘消费、不删函数。
- **向后兼容**：`build_background_prompt` / `generate_single` 新增入参均带默认值；老 meta 快照缺 `bg_prompt_id` 回退默认；`generator.py` 兼容导出不受影响。
- **默认零漂移**：不选背景描述 → `_BUILTIN[0]`（纯净渐变）。注意这与改造前「主题驱动配色」产出不同，属预期行为变化（背景与主题解耦的直接结果），非回归。
- **recompose 不重生背景**：结果卡改背景描述要重画背景属 AI 范畴，走 retry；recompose 仅纯 PIL 复用 `__bg.png`，`bg_prompt_id` 在 recompose 侧只做快照回填。

## 改动文件清单

| 文件 | 操作 |
|------|------|
| `core/bg_prompt.py` | 新增（池子数据模型 + 内置 + 用户 JSON 合并 + get/list/add） |
| `core/bg_prompt_infer.py` | 新增（gemini-3.5-flash 多模态反推 {label, fragment}） |
| `core/prompt_builder.py` | 改 `build_background_prompt`：摘主题三段、加 `bg_fragment` |
| `core/orchestrator.py` | 改 `generate_single`：加 `bg_prompt_id`、解析片段、瘦身 ai_theme 消费、meta 加键 |
| `app.py` | 新增 `/api/bg_prompts` + `/api/bg_prompts/infer`；三处接线透传 `bg_prompt_id` |
| `static/app.js` | 整批下拉 + 上传反推交互；`window._BG_PROMPTS` 缓存 + 结果卡回填 |
| `core/layers_store.py` | meta 快照透传 `bg_prompt_id`（无需改 schema 函数） |
| `tests/test_bg_prompt.py` | 新增 |
| `tests/test_recompose.py` | 扩充 `bg_prompt_id` 快照守护 |
| `docs/superpowers/specs/2026-06-16-背景prompt池与上传反推-design.md` | 新增（本文档） |

## 验证方式（实现后）

- `.venv/bin/python -m pytest tests/test_bg_prompt.py tests/test_recompose.py tests/test_layouts.py`：新测试全绿 + golden 不漂移。
- `.venv/bin/python -m pytest tests/`：全量回归通过。
- 手动：整批生成下拉切不同背景描述 → 产出背景明显不同且与主题无关；上传一张背景图 → 下拉出现新条目 → 选中生成 → 背景风格贴近样本。
