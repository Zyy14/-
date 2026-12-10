# 美女 Logo 产品文档参考 + 提示词优化 设计文档

**日期**：2026-07-17
**范围**：LOGO 生成工作流（`logo_workflow.py` + `feishu_sync2.py` + `logo_workflow/{theme}/prompt_library.json`）

## 背景与目标

当前美女类型 Logo 主要基于通用参考词库生成，主题表达与产品内容匹配度有优化空间。本次改动：

1. **新增产品文档参考**：飞书新表新增一列存产品文档链接（飞书云文档 / 知识库 wiki）。仅当生成 **美女（beauty）** 主题、且该行填了产品文档时，读取文档正文 → LLM 提炼主题摘要 → 注入生图 prompt，让美女 logo 的道具 / 氛围 / 背景色贴合产品主题。未填文档则按通用标准生成。
2. **优化提示词**：把用户提供的新版提示词模板（美女 / 水果 / 文字 / 卡通）翻译成英文，写入各主题 `prompt_library.json`，与现有词条共存；新增的 24 个推荐背景色接入各主题背景色变体维度轮换。

## 决策汇总

| 项 | 决定 | 依据 |
|---|---|---|
| 产品文档来源 | 飞书新表新增一列，存**文本 URL**（飞书文档链接） | 用户确认 |
| URL 类型 | 飞书**云文档 docx** 或**知识库 wiki** | 用户确认 |
| 文档→prompt | 读飞书文档正文 → **LLM 提炼主题摘要**（非原文直拼） | 用户确认 |
| 生成模式 | 统一 **direct** 模式，摘要作为追加约束注入 | 用户确认 |
| 适用范围 | **仅 beauty 主题**读文档；无文档回退通用生成 | 需求1 + 用户确认 |
| 新提示词落地 | 翻译成**英文**写入 `prompt_library.json`，与现有词条**共存** | 用户确认 |
| 带参考图的 #5 模板 | 本次**不做**（img2img 路径，后续单独处理） | 用户确认 |
| 24 背景色 | 作为 combo **变体维度**轮换 | 用户确认 |

## 非目标（本次不做）

- 美女 2.1#5、文字 2.3#5 等「必须提供参考图」的 img2img 模板。
- 让 fruit / word / cartoon 主题读取产品文档（需求1 明确只有美女读文档；这些主题的「贴合主题版」模板中的主题道具本次用通用默认 / 随机变体承载）。
- PDF / 图片等非飞书文档类型的 URL 解析。

---

## Part A：产品文档字段 + 主题提炼

### A1. 飞书新表新增列（`feishu_sync2.py`）

现有列固定为 A–H（`_TOTAL_COLS = 8`）。在 H 之后新增 **I 列「产品文档」**，避免打乱现有列索引：

- 新增常量 `COL_PRODUCT_DOC = 8`
- `_TOTAL_COLS`：8 → 9
- `read_all_rows()` 读取范围：`A1:H1000` → `A1:I1000`；返回字典新增 `product_doc` 字段（`row[COL_PRODUCT_DOC]`）
- `get_pending_app_rows()` 的 valid 项新增 `product_doc`（值取该行 I 列，去空白；空则为 `""`）
- 回填函数 `fill_logo_row` / `append_logo_row` **不写 I 列**（人工填写列，回填不覆盖）

> 注：`product_doc` 对所有主题都读进来，但只有 beauty 主题在生成时使用（见 A3）。其他主题即使填了也忽略。

### A2. 飞书文档读取（`feishu_sync2.py`）

新增函数，复用现有 `_get_token()` / `_headers()`：

```python
def read_doc_content(url: str) -> str | None:
    """读取飞书文档正文纯文本。支持云文档 docx 与知识库 wiki 两种链接。
    解析失败 / 无权限 / URL 为空 → 返回 None（调用方回退通用生成）。
    """
```

处理逻辑：

1. URL 为空 → `None`
2. 解析 URL 判断类型：
   - 含 `/docx/{doc_id}` → 云文档：`GET /open-apis/docx/v1/documents/{doc_id}/raw_content`，取 `data.content`
   - 含 `/wiki/{node_token}` → 知识库：先 `GET /open-apis/wiki/v2/spaces/get_node?token={node_token}` 拿 `obj_token` + `obj_type`；若 `obj_type == "docx"` → 用 `obj_token` 走上面的 docx raw_content 接口
3. 任一步 HTTP 非 0 / 异常 / 无法识别 URL → 打印告警并返回 `None`

**前置依赖（用户侧配置，spec 记录）**：飞书开放平台给应用授予文档读取权限：
- `docx:document:readonly`（云文档正文）
- `wiki:wiki:readonly`（知识库节点）

无权限时接口返回错误码，`read_doc_content` 返回 `None`，生成安全回退到通用美女 logo。

