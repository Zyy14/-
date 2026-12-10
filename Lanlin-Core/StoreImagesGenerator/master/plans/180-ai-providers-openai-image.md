---
id: 180-ai-providers-openai-image
title: OpenAI 生图统一入口（按目标尺寸自动分流 1K/HD 两池）
depends_on: [178-ai-providers-errors, 179-ai-providers-relay-pool]
max_retries: 3
---

## 背景 / 目标
OpenAI 生图统一到 `gpt-image-2`，对外暴露**一个入口** `generate()`/`generate_many()`：调用方
只给 `prompt` + 目标像素 `target_wh`，不选池。内部按目标尺寸自动分流：能被官方三档
`1024x1024`/`1024x1536`/`1536x1024` 之一"盖住"（两边都不超过该档）→ 1K 池；否则（如 collage
画布、显式要 2K/4K）→ HD 池，复用现有 `demo/collage_poster/providers/openai_image.py::
canvas_to_size` 的动态折算逻辑（16 倍数 / 长宽比≤3:1 / 总像素≤8.29M——这是 `gpt-image-2`
协议本身的硬约束，写死在代码里，不做成配置）。**返回契约**：`generate()`/`generate_many()`
内部用 PIL 把出图结果 resize 回精确 `target_wh` 后再编码为 PNG bytes 返回——调用方永远拿到
目标尺寸，不用自己算 resize（之前 collage 门面只对 gemini 分支做 resize，openai 分支不做，
现在两个供应商行为对齐）。HD 池全站失败时降级请求 1K 池最近档（同样 resize 回 `target_wh`
后返回，清晰度有损但保产出，这是已知设计取舍，非 bug）。1K 池全站失败不升级到 HD 池，直接
判该 provider 失败。

## 具体改动点
- [1] 改 `config.py`：把 `OPENAI_IMAGE_MODEL` 默认值从 `"gpt-image-1"` 改为
  `os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-2").strip()`（1K/HD 两池共用同一模型
  名）；新增中转站配置项：`OPENAI_IMAGE_1K_API_KEY`/`_API_BASE`/`_API_KEY_2`/`_API_BASE_2`/
  `_API_KEY_3`/`_API_BASE_3`，`OPENAI_IMAGE_HD_API_KEY`/`_API_BASE`/`_API_KEY_2`/
  `_API_BASE_2`/`_API_KEY_3`/`_API_BASE_3`（均 `os.environ.get(..., "").strip()`，无默认
  key/base，仿现有 `OPENAI_IMAGE_API_KEY` 的读法）。**不删除**旧的 `OPENAI_IMAGE_API_KEY`/
  `_API_BASE`/`_2`/`_3`（189/192 迁移旧调用点时才逐步清理，避免本 plan 中途破坏尚未迁移的
  `core/openai_image_client.py`）。
