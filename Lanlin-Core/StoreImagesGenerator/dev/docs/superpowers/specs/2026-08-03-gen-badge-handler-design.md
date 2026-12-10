# gen_badge handler 设计文档

日期：2026-08-03
状态：已获批，待写实现计划

## 背景与目标

collage_poster 需要一类「徽章」上架图元素：两侧对称的麦穗/桂冠 + 中间的排名/信任型文案
（如 `No.1` + `Baking Journal`、`Trusted by 60K+` + `Bakers`）。文案分两大类：

- **类型1 排名/权威型（No.1 模型）**：类目领先 / 用户选择 / 体验领先 / 解决方案 / 创作者生态。
- **类型2 用户信任/规模型（Trusted by 模型）**：用户数 / 内容数 / 行为数 / 收藏 / 社区 / 全球 /
  时间沉淀 / 速度效率。

目标：新增一个自成一体的 handler `gen_badge`，产出一张**透明徽章层**（麦穗 + 文案），
由下游 `overlay_layer` 摆位。文案由 handler 内部一次 LLM 判断自主选型 + 生成，麦穗与文字
一起由出图模型画进绿幕层、抠绿转透明。

**本次交付范围只含 handler 本身**，不落地任何模板 JSON（模板由使用者后续自行编排）。

## 关键决策（来自 brainstorming）

1. **麦穗来源**：走 AI 生成，把固定素材作为参考图喂 AI（不走 PIL 程序化绘制）。
   素材已就位：`references/badge/wheat_laurel.png`（924×414，mode P，中心透明、两侧麦穗）。
2. **谁画文案**：AI 连文案一起画（麦穗 + 文字同层出图，抠绿整块贴回）。
3. **文案来源**：机器自动生成，且**收进 gen_badge handler 内部做**（不单开通用 LLM step，
   因为这不是通用逻辑）。
4. **产物形态**：产出透明徽章层（像 gen_layer），交下游 overlay_layer 摆位。
5. **类型选定**：LLM 自主选类型 + 方向（可选 params 提示）。

## 架构

新增 `handlers/gen_badge.py`，签名同其它 handler：`handle_gen_badge(ctx, inputs, params) -> Image`。
内部串两次 AI 调用：

### ① LLM 选类型 + 生成文案（`ctx.ai.analyze_images`）

- **喂入**：`ctx.shared.app_desc` + inputs 里的 App 截图（可选）。
- **response_schema**（gemini 风格）：
  ```json
  {
    "type": "OBJECT",
    "properties": {
      "badge_type": {"type": "STRING"},
      "main": {"type": "STRING"},
      "sub":  {"type": "STRING"}
    },
    "required": ["badge_type", "main", "sub"]
  }
  ```
  - `badge_type`：`"ranking"`（No.1 类）/ `"trust"`（Trusted by 类）
  - `main`：徽章主文案，如 `"No.1"` / `"Trusted by 60K+"`
  - `sub`：徽章副文案，如 `"Baking Journal"` / `"Bakers"`
- **prompt 常量**（钉在 gen_badge 内部）：内嵌完整公式库——两大类型、各方向、禁忌
  （避免 `World's No.1` / `Best App Ever` / 绝对全球第一，优先垂直类目），令 LLM 自主
  选型 + 填空，输出 main/sub 两段。

### ② 出图 + 抠绿（`ctx.ai.foreground_on_greenscreen`）

- **喂入**：麦穗参考图（inputs 里的 Image）+ handler 内部拼的出图 prompt。
- 抠绿 → 透明层 → 缩到 `params.out_size`（复用 gen_layer 的缩放范式：出图取最接近合法档、
  resize 到精确 out_size，不裁边）。
- 出图 prompt 结构：
  ```
  两侧对称画麦穗/桂冠（参照提供的参考图那对麦穗的形态与描边风格）；
  中间上方用大号衬线字写主文案「{main}」，下方用小号写副文案「{sub}」；
  [若有 theme dict] 麦穗与文字统一用主题强调色 {accent_color}，衬线字体风格；
  文字必须完整清晰、拼写准确、不被裁切；
  + 绿幕硬约束（前景以外纯绿，由 foreground_on_greenscreen 的绿幕链路保证）
  ```

### 职责边界

`gen_badge` 只管「徽章长什么样 + 多大」；「贴到底图哪」交下游 `overlay_layer` 的 anchor/offset。

## inputs / params 契约

**inputs**（引用上游 step 产物，按类型自动分，顺序无所谓）：
- **所有 `Image`** → 参考图 refs，依序喂 AI。典型是麦穗参考素材（`load_asset` 读进来），
  可选再加 App 截图供 LLM 分析主题。
