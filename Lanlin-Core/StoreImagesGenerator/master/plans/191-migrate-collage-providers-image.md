---
id: 191-migrate-collage-providers-image
title: collage 出图 provider 改薄壳 + ai_client 门面接入统一入口/退化
depends_on: [182-ai-providers-image-fallback]
max_retries: 3
---

## 背景 / 目标
`demo/collage_poster/providers/{openai_image,gemini_image}.py` 现有实现被 180/181 取代，
改为薄壳委托；`demo/collage_poster/ai_client.py` 的 `_PROVIDERS`/`_resolve_backend`/
`_dispatch_rgba`/`_dispatch_rgba_many`/`canvas_to_size` 改为调新 provider 包，退化链接入
182。这是全仓库调用量最大的单个场景（5 个门面函数 + 多个 handler），改动要保对外契约
"逐字不变"（沿用 160/161 的既定原则）。

## 具体改动点
- [1] 改 `demo/collage_poster/providers/openai_image.py`：清空实现细节，改为
  `from core.ai_providers.openai_image import generate, generate_many, canvas_to_size,
  _flatten_ref, _compress_ref`（薄壳 re-export，供还未清理的旧引用与
  `gemini_image.py`（见 [2]）继续工作）。
- [2] 改 `demo/collage_poster/providers/gemini_image.py`：同样清空，改为
  `from core.ai_providers.gemini_image import generate, generate_many`（薄壳）。
- [3] 改 `demo/collage_poster/ai_client.py`：
  - `_dispatch_rgba`/`_dispatch_rgba_many` 内部改为调
    `from core.ai_providers.fallback import generate_image_with_fallback`，`backend`
    形参映射：`backend in (None, "chatgpt_image")` → `prefer="openai"`；
    `backend == "gemini"` → `prefer="gemini"`（对齐 spec"collage 默认 OpenAI"的场景
    映射，不引入新的默认值）。
  - 现有 `_trace_entry`/`record_provider_wire_request` 的调试追踪逻辑**保留**（不因
    迁移丢失 wire-level 调试能力）：给 182 的 `generate_image_with_fallback` 追加可选
    形参 `on_wire_request: Callable | None = None`，透传给 180/181 内部的
    `_request_once` 调用前后各调一次（若非 None）；`ai_client.py` 传入现有
    `record_provider_wire_request` 作为该 hook（这是对 180/181/182 的追加改动，具体
    接线方式记入执行摘要）。
  - `canvas_to_size` 门面 re-export 改为指向
    `core.ai_providers.openai_image.canvas_to_size`。
- [4] 全局搜索修正：`grep -rn "from .providers import\|providers\.openai_image\.\|providers\.gemini_image\." demo/collage_poster`，确认 handler 层（`handlers/*.py`）里对 provider 私有函数的直接引用（若有）改到新位置。

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py demo/collage_poster/tests/test_provider_gemini_image.py` 全绿
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client_analyze.py demo/collage_poster/tests/test_canvas_to_size.py demo/collage_poster/tests/test_handler_gen_layer.py demo/collage_poster/tests/test_handler_pick_person.py` 全绿
- `.venv/bin/python -c "from demo.collage_poster import ai_client; assert all(hasattr(ai_client, f) for f in ['text_to_image','text_to_images','image_to_image','phone_screen_replace','foreground_on_greenscreen','canvas_to_size'])"` 通过（对外符号不丢，对齐 160 的既定验收方式）

## 执行摘要

按计划整体落地，[1]-[4] 全部完成，另有两点**主动扩大范围**（均出于「不这样做测试/功能
会断」的必要性，非计划外加戏）：

### [1]/[2] provider 薄壳
- `demo/collage_poster/providers/openai_image.py`：从 ~360 行的完整 HTTP 实现清空为
  `from core.ai_providers.openai_image import (...)` 的纯 re-export。除计划列出的
  `generate`/`generate_many`/`canvas_to_size`/`_flatten_ref`/`_compress_ref` 外，追加
  re-export 了 `_pil_to_upload`/`_extract_image_bytes_list`/`_is_moderation_blocked`
  （前两者供既有 multipart 编码/响应解析单测继续验证，`_is_moderation_blocked` 是
  `ai_client._analyze_images_impl`（文本分析路径）的生产依赖，删掉会直接炸）。另补一个
  core 没有的小兼容函数 `_extract_image_bytes`（取首张的薄封装，core 只有
  `_extract_image_bytes_list`）。
- `demo/collage_poster/providers/gemini_image.py`：从 ~290 行清空为
  `from core.ai_providers.gemini_image import (...)` 的纯 re-export。除计划列出的
  `generate`/`generate_many` 外，追加 re-export `_target_to_gemini`——
  `ai_client._trace_entry` 依赖它把折算后的 `(aspect_ratio, image_size)` 写进调试追踪，
  这是计划文字里没提但功能上必须保留的符号。
