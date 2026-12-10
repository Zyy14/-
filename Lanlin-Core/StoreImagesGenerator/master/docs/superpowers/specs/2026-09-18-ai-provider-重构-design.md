# AI Provider 分层重构设计

## 背景与问题

项目里"调 AI 出图 / 调 AI 做文本-视觉理解"目前分散在 **12 个图像生成调用点** 和
**10 个文本/视觉理解调用点**（详见下方「现状盘点」），且：

1. **同类逻辑各写各的**：凭据轮换、指数退避、moderation 判定、响应解析这套逻辑，
   `core/openai_image_client.py` 与 `demo/collage_poster/providers/openai_image.py`
   各自独立实现了一份，`core/logo_prompt_v2/provider.py`、`core/model_gen.py` 又分别
   复用其中一份——本该是同一段代码，散成了 4 处。
2. **"能力"耦合在具体模块里，不是运行期数据**：同一 OpenAI 模型（收敛后统一为
   `gpt-image-2`）在不同调用点被裁剪成不同的尺寸协议（核心主线是固定三档字符串，
   collage 是动态折算任意像素）；Gemini 侧核心主线从不使用分辨率分级，只有 collage
   硬编码的 `gemini-3-pro-image` 用了完整 1K/2K/4K 档位。这些差异目前写死在各调用点
   代码里，换供应商/换渠道要改代码，不是改配置。
3. **官方直连是单点**：图像与文本主路径都依赖 Google 官方 Vertex AI
   （`config.get_client()`，`vertexai=True` + `GCP_PROJECT_ID` + ADC 凭证），只有一条
   `ai_resilience.py` 里"重试耗尽切 DMXAPI"的备用通道，且备用通道协议仍是 Gemini。
   本次要求**官方 Vertex 直连整体退场**，全部改经中转站访问；失败退化也要能跨供应商
   （Gemini ↔ OpenAI），不再局限于"同协议换一个转发点"。
4. **文本模型名散落硬编码**：`"gemini-3.5-flash"` 在至少 7 个模块里被直接写在代码里，
   换模型/接入新供应商要改多处，且只有一处调用（`core/designer/analyzer.py`）没有
   接入现有的重试/降级逻辑。

## 目标

- 出图与文本/视觉理解统一经由一小组 **provider** 调用，供应商差异（OpenAI / Gemini）、
  渠道差异（走哪个中转站）、能力差异（尺寸协议、是否支持 temperature/透明背景）全部
  下沉为 provider 内部或配置层的事，业务代码不再关心。
- 官方 Vertex 直连整体退场，图像与文本主路径都改经中转站；中转站故障时能**跨供应商**
  退化（Gemini 生图 ↔ OpenAI 生图；Gemini 文本 ↔ OpenAI 文本），而不仅是同协议换点。
- OpenAI 生图对外暴露**一个入口**，内部按目标尺寸自动分流到「1K 池」或「HD(2K/4K) 池」，
  两个池各自维护独立的中转站列表——这是本次设计的核心新增能力（对应你提出的"两个
  provider，可以各配不同中转站做退化"）。
- 场景现有的默认供应商选择（collage 默认 OpenAI、主管线默认 Gemini 等）保持不变，本次
  只换底层实现和退化链，不改变各场景"默认用谁"的业务决策。
- 现有对外异常语义（`ModerationBlocked` 确定性失败 / `AIGenerationError` 技术性失败）
  保持不变并成为全仓库唯一的异常来源，不再有裸 `RuntimeError`。

## 非目标

- 不改变具体业务 prompt 的措辞、模板、合成/渲染逻辑——本次只动"怎么调 AI"，不动
  "AI 被要求画什么/写什么"。
- 相邻 `chatgpt-image` 仓库（Logo / 启动图 / Prompt Studio，经子进程 bridge 调度）
  不在本次范围内，其内部 provider 实现由该仓库自行管理。
- 不引入除 OpenAI / Gemini 之外的新供应商家族（如 Claude、SD、Flux）——本次只把
  已有两家理顺，架构上要为将来加第三家留空间，但不在本次实现。

## 现状盘点摘要

