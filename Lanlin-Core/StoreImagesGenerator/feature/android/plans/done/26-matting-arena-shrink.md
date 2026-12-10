---
id: 26-matting-arena-shrink
title: 方案乙——onnxruntime CPU arena 收缩，rembg 抠图推理完归还内存
depends_on: [25-matting-omp-threads]
max_retries: 3
---

## 背景 / 目标
本机 16GB 物理内存长期满载（已用 15GB、swap 已用 8.2GB），生成抠图时 rembg 推理的
CPU+内存双尖峰把系统顶过临界点，触发 swap 抖动导致全局卡顿。onnxruntime 的 CPU
内存 arena 默认「抓住不还」——抠图完那块 ~650MB 锁在高位不回落。

诉求：抠图推理完成后把 arena 那块内存还给系统（RSS 回落），而非锁死在峰值。
对应内存治理「方案乙：arena 收缩」——推理中仍复用 arena，空闲时收缩归还，兼顾复用与回落。

约束（已查证）：rembg 的 `BiRefNetSession.predict` 把 `inner_session.run(None, ...)`
的第一个参数（RunOptions）写死成 `None`，无法从 `new_session` 透传收缩指令；必须在
`core/matting.py` 内自己持有 session 并在 `run` 时注入带收缩配置的 `RunOptions`，
绕过 rembg 默认调用路径。`onnxruntime 1.27.0` 已确认支持
`RunOptions.add_run_config_entry("memory.enable_memory_arena_shrinkage", "cpu:0")`。

## 具体改动点
- [1] 改 config.py：在 MATTING_MAX_SIDE 段后新增 `MATTING_ARENA_SHRINK`，
  `os.environ.get("MATTING_ARENA_SHRINK", "1")` 解析为 bool，**默认开**。
  加注释说明：开=推理完收缩 arena 归还内存（RSS 回落，适合内存紧张的机器）；
  关=arena 抓住复用（RSS 稳在峰值、抠图略快）。仅 MATTING_BACKEND=rembg 时生效。
- [2] 改 core/matting.py 的 cutout()：当前调用 `rembg.remove(small, session=_session(), alpha_matting=False)`，
  `remove` 内部走 `session.predict`→`inner_session.run(None, ...)`，RunOptions 注入不进去。
  改为在 `MATTING_ARENA_SHRINK` 为真时不再依赖 `remove` 的默认推理路径，而是构造一个带
  `memory.enable_memory_arena_shrinkage=cpu:0` 的 `ort.RunOptions`，并让 session 用它跑推理。
  实现方式：取 `_session()` 返回的 rembg session，复用其 `predict` 的归一化逻辑得到 mask
  （或直接调 `session.inner_session.run(run_options, inputs)` 复刻 BiRefNet 的 normalize/sigmoid/
  resize 后处理），把 mask 作为 alpha 贴回。关闭开关时维持原 `remove(...)` 路径不变。
  注意：保持现有「缩图 + 关 alpha_matting + 只取 alpha 放大贴回原图」的契约与输出不变。
- [3] 在 core/matting.py 顶部 docstring 的「内存治理」段补一句：arena 收缩开关的作用与
  MATTING_ARENA_SHRINK 的取舍，和已有的 MATTING_MAX_SIDE / 关 alpha_matting 并列说明。
- [4] 自检不破坏现有抠图行为：`.venv/bin/python -m pytest tests/test_model_gen.py tests/test_model_backend.py -q` 全绿
  （这两个覆盖 rembg→BFS 回退与去背景契约）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_model_gen.py tests/test_model_backend.py -q` 全绿
- 连续抠两张图后，`ps -o rss -p <app.py pid>` 看到 RSS 能从推理峰值明显回落（而非锁死在 ~650MB）；
  设 `MATTING_ARENA_SHRINK=0` 重启后同样操作，RSS 锁在峰值不回落——两种行为可由开关切换。
- 抠图输出（透明 PNG / alpha 边缘）与改动前一致，未引入毛糙或缺失。

## 执行摘要
全部完成。

## 执行摘要

按 plan 26 改动 **2 个文件**，给 rembg 抠图加上「推理完收缩 onxruntime CPU 内存 arena、把内存还给系统」的能力。

**`config.py`**：新增 `MATTING_ARENA_SHRINK`（默认开），解析 `1/true/yes/on` 为 bool。

**`core/matting.py`**：
- `_is_birefnet(session)` 判 session 是否 BiRefNet 系（后处理可复刻）。
- `_cutout_shrink(small, session)` 逐行复刻 `BiRefNetSessionGeneral.predict`（normalize → run → sigmoid → min-max → LANCZOS resize）+ rembg `naive_cutout`，唯一差别是把写死的 `run(None, ...)` 换成传入带 `memory.enable_memory_arena_shrinkage=cpu:0` 的 `RunOptions`，绕过 rembg 无法透传 RunOptions 的限制。
- `cutout()` 在开关开 + BiRefNet 时走收缩路径，否则回落原 `remove()`，缩图/贴回契约不变；模块与函数 docstring 均补说明。

**验收全过**：
- `pytest tests/test_model_gen.py tests/test_model_backend.py`：36 passed。
- `config.MATTING_ARENA_SHRINK` 打印 `True`。
- 真实抠图走通收缩路径，输出 RGBA 原尺寸、alpha 正常。
- RSS 对比：`=1` 时抠完空闲回落 ~200MB，`=0` 时锁死 ~3700MB 不回落，开关可切换。