- [2] 新增 `core/ai_providers/openai_image.py`：
  - `_OFFICIAL_SIZES: dict[str, tuple[int,int]] = {"1024x1024": (1024,1024), "1024x1536":
    (1024,1536), "1536x1024": (1536,1024)}`。
  - `_nearest_official_size(w: int, h: int) -> str`：按 `w/h` 与三档比值的绝对差最小取
    最接近档（tie-break 用 dict 插入序，`1024x1024` 优先）。
  - `_route(w: int, h: int) -> tuple[str, str]`：返回 `(pool_name, size)`，`pool_name ∈
    {"1k", "hd"}`。先算 `nearest = _nearest_official_size(w, h)`，若
    `w <= _OFFICIAL_SIZES[nearest][0] and h <= _OFFICIAL_SIZES[nearest][1]` 则
    `("1k", nearest)`；否则 `("hd", canvas_to_size(w, h))`。
  - 逐字搬入 `canvas_to_size(w, h, max_edge=3152, max_ratio=3.0, max_pixels=8_294_400) ->
    str`（复制现有 `demo/collage_poster/providers/openai_image.canvas_to_size` 实现与
    docstring）。
  - `def _pool(name: str) -> RelayPool: return RelayPool(load_credentials_from_env(f"OPENAI_IMAGE_{name.upper()}"))`
    ——每次调用都重新读取环境变量（不做模块级缓存/单例，牺牲一点性能换取零缓存陈旧配置，
    符合现有 `core/openai_image_client._resolve_credentials`"每次调用都读 config 当前值"
    的惯例，也便于测试 `monkeypatch.setenv` 后立即生效）。
  - 逐字搬入并适配现有 `_extract_image_bytes_list(data: dict) -> list[bytes]`、
    `_is_moderation_blocked(err: str) -> bool`、`_flatten_ref(im, bg) -> Image.Image`、
    `_compress_ref(im) -> Image.Image`、`_pil_to_upload(im, idx, *, bg=None, compress=True)`
    （搬自 `demo/collage_poster/providers/openai_image.py`，因为 191 会让 collage 侧改为
    委托本模块）。
  - `_request_once(cred: RelayCredential, prompt: str, size: str, ref_images:
    list[Image.Image] | None, ref_bg: tuple[int,int,int] | None, n: int) -> list[bytes]`：
    单次 HTTP 请求（有 ref 走 `/images/edits` multipart，否则 `/images/generations` JSON），
    逐字仿 `demo/collage_poster/providers/openai_image._generate_many` 内层单次请求逻辑
    （`model=config.OPENAI_IMAGE_MODEL`、`n=max(1,int(n))`、`output_format=png`、
    `quality=config.OPENAI_IMAGE_QUALITY`）。HTTP 非 200 且命中 `_is_moderation_blocked`
    抛 `ModerationBlocked`，否则抛普通 `Exception`（交给 `RelayPool` 判重试）；解析用
    `_extract_image_bytes_list`，空列表也视为失败（抛 `Exception("上游未返回图像")`）。
    **不实现** relay 比例兼容开关（`COLLAGE_OPENAI_RELAY_ASPECT_COMPAT`）——该开关是
    collage 特有的历史兼容手段，本次统一入口不继承。
  - `def generate_many(prompt: str, target_wh: tuple[int,int], *, ref_images:
    list[Image.Image] | None = None, ref_bg: tuple[int,int,int] | None = None, n: int = 1)
    -> list[bytes]`：
    1. `w, h = target_wh`；`pool_name, size = _route(w, h)`；`pool = _pool(pool_name)`。
    2. `try: items = pool.run(lambda cred: _request_once(cred, prompt, size, ref_images, ref_bg, n))`。
    3. `except ModerationBlocked: raise`（不降级）。
    4. `except AIGenerationError:` 若 `pool_name == "hd"`：降级——
       `fallback_size = _nearest_official_size(w, h)`；
       `items = _pool("1k").run(lambda cred: _request_once(cred, prompt, fallback_size, ref_images, ref_bg, n))`
       （这次失败就正常向上抛 `AIGenerationError`）；若 `pool_name == "1k"`：直接 `raise`
       （不升级）。
    5. 对 `items` 每张字节：`Image.open(io.BytesIO(b)).convert("RGBA")`，若
       `im.size != (w, h)` 则 `im.resize((w, h), Image.Resampling.LANCZOS)`，重新编码
       `im.save(buf, format="PNG")` 取 `buf.getvalue()`。返回 resize 后的 PNG bytes 列表。
  - `def generate(prompt: str, target_wh: tuple[int,int], *, ref_images=None, ref_bg=None)
    -> bytes`：`return generate_many(prompt, target_wh, ref_images=ref_images,
    ref_bg=ref_bg, n=1)[0]` 的薄封装。