完整清单见 `[AI Provider 现状盘点](/Users/hql/.cursor/projects/Users-hql-Personal-project-Lanlin-Project-StoreImagesGenerator/canvases/ai-provider-inventory.canvas.tsx)`（Canvas，交互式表格）。要点：

- 图像生成 12 个调用点，横跨 `core/orchestrator.py`、`core/vertex_client.py`、
  `core/photo_locator.py`、`core/title_gen.py`、`core/sticker_gen.py`、
  `core/model_gen.py`、`core/openai_image_client.py`、`core/logo_prompt_v2/provider.py`、
  `demo/collage_poster/providers/{gemini_image,openai_image}.py`、
  `core/designer/generator.py`。
- 文本/视觉理解 10 个调用点，几乎全部是 Gemini，`"gemini-3.5-flash"` 硬编码 7+ 处；
  `core/designer/analyzer.py` 是唯一未接入降级重试的分析点。
- OpenAI 侧当前分裂成 `gpt-image-1`（核心主线，固定三档字符串尺寸）与 `gpt-image-2`
  （仅 collage，动态折算任意像素）——本次统一收敛到 `gpt-image-2`。

## 架构设计

### 1. Provider 分层

新建 `core/ai_providers/` 包，对外暴露 5 个 provider，按「供应商 × 用途」划分：

```
core/ai_providers/
├── errors.py           # ModerationBlocked / AIGenerationError（从 demo/collage_poster/ai_client.py 提升为全仓库唯一定义）
├── relay_pool.py        # 公共：站内轮换 + 指数退避 + moderation 短路（凭据池抽象，image/text 两侧复用）
├── openai_image.py       # 统一入口：generate(prompt, target_wh, refs) -> list[bytes]；内部按尺寸分流 1K/HD 两个凭据池
├── gemini_image.py       # 生图；中转站池；协议保留现有 aspect_ratio + image_size(1K/2K/4K)
├── gemini_text.py        # 文本/视觉理解；中转站池
├── openai_text.py        # 文本/视觉理解；新增；也是 gemini_text 的跨供应商退化目标
└── fallback.py           # 跨供应商退化编排：gemini_image ↔ openai_image；gemini_text ↔ openai_text
```

**`relay_pool.py` 是本次去重的核心**：把"多凭据轮换 + 指数退避 + moderation 判定"这套
逻辑写成一个通用的 `RelayPool` 类，`openai_image` / `gemini_image` / `gemini_text` /
`openai_text` 四个 provider 内部都持有一个 `RelayPool` 实例，构造时传入各自的凭据列表
与"单次请求怎么发"的回调。四处调用点的差异只在"怎么发一次请求"，凭据轮换的骨架逻辑
只写一次。

### 2. OpenAI 生图：统一入口 + 按尺寸分流

对外签名：

```python
def generate(
    prompt: str,
    target_wh: tuple[int, int],
    *,
    ref_images: list[Image.Image] | None = None,
    ref_bg: tuple[int, int, int] | None = None,
    n: int = 1,
) -> list[bytes]:
    """调用方只给「要多大的图」，不选池、不知道 1K/HD 的存在。"""
```

分流规则（按 `target_wh` 判定，不做"先拉伸短边"之类的预处理，避免小图被误判进 HD）：

- 若目标能被官方三档 `{1024x1024, 1024x1536, 1536x1024}` 中最接近的一档覆盖（两边都
  不超过该档），进 **1K 池**，实际请求 size 取该最接近档。
- 否则（例如 collage 画布 1290×2796、任何显式要 2K/4K 的场景）进 **HD 池**，复用现有
  `canvas_to_size()` 逻辑动态折算合法自定义像素（16 倍数、长宽比 ≤3:1、总像素
  ≤8.29M——这是 `gpt-image-2` 的协议硬约束，与走哪个中转站无关，写在 provider 代码里
  不做成配置）。

两个池各自独立：

```python
_POOL_1K = RelayPool(credentials=_load_credentials("OPENAI_IMAGE_1K"))
_POOL_HD = RelayPool(credentials=_load_credentials("OPENAI_IMAGE_HD"))
```

**站内轮换**（同一池内）：某个中转站遇到超时/5xx/429/连接失败，按指数退避重试
`max_retries`（默认 2）次仍失败，切换池内下一对凭据；moderation 拦截是确定性失败，
不重试、不切站，立即抛 `ModerationBlocked`。