- **可选一个 `dict`** → `analyze_theme` 产出的主题 dict，用于把 `accent_color` / 字体风格
  喂进出图 prompt（徽章配色跟随主题）。给了就用，不给走中性默认。
- **不吃 prompt 字符串**：这是 gen_badge 与 gen_layer 的关键区别——它自带 LLM 文案步与
  公式库，prompt 全在内部拼，模板作者不写 prompt。

**params**：

| 参数 | 类型 | 说明 |
|------|------|------|
| `out_size` | `[w,h]` 必填 | 透明徽章层精确尺寸（同 gen_layer 口径，缺失/形状错/非正数当场报错） |
| `size` | str 可选 | AI 出图档；缺省按 out_size 取最接近合法档 |
| `main_text` / `sub_text` | str 可选 | 复现固化 / 外部手动指定入口：**两个都给**则跳过 LLM、直接用 |
| `category_hint` | str 可选 | 给 LLM 的方向提示（如「工具类 / 社区类 / 垂直兴趣类」），不给则 LLM 全自主 |
| `keep_debug_layers` | bool 默认 False | 挂抠绿前 AI 原图到 `.info["greenscreen_raw"]`，供落盘排查 |
| `backend` | str 可选 | 出图后端透传（openai/gemini），对齐 gen_layer / plan 162 |

**麦穗素材接入**：走现成 `load_asset`——模板里先
`{"type":"load_asset","params":{"path":"references/badge/wheat_laurel.png"}}` 读成 RGBA，
再作为 input 喂 gen_badge。素材经 `foreground_on_greenscreen` 的 `_flatten_ref` 把透明区
铺成纯绿再上传（该 P 图有真 alpha，min=0/max=255，**不踩 mode P 墨绿坑**）。

## 降级（对齐 analyze_theme 范式）

LLM 调用失败 / 返回非法 dict → 回落确定性中性文案：`main="No.1"`，`sub=<app 名或通用类目词>`。
徽章必出，绝不因文案失败整挂。降级与否落 log 便于排查。

`main_text`/`sub_text` 两个都给时走覆盖捷径，完全跳过 ①② 的 LLM 调用。

## 一处有意的例外

`analyze_theme` docstring 原称「唯一调 `ai.analyze_images` 的地方」。gen_badge 会成为**第二个**
调用者——这是本设计明确选择（文案生成收进徽章 handler、不单开通用 step）。将在 HANDLERS.md
与 gen_badge docstring 里注明此例外，避免后人误以为违规。

## 测试计划

全 monkeypatch `ctx.ai`，不打真实 AI，遵循 CLAUDE.md「只跑改动模块 + 直接上游」。

新增 `tests/test_handler_gen_badge.py`，覆盖：
- **inputs 拆分**：Image 归 refs、dict 归 theme、app 截图并入 refs。
- **LLM 文案路径**：`analyze_images` 收到的 prompt 含公式库关键词与 app_desc、schema 三字段
  齐全；返回的 main/sub 被拼进出图 prompt。
- **文案覆盖捷径**：两个 text 都给 → 跳过 LLM（断言 `analyze_images` 未被调用）、直接用覆盖值。
- **降级**：LLM 抛异常 / 返回非 dict → 回落中性文案、徽章仍出、标降级。
- **出图档与尺寸**：缺省按 out_size 取合法档、给 size 透传；产物尺寸恰为 out_size。
- **theme 注入**：给 theme dict → accent_color 进出图 prompt；不给 → 中性默认。
- **out_size 校验**：缺失 / 形状错 / 非正数当场报错。
- **keep_debug_layers**：挂 greenscreen_raw；缺省不给 ai 传 keep_raw。
- **backend 透传**：params.backend → foreground_on_greenscreen。

## 交付清单

- 新增 `handlers/gen_badge.py`（handler 实现）
- 新增 `tests/test_handler_gen_badge.py`（单测）
- 改 `handlers/__init__.py`：import + 注册 `"gen_badge"` 进 HANDLERS 表
- 改 `handlers/HANDLERS.md`：新增 gen_badge 段（含例外注明 + 一段「模板怎么用 gen_badge」
  的示例片段：`load_asset(wheat) → analyze_theme? → gen_badge → overlay_layer`）、
  更新 handler 计数（18→19）与速查表

**不含**：任何 `templates/*.json` 与对应模板测试——模板由使用者后续自行编排。

## 已知风险

- **出图模型写英文字易拼错 / 串字**：短文案（No.1 / Baking Journal）相对可行，
  较长文案（`Trusted by 60K+ Travelers`）仍有出错概率，且不像 PIL 那样字形完全可控。
  这是「AI 连文案一起画」这一既定选择的固有代价；`main_text`/`sub_text` 覆盖入口可作为
  出错时的人工兜底。