### A3. 主题提炼 + 注入 direct 流程（`logo_workflow.py`）

**A3.1 新增提炼函数**

```python
def _summarize_product_doc(url: str, _cache: dict) -> str | None:
    """读飞书文档正文 → LLM 提炼英文主题摘要。session 内按 URL 缓存。
    文档为空 / 读取失败 / LLM 失败 → None。
    """
```

- URL 为空 / 已缓存 → 直接返回缓存值
- 调 `feishu_sync2.read_doc_content(url)` 拿正文；`None` → 缓存 `None` 并返回
- 用 `_call_llm_text` 提炼，提示词要求输出**一行结构化英文摘要**，含：产品主题关键词、建议的美女手持/环绕道具（对应模板"抱着植物/笔记本/化妆品"）、氛围/背景色倾向。示例输出：
  `theme: plant care app; suggested prop: potted plant she is holding; mood: fresh green gradient background`
- 结果写入缓存并返回

> 缓存容器：在 `cmd_generate` 内建一个 `dict`，逐 meta 传入，避免同一 session 多行同 URL 重复请求。

**A3.2 组装 meta 时提炼（`cmd_generate` beauty 分支）**

在 beauty 的 `assignments` 组装循环（当前 `logo_workflow.py:2411` 附近）里，当 `theme == "beauty"` 且该 `name_row` 带非空 `product_doc` 时，调 `_summarize_product_doc` 得到摘要存入 `meta["product_theme"]`。

> `name_rows` 目前只带 `row_num` / `app_name`（`cmd_batch` 在 `logo_workflow.py:2727` 构造）。需让 `cmd_batch` 把 `product_doc` 一并放进 `name_rows`，并在 `cmd_generate` 的 `if name_rows:` 分配段（当前 `logo_workflow.py:2420`）把 `product_doc` 透传到 meta。

**A3.3 注入 prompt（direct 循环 beauty 段）**

在 direct 循环的 beauty 分支（当前 `logo_workflow.py:2469` 与 `2523` 两处 beauty 处理点）：
- 若 `meta.get("product_theme")` 非空，追加一段约束句，指示模型把提炼出的主题道具 / 背景色倾向融入画面（对应模板"蓝色部分按产品文档修改"）。
- 无 `product_theme` → 不追加，走现有通用逻辑（背景色 / 发型 / 道具由变体矩阵随机）。

注入位置：拼进 beauty 的 `neg` 约束段之后、`suffix` 之前，保证摘要作为强约束但不覆盖 app_name 文字注入。

---

## Part B：section 2 新提示词落地

### B1. 机制：模板去骨 + 现有管线承载多样性

**采用「模板去骨」方案（四主题统一，不加 per-theme 特判）。**

现有 direct 模式一张图的最终 prompt 是四段拼接（`cmd_generate` direct 循环，`logo_workflow.py:2458` 起）：

```
最终 prompt = base_prompt + combo_clause + neg + suffix
```

- `base_prompt`：从 `prompt_library.json` 采样的参考描述，定「画什么」大方向。
- `combo_clause`：从变体矩阵随机采样一组维度（发型/背景色/姿势/光效…），`_build_direct_combo_clause`（`logo_workflow.py:1169`）拼成强制约束句 —— **多样性来源**。
- `neg` / `suffix`：内容安全约束 + app_name 文字注入。

**核心问题**：用户给的模板是「完整成品 prompt」，里面写死了背景色、发型、姿势等**可变维度**。若原样作为 base_prompt，会与后续 combo_clause 注入的同类维度**打架**（模板说蓝紫背景，combo 采样到暗夜酒红 → 模型收到矛盾指令）。

**解法（去骨）**：把模板拆成两类，只把**骨架**写进词库：

- **去骨（删除，交给 combo 矩阵轮换）**：凡是矩阵已有对应维度的具体值 —— 背景色、发型、姿势/手势、取景、配色。这些留在模板里只会和 combo 冲突。
- **保留（写进 base_prompt）**：矩阵覆盖不到的模板独特骨架 —— 画种（剪影/3D/卡通拟人）、构图（居中仰视、上半身）、独有效果（外轮廓发光线、凹凸有致、底部 3D 渐变圆润艺术字）、道具框架、氛围基调。

去骨后可变维度的正向控制权回归矩阵，与现有「正向指令从 combo/矩阵源头改」的原则一致，四主题共用同一条拼装管线，无需为新模板加分支。

**占位符**：

- `{APP_NAME}`：走现有 app_name 注入（模板里的 "XXX"），由 direct 循环 app_name suffix / `_build_app_name_instruction`（`logo_workflow.py:1245`）处理。写入词库时用现有样例品牌名占位，由 `_replace_sample_brand_name`（`logo_workflow.py:241`）替换。
- 背景色：由 24 色变体维度（B3）轮换承载，模板正文不写死。
- beauty 贴合版的主题道具：由 Part A 的 `product_theme` 摘要填充；无摘要时由变体维度 / 通用默认承载。