- **两个 provider 的 `generate`/`generate_many` 关键字参数名从历史的 `ref_ims` 改成
  core 统一的 `ref_images`**（180/181 定的命名）。这是纯 re-export 的必然结果——不是
  额外包一层适配器保留旧名字，而是直接用 core 的函数对象。`ai_client.py` 内部调用点
  已同步改名；如果还有其它代码直接 `import` 这两个 provider 并用 `ref_ims=` 关键字调
  `generate`/`generate_many`，需要改成 `ref_images=`（本次全仓库搜索确认只有
  `ai_client.py` 会这样调用，已处理）。

### [3] ai_client.py 门面接线
- `_dispatch_rgba`/`_dispatch_rgba_many` 改为调
  `core.ai_providers.fallback.generate_image_with_fallback`，`backend` → `prefer`
  映射按计划（`None`/`"chatgpt_image"` → `"openai"`；`"gemini"` → `"gemini"`）。
- **`on_wire_request` 钩子的具体接线方式**（计划要求记入执行摘要）：
  - 给 `core/ai_providers/openai_image.py` 的 `_request_once`/`generate_many`/
    `generate` 追加可选形参 `on_wire_request: Callable[..., None] | None = None`（默认
    `None`，历史调用方零感知、零回归——`tests/test_ai_providers_openai_image.py` 原有
    23 个用例全部不改照样通过）。`_request_once` 在真实 `httpx.Client.post` 前按
    `url`/`credential_index`/`attempt`/`json_body` 或 `form_fields`+`file_fields` 调
    一次这个钩子；`credential_index` 从 `RelayCredential.label`（形如
    `"凭据i/总数"`）解析；`attempt` 用调用方在一次 `generate_many` 内共享的可变
    `dict`（key=`cred.label`）编号，换池（HD 降级到 1K）时重新起一个计数字典。
  - `core/ai_providers/fallback.py::generate_image_with_fallback` 追加同名可选形参，
    只透传给 `openai_image.generate_many`（包括 `prefer="gemini"` 失败退化到 openai
    的分支）——gemini 分支走 google-genai SDK 客户端，没有本模块能观测的 wire 级
    HTTP 请求可报告，这也与历史行为一致（旧 collage `gemini_image.py` 从来不产生
    `wire_requests`）。
  - `ai_client._dispatch_rgba`/`_dispatch_rgba_many` 统一传入
    `on_wire_request=record_provider_wire_request`（不按 `prefer` 分支挑选，因为
    gemini 首选失败退化到 openai 时同样需要被追踪到）。
  - 新增 `tests/test_ai_providers_openai_image.py` 4 个用例覆盖这个钩子（缺省
    不传/无参考图走 generations/带参考图走 edits/同凭据重试与换凭据后
    attempt/credential_index 的编号规律）。
- `canvas_to_size` 门面 re-export 改指向
  `core.ai_providers.openai_image.canvas_to_size`（经 collage 薄壳中转）。
- `_trace_entry` 里 `getattr(gemini_image, "_MODEL", None)` 改成
  `config.GEMINI_IMAGE_MODEL`——薄壳后 gemini provider 不再有模块级 `_MODEL` 常量，
  改读 core 实际使用的可配置模型名（比历史硬编码 `"gemini-3-pro-image"` 更准确反映
  真实调用值，默认值相同不影响现有断言）。
- 选 `backend="gemini"` 现在会带上 182 的跨供应商退化（gemini 全站失败→自动退到
  openai），这是随 `generate_image_with_fallback` 一并获得的新能力，与项目「gemini
  生图全站失败退化到 openai」的既定目标一致，不是回归。

### 主动扩大范围之一：**退休 collage 专属的 relay 比例兼容开关**
`COLLAGE_OPENAI_RELAY_ASPECT_COMPAT`（文生图转空白首图 edits、图生图追加比例约束的
历史兼容手段）在 180 设计统一入口时已明确**不继承**进 core（见
`plans/180-ai-providers-openai-image.md` 原文："不实现 relay 比例兼容开关...该开关是
collage 特有的历史兼容手段，本次统一入口不继承"）。本 plan 把 collage provider 改成纯
薄壳后，这个开关自然失去所有实现——不是本 plan 新做的决定，是落实 180 已经做过的决定。
处理方式：
- 删除 `config.py` 里的 `COLLAGE_OPENAI_RELAY_ASPECT_COMPAT` 定义（原地留注释指向 191
  的清理，不留死配置项）。
- 删除 `.env.example` 里对应的示例行。
- 删除 `test_ai_client.py` 里两条测试该开关行为的用例（
  `test_relay_aspect_compat_turns_text_to_image_into_blank_carrier_edit`/
  `test_edit_appends_requested_size_aspect_instruction`）——功能已不存在，无从测起。