**HD 池全站耗尽的降级**：不算跨供应商退化，是 `openai_image` provider 内部行为——
降级请求 1K 三档中最接近的一档，出图后仍按门面统一逻辑 resize 回精确 `target_wh`
（清晰度有损但保证产出、不中断链路）。

**1K 请求不会"升级"到 HD 池**：1K 池若全站失败，直接判该 provider 失败（不去 HD 池
凑一张更大的图再缩小），避免小图请求消耗 HD 池配额。

示例分流结果（供实现自测参考）：

| 目标像素 | 落入池 | 实际请求 size |
|---|---|---|
| 1024×1024（角落模特） | 1K | `1024x1024` |
| 1024×1536（Logo / 设计台 / 模特竖图） | 1K | `1024x1536` |
| 800×1200 | 1K | 就近 `1024x1536` |
| 1290×2796（collage 画布） | HD | `canvas_to_size` 折算，如 `1456x3152` |

### 3. Gemini 生图：转中转站，协议不变

`gemini_image.py` 保留现有 `demo/collage_poster/providers/gemini_image.py` 的核心协议
（`aspect_ratio` 8 档 + `image_size` 1K/2K/4K，`COLLAGE_GEMINI_MAX_TIER` 式的档位封顶），
但客户端构造方式改变：不再是 `config.get_client()`（`vertexai=True` + `GCP_PROJECT_ID`），
而是像现有 `config.get_fallback_client()`（DMXAPI）一样构造——`vertexai=False` +
`api_key` + `http_options.base_url` 指向中转站，因为 DMXAPI 已验证"按 Google 官方
Gemini REST 协议转发，`google-genai` SDK 同一套调用形态直接适配"，中转站池扩展只是把
这个已验证模式参数化成多组 `(api_key, base_url)`。

对外签名与 `openai_image.generate()` 保持一致的调用方契约（`prompt, target_wh, refs`），
内部把 `target_wh` 折成 `aspect_ratio + image_size`，出图后 resize 回精确目标——这一步
逻辑与现有 collage 门面的 `_dispatch_rgba` 一致，原样搬入 provider。

站内轮换规则与 OpenAI 侧相同（复用 `RelayPool`）。

### 4. 文本/视觉理解：gemini_text / openai_text

对外统一契约（对齐现有 `demo/collage_poster/ai_client.analyze_images` 的调用形态）：

```python
def analyze(
    images: Image.Image | list[Image.Image] | None,
    prompt: str,
    response_schema: dict,
    *,
    model: str | None = None,
) -> dict:
    """喂图（可为空，纯文本场景如 slogan 生成/prompt 润色）+ prompt + JSON schema，拿结构化 dict。"""
```

- `gemini_text.py`：中转站池，复用现有 `response_schema` + `response_mime_type=
  "application/json"` 的 JSON 模式，替换掉 7+ 处硬编码的 `"gemini-3.5-flash"`——
  模型名收敛为 `config` 里的一个集中项（缺省值仍是 `gemini-3.5-flash`，可 `.env` 覆盖）。
- `openai_text.py`：新增。用 OpenAI 的 Structured Outputs（`response_format=
  {"type": "json_schema", ...}`）承接同一份 `response_schema` 语义，需要一层
  schema 转译（Gemini 风格 `{"type":"OBJECT","properties":{...}}` → OpenAI JSON
  Schema 风格），这是明确的实施任务，不是留待后续讨论的开放问题。
  `OPENAI_TEXT_MODEL` 无缺省值，需显式配置（与现有 `OPENAI_IMAGE_API_KEY` 未配即
  报错的处理方式一致，不虚构一个模型名当默认值）。
- 分析类调用（画像/配色/风格反推等）默认仍先走 `gemini_text`，与"各场景保持现状
  默认"的原则一致；`core/prompt_polish.py`、`core/feishu_import/slogan.py` 等也可
  在场景层显式选 `openai_text`（对应你提出的"分析也可以加入 OpenAI 相关模型"）。

### 5. 跨供应商退化链

