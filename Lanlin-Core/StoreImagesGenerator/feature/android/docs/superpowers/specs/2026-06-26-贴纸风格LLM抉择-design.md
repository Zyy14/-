# 贴纸风格 LLM 抉择 — 设计文档

日期：2026-06-26

## 背景

当前 AI 贴纸只有**一种写死的风格**：光泽 3D 渲染（app 营销贴纸风）。风格形容词被硬编码进 `core/sticker_gen_prompt.json` 的 base 模板（`cute glossy 3D-rendered icon ...`），代码里没有任何「风格」概念——没有枚举、没有预设列表、没有可切换项。

此外 LLM 派生主体（`key_motifs`）时，被示例诱导把 "3D" 等风格词写进 `subject`（如 `a cute glossy 3D green lizard`），导致风格词重复出现、且主体与风格耦合。主体范围也偏窄：派生 prompt 强制 "ONE single **object**" 且全是实物示例，LLM 不敢产出情绪化/抽象元素（如开心笑脸 emoji）。

测试发现 glossy 3D 对「绿色主体」（绿蜥蜴）存在结构性矛盾：主体绿 + 绿底抠图，prompt 要求「主体不含绿色」与「画绿蜥蜴」冲突，抠图有绿边风险。多风格可缓解此类问题。

## 目标

1. 把「风格」从写死变成一个**可配置风格库**（7 种，抠图友好）。
2. 风格由 `derive_profile` 那次 LLM 调用**为每个 app 选一种统一风格**（整套贴纸风格一致）。
3. 保留**人工覆盖**口子：`params.sticker_style` 传了就强制用指定风格。
4. 放开主体范围：实物为主，允许少量情绪/抽象元素（笑脸 emoji、爱心、闪光等），保住产品辨识度。
5. 主体描述回归**纯主体名词**，风格词全部交给风格库，拔掉两处写死的 "3D"。

## 决策记录

- 风格话事权：**LLM 默认 + `params.sticker_style` 可人工覆盖**。
- 风格库存放：**独立文件 `core/sticker_styles.json`**，`{id, label_cn, prompt_fragment}`，作为单一事实源（LLM 可选清单与生图片段都读它）。
- 主体范围：**实物为主 + 允许少量情绪/抽象元素**。
- 主体措辞：**subject 纯主体名词**，风格全交给 `{style}` 槽位。
- 兜底默认风格：**`glossy_3d`**（现状风格，保证改造后「不退步」）。
- 风格值贯穿链路：**走现有 profile → ai_theme → meta 投影通道**（方案 1），不新开持久化。

## 风格库（7 种，去掉 claymorphism）

均满足抠图友好：边缘清晰、不依赖半透明/光晕/羽化、纯绿底可干净抠出。prompt 片段复用测试脚本 `scripts/test_sticker_styles.py` 中已验证的版本。

| id | label_cn | 说明 |
|----|----------|------|
| `glossy_3d` | 光泽3D | 光泽 3D 渲染，studio 反光，app 营销风（现状、默认兜底） |
| `flat_vector` | 扁平矢量 | 扁平矢量，纯色块，类 iOS 图标 |
| `sticker_outline` | 描边贴纸 | 厚白描边 die-cut sticker，最像「贴纸」 |
| `hand_drawn` | 手绘 | 手绘/蜡笔/马克笔，亲和有温度 |
| `paper_cut` | 剪纸 | 分层纸艺，扁平但有层次阴影 |
| `gradient_flat` | 渐变扁平 | 扁平 + 柔和渐变填充，现代清爽 |
| `pixel_art` | 像素 | 复古游戏像素风，天然硬边 |

## 架构与数据流（方案 1）

风格成为「产品画像」的一个新维度，和主体走同一条派生 → 投影 → 持久化 → 消费的路。

```
core/sticker_styles.json  ← 新增。风格库:7 种 {id, label_cn, prompt_fragment} + default
        │ 提供「可选风格清单」给 LLM,提供「prompt 片段」给生图
        ▼
derive_profile(product, client)            ── LLM 一次调用,profile 多产出一个字段:
   profile["sticker_style"] = <库里的某个 id>     · key_motifs(主体,放开到含情绪元素,纯名词)
                                                  · sticker_style(从库清单里选一个)
        │ profile_to_ai_theme()
        ▼
ai_theme["sticker_style"] = <id>           ── 顺着现有投影口带过去
ai_theme["theme_stickers"] = key_motifs
        │ orchestrator 持久化整个 ai_theme 进 meta(现成,无新代码)
        ▼
resolve_sticker_style(ai_theme, override)  ── 新增小函数,算最终风格 id:
   override(params.sticker_style) > ai_theme["sticker_style"] > "glossy_3d" 兜底
   非法 id 一律回落 glossy_3d
        │
        ▼
generate_sticker_bytes(subject, style_id, ...)   ── 签名加 style_id
   build_sticker_prompt(subject, style_id)        ── base 模板 {style} 槽位填片段
        ▼
Gemini 绿底图 → BFS 抠图 → 透明 PNG
```