### B1.1 逐条模板去骨拆解

各主题矩阵已覆盖维度（去骨对照）：

- **beauty**：pose_type / hair_style / color_scheme / lighting_mood / background_type / accessory / framing / text_style（anime 另有 outfit_style / face_angle / art_treatment）
- **cartoon**：shape / color_temp / main_color / expression / background / decoration
- **fruit**：fruit_type / presentation / color_palette / surface_detail / lighting_style / background_treatment
- **word**：letter_style / letter_treatment / color_fill / effect_style / composition / background_style

| 模板 | 保留（骨架 → base_prompt） | 去骨（→ combo 轮换） |
|---|---|---|
| beauty 2.1#3 剪影万能版 | 1:1 欧美大波浪美女凹凸有致渐变上半身剪影、正面仰视、轮廓外缘荧光发光、打招呼手势、背景闪亮点缀元素、底部对比色 3D 圆润渐变艺术字 `{APP_NAME}` | 背景蓝紫渐变→color_scheme/background_type；大波浪→hair_style；打招呼→pose_type |
| beauty 2.1#4 贴合主题版 | 1:1 欧美长发美女凹凸有致发光剪影、正面、抱着 `{道具}`、打招呼、背景闪亮星点发光元素、底部对比色 3D 圆润渐变艺术字 `{APP_NAME}` | 粉红霓虹夜店色→color_scheme/background_type；长发→hair_style；打招呼→pose_type；`{道具}`←产品文档 product_theme |
| fruit 2.2#1 水蜜桃 3D 版 | 3D 风单个水果居中略前倾、圆润饱满几何化、光滑渐变材质无纹理、柔和高光+立体、简化几何叶、中心微弱发光暖色氛围、微闪装饰、底部对比色 3D 圆润渐变艺术字 `{APP_NAME}`、负面词（真实/摄影/绒毛/纹理/水滴/噪点） | 水蜜桃→fruit_type；粉色渐变背景→background_treatment/color_palette；居中→presentation |
| word 2.3#1 相册点缀版 | 1:1 3D 变形创意字体 `{APP_NAME}`、白色荧光线条感、圆润有创意、字体末尾右上角图片相册元素点缀、亮晶晶细闪氛围、居中协调 | 紫粉亮色渐变背景→background_style/color_fill；圆润→letter_style |
| word 2.3#2 赛博朋克暗色版 | 1:1 3D 变形创意字体 `{APP_NAME}`、白色荧光线条感、锋利有创意、字体末尾右上角 3D 星星/氛围小元素、星空细闪、居中协调 | 暗色+赛博朋克紫渐变背景→background_style/color_fill；锋利→letter_style |
| word 2.3#3 气球膨胀版 | 1:1 3D 膨胀气球风字体 `{APP_NAME}`、字体末尾上方气泡内含相册 3D icon、气泡旁氛围元素、圆润有创意、居中协调、发光圆点闪亮点缀 | 鲜艳粉紫渐变背景→background_style/color_fill；圆润→letter_style |
| word 2.3#4 奶油卡通版 | 3D 圆润手写体 `{APP_NAME}`、粗描边、立体软胶质感、奶油高光、深色外描边、Q 版活泼治愈系、居中高清无变形、点缀对话气泡/星星等可爱元素 | 蓝紫渐变背景+浅黄到金字色→background_style/color_fill；手写圆润→letter_style |
| cartoon 2.4#1 拟人本子版 | 拟人化本子卡通形象打招呼、3D 风、无任何文字、周围氛围点缀不太素 | 黄色本子→主体（base 定）；粉色渐变背景→background/color_temp/main_color；打招呼→expression |
| cartoon 2.4#2 糖果袋 IP 版 | IP 形象+旁侧装饰素材、大眼高光很萌、露小牙、轻 3D 卡通、白色微光闪亮点缀 | 糖果袋→主体（base 定）；粉色渐变背景→background/color_temp；表情→expression；装饰→decoration |
| cartoon 2.4#3 动植物拟人版 | 动植物拟人 IP、旁侧 'Hi' 气泡 3D 素材+氛围元素、大眼高光很萌、轻 3D 卡通、底部对比色 3D 圆润渐变艺术字 `{APP_NAME}` | 紫色魅惑渐变背景→background/color_temp；表情→expression；装饰→decoration |

> 上表为去骨方向的拆解，实际写入词库时逐条翻成英文；每条会在实现阶段列出「英文 base_prompt 成品」供 review。beauty 2.1#4 的 `{道具}` 是唯一需产品文档填充的占位（其他主题道具由 base 骨架固定或矩阵承载，不读文档）。

### B2. 模板映射（本次纳入，排除带参考图的 #5）