```
文本：  gemini_text 全站失败  →  openai_text
生图：  gemini_image 全站失败 →  按 target_wh 走 openai_image 统一入口
                                  （其内部再按尺寸分 1K/HD，池内失败按第 2 节规则降级）
```

- 触发条件仅限**技术性失败**（站内轮换耗尽后的超时/5xx/429/连接失败类）；
  `ModerationBlocked` 是确定性失败，在任何层级遇到都立即向上抛，不触发同层重试、
  不触发跨供应商退化——这与现有 `ai_resilience.py` 的既定原则一致，本次延续。
- 退化发生在 `fallback.py`，业务代码不感知——调用方只认 `gemini_image` /
  `openai_image` 等 provider 名字，退化是 provider 选择那一层的编排逻辑，不是业务
  模块自己 try/except 串联两个 provider。

### 6. 场景到 provider 的映射（保留现状默认）

| 场景 | 默认 provider | 失败退化 |
|---|---|---|
| collage 出图 | `openai_image`（内部按 collage 画布尺寸自动落 HD 池） | 无跨供应商退化（当前无此需求，可留待后续按需加） |
| 主管线背景/延伸/换脸/标题层/贴纸 | `gemini_image` | 全站失败 → `openai_image`（按尺寸分流） |
| 角落模特、模特工坊 | 现状各分支保留：`gemini_image` 或 `openai_image` 二选一（由 `model_backend.py` 命名维度决定，用户可选） | `gemini_image` 分支失败 → `openai_image` |
| Logo Prompt v2 | `openai_image` | 无 |
| 模板设计台出图 | `openai_image` | 无 |
| 分析/画像/配色/润色/slogan 等 10 个文本点 | `gemini_text` | 全站失败 → `openai_text` |

「场景选哪个 provider」是业务层决策，不因本次重构改变；本次只保证**选定 provider 后
的执行路径**（站内轮换、跨供应商退化、尺寸分流）是统一、去重后的实现。

### 7. 配置设计

延续项目现有"编号后缀表示多凭据"的 `.env` 约定（而非引入新的逗号分隔列表格式），
每个 provider 独立一组，互不共享：

```bash
# OpenAI 生图 —— 1K 池（官方三档 1024x1024/1024x1536/1536x1024）
OPENAI_IMAGE_1K_API_KEY=
OPENAI_IMAGE_1K_API_BASE=
OPENAI_IMAGE_1K_API_KEY_2=
OPENAI_IMAGE_1K_API_BASE_2=
OPENAI_IMAGE_1K_API_KEY_3=
OPENAI_IMAGE_1K_API_BASE_3=

# OpenAI 生图 —— HD 池（2K/4K，canvas_to_size 动态折算）
OPENAI_IMAGE_HD_API_KEY=
OPENAI_IMAGE_HD_API_BASE=
OPENAI_IMAGE_HD_API_KEY_2=
OPENAI_IMAGE_HD_API_BASE_2=
OPENAI_IMAGE_HD_API_KEY_3=
OPENAI_IMAGE_HD_API_BASE_3=

OPENAI_IMAGE_MODEL=gpt-image-2   # 两池共用同一模型；不再支持 gpt-image-1

# Gemini 生图 —— 中转站池（不再直连官方 Vertex）
GEMINI_IMAGE_API_KEY=
GEMINI_IMAGE_API_BASE=
GEMINI_IMAGE_API_KEY_2=
GEMINI_IMAGE_API_BASE_2=
GEMINI_IMAGE_MODEL=gemini-3-pro-image
GEMINI_IMAGE_MAX_TIER=2K         # 沿用现有 COLLAGE_GEMINI_MAX_TIER 语义，改名去掉 COLLAGE_ 前缀（不再是 collage 专属）

# Gemini 文本/视觉理解 —— 中转站池
GEMINI_TEXT_API_KEY=
GEMINI_TEXT_API_BASE=
GEMINI_TEXT_API_KEY_2=
GEMINI_TEXT_API_BASE_2=
GEMINI_TEXT_MODEL=gemini-3.5-flash

# OpenAI 文本/视觉理解 —— 新增，也是 gemini_text 退化目标
OPENAI_TEXT_API_KEY=
OPENAI_TEXT_API_BASE=
OPENAI_TEXT_API_KEY_2=
OPENAI_TEXT_API_BASE_2=
OPENAI_TEXT_MODEL=               # 无缺省值，须显式配置
```