同理清理了 `COLLAGE_GEMINI_MAX_TIER`（`config.py` 里原有注释已明确写着"历史配置，191
迁移时清理"，`plans/181-ai-providers-gemini-image.md`/`plans/199-...md` 也都预留了这个
清理点）：collage gemini provider 薄壳化后改读 core 的 `GEMINI_IMAGE_MAX_TIER`，旧配置
项直接删除。

### 主动扩大范围之二：**`demo/collage_poster/tests/test_ai_client.py` 与
`test_provider_gemini_image.py` 大幅重写**
这两个文件历史上直接测试 provider 内部实现细节（HTTP 凭据轮换/退避重试/moderation 短路/
relay 比例兼容/官方 Vertex client 调用形态），provider 变薄壳后这些实现细节已经不在
collage 侧，实现本身也已在 180/181 各自的
`tests/test_ai_providers_openai_image.py`/`tests/test_ai_providers_gemini_image.py`
里覆盖过一遍，继续在 collage 侧测会导致：(a) 引用不存在的符号（`_generate`/
`_resolve_credentials`/`config.get_client`/`_pick_aspect_ratio` 等薄壳不再暴露）直接
`AttributeError`；(b) 与 core 测试重复但断言口径不同（collage 侧假设 `config.
OPENAI_IMAGE_API_KEY`，core 侧读 `OPENAI_IMAGE_1K/HD_API_KEY` 环境变量）。处理方式：
- `test_ai_client.py`：保留纯函数/re-export 部分（参考图压缩/铺底/multipart 编码/
  抠绿/异常继承关系）不变；backend 分派与 5 个门面函数的测试改为 mock
  `ai_client.generate_image_with_fallback`（新的门面内部调用点），验证参数映射
  （`prefer`/`target_wh`/`ref_images`/`ref_bg`/`temperature`/`on_wire_request`）与
  RGBA 后处理，不再重复凭据轮换等已被 core 测试覆盖的细节；wire 追踪的两条既有用例
  改成接真实 `core.ai_providers.openai_image` + 假 `httpx.Client.post` + 环境变量凭据
  的集成式测试（验证 hook 真的从门面一路接到了 `_request_once`），并新增一条验证
  gemini 分支不产生 `wire_requests` 的用例。删除的用例（凭据轮换/moderation 短路/
  重试到上限/传输异常重试/relay 比例兼容 2 条）语义已被
  `tests/test_ai_providers_openai_image.py` 覆盖，未丢失覆盖率。
- `test_provider_gemini_image.py`：从 23 个测试内部逻辑（尺寸映射/失败映射/并发聚合/
  假 Vertex client）的用例精简为 3 个「薄壳确实转调到了 core 对应函数」的接线契约测试
  （`generate`/`generate_many`/`_target_to_gemini` 都是 core 同名函数对象的直接引用），
  内部逻辑覆盖已在 `tests/test_ai_providers_gemini_image.py` 里。

### 验收结果
- `demo/collage_poster/tests/test_ai_client.py demo/collage_poster/tests/test_provider_gemini_image.py` 全绿（30 + 3 通过）。
- 无回归四件套（`test_ai_client_analyze.py`/`test_canvas_to_size.py`/
  `test_handler_gen_layer.py`/`test_handler_pick_person.py`）全绿，均**零改动**。
- 对外符号检查（`hasattr` 6 个门面函数）通过。
- `demo/collage_poster/tests` 全量：742 passed, 1 skipped（约 4 分钟，覆盖 handler/
  engine/template 全链路，确认门面重构没有波及下游）。
- 受影响 core 测试（`tests/test_ai_providers_openai_image.py`（新增 4 例）/
  `tests/test_ai_providers_gemini_image.py`/`tests/test_ai_providers_fallback.py`/
  `tests/test_ai_providers_relay_pool.py`/`tests/test_ai_providers_errors.py`/
  `tests/test_model_variants_client.py`/`tests/test_openai_corner_slow_retry.py`/
  `tests/test_corner_model_theme.py`/`tests/test_logo_prompt_v2_provider.py`/
  `tests/test_sticker_gen.py`/`tests/test_title_gen.py`/`tests/test_prompt_builder.py`/
  `tests/test_openai_multi_credential.py`）全绿，确认 `on_wire_request` 的新增形参对
  186-190 已迁移的调用点是纯加法、零回归。

### 遗留说明
`core/openai_image_client.py`（189 保留）与 `core/designer/generator.py`（192 待迁移）
仍在用旧的 `OPENAI_IMAGE_API_KEY`/`_2`/`_3`（无 1K/HD 前缀），本 plan 未触碰、未清理，
留给它们各自的迁移/清理计划。
