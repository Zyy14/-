# AI 艺术字标题 — 新增风格指南

面向：想给「AI 艺术字标题」再加一种视觉风格（如渐变气泡字、黑白波普字）的人。

## 一句话链路

新增一个风格 = **放一张参考图 + 在 `core/title_styles.json` 加一条**。
代码不用改：`load_style_library()` 自动读库，`/api/title_styles` 端点、前端风格下拉、
批量加权池（`valid_style_ids()`）都会自动带上新风格。

生成流程见 `core/title_gen.py`：反推主色 → 拼 prompt（可带参考图）→ Gemini 出绿底图 →
BFS 抠绿底 → 等比缩放居中到固定画布。任一环硬失败恒回退 PIL 标题（非 AI）。

## 步骤

### 1. 准备参考图

- 放到 `assets/title_refs/`，用**纯文件名**（如 `comic_pop_bw.png`）。带路径（`../`）会被拒。
- 底色随意：生成时模板会强制换成纯绿底再抠图。参考图只用来传达**字体/配色/描边/装饰**。
- 参考图通常只有主标题艺术字，**不含副标题**——所以副标题的排布模型会自由发挥，
  务必在 `prompt_fragment` 里明确（见下文「易忽略项」）。

### 2. 在 `core/title_styles.json` 的 `styles` 数组加一条

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 唯一英文 id，前端/接口/加权池都用它 |
| `label_cn` | 是 | 中文名，前端下拉显示 |
| `prompt_fragment` | 是 | 风格描述，见步骤 3（**最关键**） |
| `ref_image` | 建议 | 参考图纯文件名；配了它走「参考图主导」分支 |
| `main_words` | 可选 | 主标题取前几个词。单词艺术字填 `1`；缺省沿用 PIL 文字模板拆分 |
| `fill_frac` | 可选 | 艺术字占画布比例，见步骤 4；缺省 `0.82` |

改 `default` 字段可切换默认风格。

### 3. 写好 `prompt_fragment`（踩坑重灾区）

原则：**以示意图（参考图）为准**。配了 `ref_image` 时走 `base_ref` 模板，字体/配色/装饰
全照参考图，`prompt_fragment` 只是**补充说明**。但模型会漏掉参考图里「有、但不显眼」的
细节，必须在 fragment 里逐条点名。已经踩过的：

- **描边**：颜色 + 粗细。例：黑字要写「thick crisp WHITE outline stroke surrounds
  the black glyphs」。漏了就出纯色字、没边。
- **对齐方式**：副标题相对主标题的水平对齐。例：「subtitle horizontally center-aligned,
  its center exactly under the center of the headline」。漏了副标题会左右飘。
- **阴影 / echo shadow**：offset 投影、发光。
- **装饰元素**：burst star、halftone dots、brush-stroke banner、气泡尾巴等。
- **渐变**：方向（vertical / diagonal）、起止色。

一句话：**盯着参考图，把每一处视觉特征都写进 fragment，尤其描边和对齐**。

### 4. 调 `fill_frac` / `main_words`

- `fill_frac`：参考图墨迹很满 → 调大（如 0.87）；留白多 → 调小。控制贴回底图后的呼吸留白。
- `main_words`：单词艺术字（如波普字）填 `1`，双词填 `2`；缺省则沿用 PIL 文字模板的
  emphasis 拆分。

### 5. 验证

纯 JSON + 图片改动，无 Python 逻辑改动时：
- `.venv/bin/python -m pytest tests/test_title_gen.py -q` 保证没破坏拼接/抠图。
- **人工看实际出图**：字准不准、描边在不在、副标题居中没——prompt 是「约束」不是「保证」，
  短词乱序、漏描边仍可能偶发，兜底是回退 PIL。

## 几条硬规则（别踩）

1. **配了参考图 → 不注入运行时反推配色**。`base_ref` 分支刻意不填 `main_color` 等，
   因为那会覆盖参考图的固有配色，正是「效果与图不符」的根因。配色靠参考图 + fragment 描述。
   无参考图的风格才走 `base` 模板 + 动态反推配色。
2. **字里不能带绿色**。抠图靠纯绿底（#00B140）BFS，字用绿会被一起抠掉。fragment 里别让主色/
   描边用绿。
3. **调频率不在这里**。AI 艺术字 vs PIL 的出现比例由 `title_gen.py` 的
   `HEADLINE_MODE_WEIGHTED_POOL` 控制（当前池内只有 `ai_artword`，开关开时普通标题
   不参与随机），与单个风格无关。加风格只增加「抽中 AI 时的可选样式」。
4. **默认/兜底常量别乱动**。`_DEFAULT_STYLE`、`_FALLBACK_STYLES` 是风格库文件读不到时的
   内置兜底，正常加风格不用碰。