**彻底移除**：`GCP_PROJECT_ID`、`GOOGLE_APPLICATION_CREDENTIALS`、`GCP_LOCATION`、
`config.get_client()`（`vertexai=True` 分支）、`DMXAPI_API_KEY`/`DMXAPI_API_BASE`/
`config.get_fallback_client()`——这些官方直连 + 单一备用通道的配置项和函数被上面的
按 provider 分组的中转站列表取代。`config.IMAGE_MODEL`、`OPENAI_IMAGE_API_KEY`
（原单一对）等旧配置项随对应调用点迁移逐步移除。

### 8. 异常与响应契约统一

- `ModerationBlocked` / `AIGenerationError` 从 `demo/collage_poster/ai_client.py`
  提升为 `core/ai_providers/errors.py` 的规范定义；`demo/collage_poster/ai_client.py`
  改为 `from core.ai_providers.errors import ModerationBlocked, AIGenerationError`
  重导出，保持对外符号路径不破坏现有 `except ai_client.ModerationBlocked` 写法。
- 现有裸 `RuntimeError`（`core/designer/generator.py`）、`core/openai_image_client.py`
  里的字符串前缀判断（`err.startswith("HTTP ")`）等临时性错误表达，迁移后统一收敛为
  这两个异常类型，不再有第三种。
- 图像 provider 统一返回 `list[bytes]`；文本/视觉 provider 统一返回 `dict`
  （已解析的 JSON）——分别对齐现状最成熟的两个契约（collage 的 `generate_many` /
  `analyze_images`），不新增第三种返回形态。

## 迁移范围（供后续实施计划参考）

### 新建（低风险，纯增量）

`core/ai_providers/{errors,relay_pool,openai_image,gemini_image,gemini_text,openai_text,fallback}.py`

### 核心改造（高风险，语义变化，需重点测试）

- `config.py`：删官方 Vertex 直连配置与 `get_client`/`get_fallback_client`；新增本文
  第 7 节的按 provider 分组配置。
- `core/ai_resilience.py`：`generate_content_resilient` 退场，逻辑拆入
  `relay_pool.py`（站内轮换）+ `fallback.py`（跨供应商退化），不再是"同协议换一个
  转发点"的单一函数。
- `demo/collage_poster/ai_client.py`：`_PROVIDERS`/`_resolve_backend`/
  `_dispatch_rgba`/`_dispatch_rgba_many`/`canvas_to_size` 改为委托新 provider 包；
  `analyze_images`/`review_images` 接入 `gemini_text`/`openai_text` 退化。
- `core/model_backend.py`：命名维度语义确认（"chatgpt_image"/"gemini" 两个 id 现在
  对应新 provider 名字，1K/HD 分流不再由这层决定，由 `openai_image` 内部按尺寸决定）。

### 逐个迁移的调用点（机械改法，共 21 个）

**图像生成（11 个）**：`core/orchestrator.py`、`core/vertex_client.py`、
`core/photo_locator.py`（生成部分）、`core/title_gen.py`、`core/sticker_gen.py`、
`core/model_gen.py`（gemini + openai 两分支）、`core/openai_image_client.py`（多数
逻辑删除，被 `openai_image` provider 取代）、`core/logo_prompt_v2/provider.py`、
`demo/collage_poster/providers/{gemini_image,openai_image}.py`（改为薄壳或删除）、
`core/designer/generator.py`。

**文本/视觉理解（10 个）**：`core/title_style_infer.py`、`core/text_palette.py`
（2 处）、`core/product_profile.py`、`core/photo_locator.py`（分析部分）、
`core/bg_prompt_infer.py`、`core/prompt_polish.py`、`core/feishu_import/slogan.py`、
`core/logo_prompt_v2/vision.py` + `suggest.py`、`core/designer/analyzer.py`（顺带
接入降级重试，修掉现状里它是唯一未接入的缺口）。

### 建议实施顺序（供 writing-plans 阶段参考，不代表本 spec 拆分）