关键点：
- **唯一新增数据**：`sticker_style`（一个字符串 id），全程跟着现有 profile/ai_theme/meta 流动，不新开持久化。
- **人工覆盖**：`params.sticker_style` 在 `resolve_sticker_style` 里优先级最高，接在 orchestrator 参数解析处（`show_stickers` 等开关同一处）。
- **风格库单一事实源**：LLM 可选清单与生图片段都从 `sticker_styles.json` 读，加风格只改这一个文件。

## 组件改动清单

**① 新增 `core/sticker_styles.json`** — 风格库（单一事实源）
```json
{
  "default": "glossy_3d",
  "styles": [
    {"id": "glossy_3d",       "label_cn": "光泽3D",   "prompt_fragment": "..."},
    {"id": "flat_vector",     "label_cn": "扁平矢量", "prompt_fragment": "..."},
    {"id": "sticker_outline", "label_cn": "描边贴纸", "prompt_fragment": "..."},
    {"id": "hand_drawn",      "label_cn": "手绘",     "prompt_fragment": "..."},
    {"id": "paper_cut",       "label_cn": "剪纸",     "prompt_fragment": "..."},
    {"id": "gradient_flat",   "label_cn": "渐变扁平", "prompt_fragment": "..."},
    {"id": "pixel_art",       "label_cn": "像素",     "prompt_fragment": "..."}
  ]
}
```

**② `core/sticker_gen.py`** — 风格库加载 + prompt 拼接
- 新增 `load_style_library()`（lru_cache）、`resolve_sticker_style(ai_theme, override)`、`valid_style_ids()`。
- `build_sticker_prompt(subject, style_id)` 加第二参，把 base 模板 `{style}` 槽位填入对应片段。
- `generate_sticker_bytes(subject, style_id=None, ...)` 加 `style_id` 参，缺省回落 default。

**③ `core/sticker_gen_prompt.json`** — base 模板挖槽
- `A single, isolated, cute glossy 3D-rendered icon of {subject}.` → `A single, isolated {subject}, drawn as {style}.`（其余绿底抠图段不动）。

**④ `core/product_profile.py`** — LLM 多选一个风格 + 放开主体
- 派生 prompt：`key_motifs` 措辞放开（实物为主 + 允许情绪/抽象元素如笑脸 emoji，示例补婚礼场景），去掉 subject 里 "3D/glossy" 风格词要求，改为「纯主体名词」。
- 新增第 6 字段 `sticker_style`：prompt 列出「可选清单」（从风格库 id+label 动态拼），要求 LLM **只能从清单里选一个**最配本 app 调性的；`response_schema` 加 `sticker_style` 字段。
- 解析时校验：不在库里 → 回落 default。
- `profile_to_ai_theme()`：输出多带 `"sticker_style": profile.get("sticker_style") or default`。

**⑤ `core/orchestrator.py`** — 接人工覆盖 + 传风格
- 参数解析处（`show_stickers` 附近）读 `params.get("sticker_style")` 作 override。
- 生成贴纸段调 `resolve_sticker_style(ai_theme, override)` 得最终 id，传进 `generate_sticker_bytes(subj["subject"], style_id, ...)`。
- `build_from_meta` 重新生成路径（读 `meta["ai_theme"]`）同样接上 override，保证重新生成时人工指定风格生效。

**⑥ `scripts/test_sticker_styles.py`** — 收尾对齐
- 删掉 claymorphism，改为从 `core/sticker_styles.json` 读库（不再硬编码），让测试脚本与线上同一份风格源。

## 错误处理 / 兜底

全部静默回落，不阻断出图（与现有贴纸链路「失败跳过不影响整图」一致）：

| 情况 | 处理 |
|------|------|
| `sticker_styles.json` 读不到/坏了 | `load_style_library()` 回落内置最小库（至少含 `glossy_3d`），记 warning |
| LLM 派生失败（profile=None） | 无 `sticker_style`，`resolve_sticker_style` 回落 default |
| LLM 选了库外 id | 校验不通过，回落 default |
| `params.sticker_style` 非法 id | 同样回落 default（不报错给前端） |
| base 模板缺 `{style}` 槽位 | `.replace` 找不到原样返回，不抛异常 |

原则：风格只影响「长什么样」，任何风格相关异常都不该让贴纸生不出来。

## 测试

新增 `tests/test_sticker_styles.py`，纯单测、不调 API：
1. `load_style_library()` 正确解析 JSON，7 个 id 齐全、有 default。
2. `resolve_sticker_style` 优先级：override > ai_theme > default；非法 id 全回落 default。
3. `build_sticker_prompt(subject, style_id)`：每种风格都能填进 `{style}`，结果不再出现写死的 "3D-rendered"（除非选 glossy_3d），subject 原样出现、绿底抠图段保留。
4. `valid_style_ids()` 与库文件一致。
5. profile 解析：LLM 返回非法/缺失 `sticker_style` 时回落 default（mock client）。

**人工验证**（改完跑，真实出图）：用改造后的 `scripts/test_sticker_styles.py` 对 `a bridal bouquet` / `a happy smiling face` / `a wedding ring` 等新主体跑一遍，确认放开主体 + 风格切换正常、抠图干净。

## 不做（YAGNI）

- 不做前端风格选择 UI（本次只到 `params.sticker_style` 接口层，前端接入另算）。
- 不做每风格独立兜底库。
- 不动 `mood_tone` 字段。