| 主题 | 用户模板 | 落地类别（`prompt_library.json` categories） |
|---|---|---|
| beauty | 2.1#3 万能剪影版 | `silhouette_minimal` |
| beauty | 2.1#4 贴合主题版（抱零食/植物/笔记本…） | `illustrated_character` |
| fruit | 2.2#1 水蜜桃 3D 版 | 对应暗示/潮酷类别（按模板调性归入 `glossy_cleft` 等现有类别） |
| word | 2.3#1 图片相册点缀版 | `playful_rounded` |
| word | 2.3#2 赛博朋克暗色版 | `geometric_modern`（`_WORD_CATEGORY_DESCS` 已有此键，仅需在 prompt_library 补该类别条目） |
| word | 2.3#3 气球膨胀版 | `playful_rounded` |
| word | 2.3#4 奶油卡通版 | `playful_rounded` |
| cartoon | 2.4#1 拟人本子打招呼版 | `anthropomorphic_object` |
| cartoon | 2.4#2 糖果袋 IP 版 | `single_character_animal` / `anthropomorphic_object` |
| cartoon | 2.4#3 动植物拟人 + Hi 气泡版 | `single_character_animal` |

> word 现有 `prompt_library.json` 只有 `playful_rounded` 一个类别，但 `_WORD_CATEGORY_DESCS`（`logo_workflow.py:1043`）定义了 6 个类别。写入时对齐 `_WORD_CATEGORY_DESCS` 的类别键，缺失类别可新建。
>
> 每条模板按 B1.1 去骨后再写入（保留骨架、去掉与矩阵冲突的可变维度）。

### B3. 24 推荐背景色接入

把 24 个背景色翻译成英文，追加进各主题的背景色变体池：

- beauty：`_BEAUTY_COLOR_SCHEMES`（`logo_workflow.py:565`）+ `_BEAUTY_BACKGROUND_TYPES`（`logo_workflow.py:578`）
- fruit / word / cartoon：各自变体矩阵里的背景 / 配色维度（`_FRUIT_*` / `_WORD_VARIATION_MATRIX` 的 `background_style` / `_CARTOON_*`）

作为轮换项由 `_assign_combo`（`logo_workflow.py:1154`）随机采样，direct 模式经 `_build_direct_combo_clause`（`logo_workflow.py:1169`）注入。

---

## 数据流（beauty + 产品文档，端到端）

```
飞书新表行（B:app_name  C:主题=beauty  I:产品文档URL）
  ↓ cmd_batch → get_pending_app_rows()（带 product_doc）
  ↓ name_rows[{row_num, app_name, product_doc}]
cmd_generate（theme=beauty, mode=direct）
  ↓ 组装 meta：_summarize_product_doc(url)
  │    ↓ feishu.read_doc_content(url)  → 飞书 docx/wiki API → 正文
  │    ↓ _call_llm_text(提炼提示词)   → 英文主题摘要
  │    → meta["product_theme"]
  ↓ direct 循环 beauty 段
  │    base_prompt(新模板) + combo_clause(24色轮换) + neg + product_theme约束 + suffix
  ↓ 生图 → 回填 D 列图片
```

无 `product_doc` 时省略 `_summarize_product_doc`，`product_theme` 为空，走通用生成。

> **路径范围**：产品文档流程走 `/batch`（新表 `feishu_sync2`，有 I 列产品文档）。旧表路径 `cmd_generate --with-names`（`feishu_sync.get_pending_app_names()`，无产品文档列）不受影响、不读文档，保持现状。本次只在新表 batch 路径实现产品文档参考。

---

## 验证

- **feishu_sync2 列改动**：跑 `python feishu_sync2.py` 调试入口，确认 `read_all_rows()` 能读到 I 列、`get_pending_app_rows()` valid 项带 `product_doc`。
- **文档读取**：用一个真实飞书 docx / wiki 链接单测 `read_doc_content`，确认返回正文；无权限时返回 None 不报错。
- **提炼 + 注入**：跑一次 beauty 主题 `cmd_generate`（direct，含带产品文档的行 + 不带的行），检查生成 prompt 里：带文档的含主题约束句、不带的走通用；两者背景色来自新 24 色池。
- **回归**：跑 fruit / word / cartoon 各一次 direct 生成，确认新模板词条被采样、24 色轮换生效、现有词条仍可用、app_name 正确替换。
- 生成的临时 session 目录在验证后清理。

## 文档同步（改完后）

涉及模块职责 / 接口 / 数据结构变化，需同步：
- `docs/architecture.md`：feishu_sync2 列结构（新增 I 列）、beauty 产品文档数据流
- `docs/code-map.md`：新增 `read_doc_content` / `_summarize_product_doc` 及行号，beauty direct 注入点
- `docs/logo-workflow-guide.md`：产品文档字段填写说明 + 飞书权限前置依赖
