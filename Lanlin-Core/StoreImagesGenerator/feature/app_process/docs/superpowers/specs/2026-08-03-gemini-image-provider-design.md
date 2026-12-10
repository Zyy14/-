# 为 collage_poster 出图接入 gemini 第二供应商

日期：2026-08-03
状态：设计已定稿，待写实现计划

## 背景与目标

`demo/collage_poster` 的 AI 出图目前只走一个供应商 **OpenAI gpt-image-2**：`server.py`
把整个 `ai_client.py` 模块作为 `ctx.ai` 传给 engine，handler 通过
`ctx.ai.text_to_image` / `image_to_image` / `foreground_on_greenscreen` 等函数出图，
底层是 `_generate_many` 的 httpx 直连 `/images/generations` 与 `/images/edits`。
（`analyze_images` 是唯一例外，它走 gemini 文本/多模态分析，与出图无关，本次不动。）

目标：**加入 gemini 作为第二个出图供应商**，由模板/step params 指定用哪家；两供应商对
全部 5 个出图函数都可用；gemini「只吃宽高比 + 分辨率档、不吃任意像素尺寸」的规格差异
在适配层内部消化，对 handler 完全透明。

## 关键约束（gemini 出图规格）

经核实（本机 `google-genai` 2.5.0，`types.ImageConfig`）：

- **aspect_ratio**：只接受 `1:1, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9, 21:9`。
- **image_size**（分辨率档）：只接受 `1K, 2K, 4K`，缺省 `1K`。
- 不接受 gpt-image 那样的任意 16 倍数像素尺寸。

因此 gemini 出图无法「按 out_size 精确出」，只能「选最近的比 + 档出图，再 resize 回精确
尺寸」——这与 gpt-image 现有的「按 `canvas_to_size` 出合法档，再由调用方 resize」同哲学。

## 架构决策

### 决策 1：provider 可插拔，`ai_client` 保持门面

- 现有 OpenAI httpx 实现整体搬进 `providers/openai_image.py`（`_generate_many` /
  `_resolve_credentials` / `_compress_ref` / `_flatten_ref` / `_pil_to_upload` 等）。
- 新增 `providers/gemini_image.py`：Vertex `client.models.generate_content` 出图。
- 两个 provider 各实现同一组底层原语：
  - `generate(prompt, target_wh, ref_ims=None, ref_bg=None) -> bytes`（单张）
  - `generate_many(prompt, target_wh, ref_ims=None, n=1, ref_bg=None) -> list[bytes]`
- `ai_client.py` 的 5 个对外函数变**门面**：按 backend 选 provider 调原语，
  **供应商无关的后处理**（`convert("RGBA")` / `resize` / `_fit_cover` / `_chroma_key_green`
  抠绿）留在门面，两供应商共用一份。

对外 5 个函数签名与返回类型**保持不变**（handler 不用改）：
`text_to_image` / `text_to_images` / `image_to_image` / `phone_screen_replace` /
`foreground_on_greenscreen`。

### 决策 2：backend 由模板/step params 指定，缺省向后兼容

- 门面函数新增可选参数 `backend: str | None = None`；缺省读 config 默认，
  默认值 = `chatgpt_image`（现有模板零改动、产物零漂移）。
- 取值命名：OpenAI 侧 `chatgpt_image`（对齐主工具），gemini 侧 `gemini`（对齐 `IMAGE_MODEL`）。
- handler（`ai_image` / `gen_layer` / `gen_theme_photos` 等出图 handler）从
  `params.get("backend")` 读，透传给门面。模板 JSON 每个出图 step 写 `"backend": "gemini"`
  即可切换；不写走默认。

### 决策 3：gemini 固定用 `gemini-3-pro-image`

- gemini 侧模型**硬编码** `gemini-3-pro-image`（Nano Banana Pro），不读 `config.IMAGE_MODEL`、
  不做 config 项。3-pro 支持 1K/2K/4K 全档，无需「按模型上限夹档」。
- `person_generation` 复用 `config.resolve_person_generation("gemini-3-pro-image")`；
  安全档仿主工具 `_loosest_safety_settings` 写一份（不 import core 私有）。

## gemini 尺寸适配（本次核心逻辑）

门面把精确像素目标 `W×H` 交给 gemini provider，provider 内部三步：

1. **选宽高比**：在 8 个合法比中取「比值 `W/H` 最接近」的那个。
   细长竖图（如 `1290×2796`，比值 0.461）落 `9:16`（0.5625）。方图落 `1:1`。
2. **选分辨率档**：按目标最长边取「刚好覆盖的最小档」，避免放大：
   `≤1024 → 1K`、`≤2048 → 2K`、`否则 → 4K`。
   再按 `COLLAGE_GEMINI_MAX_TIER`（config，默认 `2K`）**封顶**——默认不吃 4K 的慢与贵；
   固定用 3-pro 时把该配置调到 `4K` 即可放开。封顶后若目标比档大，靠出图后 resize 放大
   （放大幅度小；背景过 AI、放大不伤，与 gpt-image 同哲学）。