- [3] 新增 `tests/test_ai_providers_openai_image.py`：覆盖——
  1. `_route` 分流表：`(1024,1024)→("1k","1024x1024")`、`(1024,1536)→("1k","1024x1536")`、
     `(800,1200)→("1k","1024x1536")`、`(1290,2796)→("hd", canvas_to_size(1290,2796))`、
     `(2048,2048)→("hd", canvas_to_size(2048,2048))`。
  2. mock `httpx.Client.post` 验证 1K 目标请求走 `OPENAI_IMAGE_1K_*` 凭据、HD 目标走
     `OPENAI_IMAGE_HD_*` 凭据（两组凭据用不同 fake key 区分，断言请求 header 的
     `Authorization` 用了对应池的 key）。
  3. HD 全站失败（mock 全部请求抛异常）后自动降级到 1K 池成功，返回值 resize 回原始
     `target_wh`。
  4. 1K 全站失败直接抛 `AIGenerationError`，不去 HD 池（mock 断言 HD 池未被调用）。
  5. moderation 命中立即抛 `ModerationBlocked`，不降级不重试。
  6. 出图 resize：mock 返回一张与 `target_wh` 不同尺寸的图，断言最终 bytes 解码后
     `.size == target_wh`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_openai_image.py` 全绿
- `.venv/bin/python -m pytest tests/test_ai_providers_errors.py tests/test_ai_providers_relay_pool.py tests/test_ai_providers_openai_image.py` 全绿（无回归）
- `.venv/bin/python -c "import config; assert config.OPENAI_IMAGE_MODEL == 'gpt-image-2'"` 通过

## 执行摘要
`config.py`：`OPENAI_IMAGE_MODEL` 默认值改为 `gpt-image-2`；新增
`OPENAI_IMAGE_1K_API_KEY[_2|_3]`/`_API_BASE[_2|_3]` 与
`OPENAI_IMAGE_HD_API_KEY[_2|_3]`/`_API_BASE[_2|_3]`（各 3 对，无默认值）；旧的
`OPENAI_IMAGE_API_KEY`/`_API_BASE`/`_2`/`_3` 原样保留未删（供尚未迁移的
`core/openai_image_client.py` 继续用，189/199 再清理）。

新增 `core/ai_providers/openai_image.py`：`_OFFICIAL_SIZES` 三档常量；
`_nearest_official_size`/`_route`（按 5 个规格例子验证：`(1024,1024)→1k`、
`(1024,1536)→1k`、`(800,1200)→1k(1024x1536)`、`(1290,2796)→hd`、
`(2048,2048)→hd`）；`canvas_to_size`（逐字搬自
`demo/collage_poster/providers/openai_image.py`，未改协议常量）；`_pool(name)` 懒加载
`RelayPool`（每次调用重读环境变量）；`_request_once`（有 ref 走 `/images/edits`，否则
`/images/generations`，moderation 关键词命中抛 `ModerationBlocked`，其余异常/空图抛
普通 `Exception`/`RuntimeError` 交 `RelayPool` 判重试）；`generate_many`/`generate`
（路由到对应池，HD 全站失败降级到 1K 池最近档重试，1K 失败不升级，出图后统一
`resize` 回精确 `target_wh` 再编码 PNG）。**未实现** relay 比例兼容开关（按计划不继承）；
**未接入** wire 调试追踪 hook（留给 191 需要时再加）。

新增 `tests/test_ai_providers_openai_image.py`（10 例，`autouse` fixture 把
`RelayPool` 的指数退避 `time.sleep` 打成空操作以保持测试快且确定）：`_route` 分流表
5 例参数化、1K/HD 走不同凭据、HD 耗尽降级 1K 并 resize 回目标尺寸、1K 耗尽不升级
HD、moderation 立即抛不重试、任意来源图片都 resize 回 `target_wh`。

验收结果：`tests/test_ai_providers_openai_image.py` 10 passed；无回归三件套合计
23 passed；`config.OPENAI_IMAGE_MODEL == 'gpt-image-2'` 断言通过。