1. `core/ai_providers/{errors,relay_pool}.py` + 单测——公共骨架先立住。
2. `openai_image.py`（1K/HD 分流）——收益最直接，且现有 collage 实现可直接参照迁移。
3. `gemini_image.py`（转中转站）+ `fallback.py`（生图跨供应商退化）。
4. `gemini_text.py` / `openai_text.py` + 文本侧 `fallback.py`。
5. 逐个迁移 21 个调用点，按「核心主线 → collage → 模特工坊/Logo v2 → 设计台」的
   顺序，越靠后越是薄壳、风险越低。
6. 删除 `config.py` 里的官方 Vertex 直连配置与 `ai_resilience.py` 旧实现。

### 测试影响面（不做全量回归，按 CLAUDE.md 规则只过受影响模块 + 直接上游）

`tests/`：`test_ai_resilience.py`、`test_config_fallback_client.py`、
`test_openai_multi_credential.py`、`test_openai_corner_slow_retry.py`、
`test_model_variants_client.py`、`test_model_backend.py`、`test_model_gen.py`、
`test_model_random_pick.py`、`test_designer_generator.py`、`test_title_gen.py`、
`test_text_palette.py`、`test_prompt_polish.py`、`test_feishu_slogan.py`、
`test_recompose.py`、`test_replace_in_box.py`、`test_breakout_recompose.py`、
`test_breakout_scene_model.py`、`test_breakout_single_pipeline.py`、
`test_breakout_pipeline.py`、`test_orchestrator_transmit.py`、
`test_generate_single_page_plan.py`、`test_model_fallback_flag.py`、
`test_logo_prompt_v2_generation_retry.py`、`test_bg_preview_cache.py`、
`test_preview_bg_prompt.py`、`test_palette_e2e.py`、`test_extract_text_style.py`、
`test_model_studio_api.py`、`test_prompt_builder.py`（约 28 个文件）。

`demo/collage_poster/tests/`：`test_provider_gemini_image.py`、`test_ai_client.py`、
`test_ai_client_analyze.py`、`test_handler_gen_title.py`（约 4 个文件）。

其中不少直接 `monkeypatch` 了 `config.resolve_model`/`get_client`/`get_fallback_client`
或硬编码模型名（`"gemini-x"`、`"gemini-3-pro-image"` 等），接口变化后这些 mock 点需
同步改写，不是"跑一下确认没坏"的量级，需要在实施计划里显式安排改写这些测试。

### 不受影响

相邻 `chatgpt-image` 仓库及 `core/logo_runtime.py`/`core/logo_jobs.py` 调度层；纯渲染/
合成模块（`core/image_utils.py`、`core/layouts/`、`core/text_effects/`、
`demo/collage_poster/renderer.py` 等）——只消费 provider 产出的 bytes/dict，不关心
谁生成的。

## 风险与已知取舍

- **HD 降级到 1K 有清晰度损失**：目标场景（如 collage 竖图）在 HD 池全站失败后会先
  出一张较低分辨率的图再 resize 放大，这是"保证产出不中断"与"清晰度"之间的显式取舍，
  已在第 2 节写明为设计行为而非缺陷。
- **OpenAI Structured Outputs 与 Gemini `response_schema` 的转译**是新增实施工作量，
  语义上两者不完全等价（字段约束表达力有差异），需要在实现 `openai_text.py` 时逐个
  现有 schema 过一遍，不能假设自动转译总是无损。
- **官方 Vertex 退场是不可逆的单向决策**：一旦移除 `config.get_client()`
  （`vertexai=True`）及相关 ADC 配置读取，回退需要重新接入官方凭证链路，不是简单
  改回一个配置值。实施前建议确认所有目标中转站已验证可用，避免"官方通道已删、
  中转站又不稳定"的空窗期。
- **测试改写量与迁移量相当**：约 32 个测试文件里的 mock 点需要跟着接口变化重写，
  这部分工作量在做迁移计划时必须显式排期，不能算作"顺带的"。

## 测试策略

遵循项目 `CLAUDE.md` 约定：不跑全量 `pytest`，按每个实施阶段改到的模块 +
其直接上游测试执行验收；「建议实施顺序」中的每一步完成后，只跑该步涉及的测试文件
（见上方「测试影响面」按模块分类的清单），真正的全量回归留到 dev→master 合并前
人工统一跑一次。