3. **出图后 resize**：gemini 按选定比+档输出固定尺寸图，门面统一 resize / `_fit_cover`
   到精确 `W×H`。**后处理逐字复用**各函数现在对 gpt-image 的归一方式，故对 handler 透明：
   `ai_image` 的 `_fit_cover(im, canvas_wh)`、`gen_layer` 的 `resize((out_w,out_h))` 原样работают。

宽高比与画布真实比有差，出图后 resize 回精确尺寸会产生轻微非等比拉伸——与现有 gpt-image
「出合法档再 resize」的行为同性质，视觉可接受。

## gemini provider 调用形态

```python
client = config.get_client()                       # 复用 Vertex 客户端（已有）
cfg = GenerateContentConfig(
    response_modalities=["IMAGE"],
    image_config=ImageConfig(
        aspect_ratio=<选的比>,
        image_size=<选的档>,
        person_generation=config.resolve_person_generation("gemini-3-pro-image"),
    ),
    safety_settings=<仿 _loosest_safety_settings>,
)
resp = client.models.generate_content(
    model="gemini-3-pro-image",
    contents=[prompt, *ref_ims],                   # 无 ref 则 [prompt]
    config=cfg,
)
data = _extract_image(resp)                         # 仿写：取首段 inline_data 字节
```

与 openai 路径的差异，在 provider 内抹平：

- **文生 vs 图生**：gemini 不分端点——`contents=[prompt]`（无 ref）或 `[prompt, *ref_ims]`
  （有 ref），同一 `generate_content`。
- **参考图预处理**：`_compress_ref`（按像素/图块降本）对 gemini 同样保留；
  `_flatten_ref`（透明区铺 `ref_bg` 纯绿）对绿幕链路是**语义必需**，必须保留。两步在门面/
  provider 复用同一份。
- **n 张变体**（`text_to_images`）：gemini 单次只出 1 张，故其 `generate_many` = 并发逐张调
  `generate` n 次（仿 core `_gen_one`）。对上层 `list[bytes]` 契约与 openai 一致，差异藏在内部。
- **失败语义映射到 demo 既有异常**（上层靠类型名在画廊红卡区分性质）：
  拦截（`_diagnose_no_image` 判 `blocked`）→ `ModerationBlocked`；
  其余无图 / JSON / 客户端异常 → `AIGenerationError`。

## 供应商无关的后处理（留在门面）

`_chroma_key_green`（抠绿）、`convert("RGBA")`、`resize` / `_fit_cover` 归一——对任何来源的
bytes 一致，不进 provider。`foreground_on_greenscreen` / `phone_screen_replace` 的抠绿一份，
两供应商共用。

## 测试范围（遵 CLAUDE.md：只测改动模块 + 直接上游，不裸全量）

- **新增** `tests/test_provider_gemini_image.py`：假 Vertex client 替身
  （stub `client.models.generate_content` 返回带 `inline_data` 的假 resp），断言：
  尺寸映射（`1290×2796 → 9:16 + 2K`、方图 → `1:1`）、`MAX_TIER` 封顶生效、
  按 ref 有无分派文生/图生、无图 → `AIGenerationError`、拦截 → `ModerationBlocked`、
  n 张走并发逐张。纯逻辑，不打真实 Vertex。
- **改** `tests/test_ai_client.py`：加「门面按 backend 分派到对应 provider」用例
  （monkeypatch 两 provider 原语，断言 `backend="gemini"` 只调 gemini、缺省调 openai、
  后处理 resize/抠绿两边都跑）。openai 逻辑原样搬进 provider，现有 openai 用例应近乎零改动
  通过（import 路径变了则跟着调）。
- **改** `tests/test_handler_ai_image.py`（及 gen_layer / gen_theme_photos 对应测试，
  若读了 `params.backend`）：加「`params.backend` 透传到门面」断言，扩现有 `_AIStub` 记录 backend。
- 真实 Vertex 出图的视觉验收交画廊人眼，不进单测。

## 不做 / 边界

- 不改任何模板 JSON 的默认行为（不写 `backend` = gpt-image-2，现有产物零漂移）。
- 不碰 `analyze_images`（本就走 gemini，与出图无关）。
- gemini 模型名硬编码 `gemini-3-pro-image`，不做 config 项。
- 唯一新增 config：`COLLAGE_GEMINI_MAX_TIER`（默认 `2K`）。
- 不 import core 私有函数（遵 demo 隔离惯例，`_extract_image` / `_diagnose_no_image` /
  `_loosest_safety_settings` 各仿写一份薄的）。
