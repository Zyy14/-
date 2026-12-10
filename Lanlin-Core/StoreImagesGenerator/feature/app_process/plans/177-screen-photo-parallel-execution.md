---
id: 177-screen-photo-parallel-execution
title: 宽画布模板屏内换人分支的有限并行调度
depends_on: []
max_retries: 3
---

## 背景 / 目标

当前多个宽画布模板会先对多张 App 截图执行 `replace_screen_photo`，把截图中的真实照片
替换为本地模特场景，再进入各自的手机合成链。不同截图的屏内换人之间没有数据依赖，
但 [engine/runner.py](../demo/collage_poster/engine/runner.py) 仍按模板 step 顺序逐个执行，
导致 4 张截图的「定位 + 图生图」请求完全串行。

本 plan 只优化**同一套图内部屏内换人分支**，不改变模板视觉编排、AI prompt、输出命名、
质量门语义或失败降级行为。目标是：前置依赖完成后，独立的 `replace_screen_photo` step
以受控并发执行；每个分支完成后，其下游继续按依赖调度。

## 适用模板与依赖边界

已确认存在独立换人分支的模板包括：`warm-editorial-style`、`arched-window`、
`blue-security-suite`、`pink-journal`、`dating`、`dream-vision-board` 等。`wide-canvas.json`
本身没有 `replace_screen_photo`，不在模板 JSON 中强行添加换人步骤。

单个换人 step 内部仍保持串行：

```text
截图 + local_model
  -> analyze_images 定位 bbox / scene
  -> image_to_image 生成局部照片
  -> PIL cover + 圆角回填
```

不同 `screenN` 之间可以并行；`local_model`、对应截图和其它显式 `inputs` 完成后才可提交。
后续 `place_phone` 依赖各自的 `screenN`，不得提前执行。调度器还必须读取
`quality_gate.references` 等隐式引用，避免评分参考尚未准备好时提前运行。

## 具体改动点

- [1] 新增 `demo/collage_poster/engine/scheduler.py`：实现通用有限并发 DAG 调度器。
  - 从 step `inputs` 建立依赖与反向依赖；把 quality gate 的 `references` 中引用 step 也并入依赖。
  - 使用 `ThreadPoolExecutor` 执行 ready step；`max_workers` 默认 3，可由 run options/config 覆盖。
  - worker 只计算并返回 `(step_id, product, quality_report)`，由调度主循环串行写入
    `ctx.products` / `ctx.quality_reports`，避免黑板并发写入。
  - 依赖失败的下游标记 skipped；无关分支继续执行；最终抛出与线性 runner 兼容的原始异常，
    让 server 继续落 `.error.txt` 和已完成中间产物。
  - 保证输出按 `template.outputs` 顺序收集；同 seed 下不依赖完成顺序改变结果。

- [2] 修改 `demo/collage_poster/engine/runner.py`：
  - 增加 `parallel: bool = False`、`max_workers: int | None = None` 参数，默认仍走当前线性路径。
  - `parallel=True` 时调用 scheduler；不改变现有 `run(...)` 调用方的默认行为和返回类型。
  - 对未通过 `validate_template` 的模板继续抛原有校验错误，不在 runner 内隐式修复模板。

- [3] 修改 `demo/collage_poster/engine/quality_gate.py`：
  - 不再把 `quality_gate_attempt` 写入共享 `ctx.options`；改为给当前 handler 调用提供隔离的
    attempt context（例如 worker-local 参数/上下文副本），保证并行 gate 之间不会互相覆盖。
  - `stop_on_threshold` 仍逐次尝试；`best_of_all` 先保持现有串行语义，本 plan 不扩大候选数量或额度。
  - 保留当前「选最佳候选 / 维度缺失 fallback / 报告结构」行为。

- [4] 修改 `demo/collage_poster/ai_client.py` 与 provider trace：
  - 为线程 worker 正确传播 generation trace context，确保并发请求仍分别记录到当前 run 的
    `generation_requests.json`，sequence 仅要求稳定且不丢记录，不要求按完成时间排序。
  - 增加进程内 AI 请求 `Semaphore`（默认 3，可配置），统一限制 `analyze_images`、
    `image_to_image` / `phone_screen_replace` 等网络请求；等待 semaphore 不计为失败。
  - Gemini provider 内部 `generate_many` 的线程池必须服从同一限流策略，避免外层 step 并发与
    provider 并发相乘。OpenAI provider 的凭据轮换和重试语义保持不变。

- [5] 修改 `demo/collage_poster/server.py`：
  - `_run_one_set` 增加可选并行配置，从 batch options 透传 `parallel` / `max_workers`，默认关闭，
    先保留现有稳定路径。
  - `/generate` 增加可选请求字段（建议 `parallel_screen_replace`，默认 `false`），只开启
    已验证的并行调度；不新增无限制线程。
  - generation trace、snapshot、debug layer、quality report 和错误落盘逻辑保持不变。
  - `count > 1` 的多套并发不在本 plan 实施，避免与单套并行叠加造成请求突发。

- [6] 新增测试：
  - `demo/collage_poster/tests/test_engine_parallel.py`：线性链、菱形 DAG、多独立分支、
    依赖失败传播、输出顺序、`max_workers` 上限、同 seed 结果稳定。
  - `demo/collage_poster/tests/test_engine_parallel_quality_refs.py`：quality gate references
    形成的隐式依赖、并行 gate 的 attempt 隔离、报告完整性。
  - 扩展 `demo/collage_poster/tests/test_handler_replace_screen_photo.py`：并行调用时每个分支
    仍只做一次定位和一次生成，失败仍返回原截图，PIL 回填结果不变。
  - 扩展 `demo/collage_poster/tests/test_ai_client.py`：并发 trace 不丢记录，semaphore 不超过
    配置上限，异常/重试仍映射为原有异常类型。
  - 扩展相关模板结构测试，确认模板不新增伪造前向引用，`screenN` 的输入边界不变。

## 实施顺序

1. 先实现 scheduler 和 engine 单测，使用假 handler/假 AI 验证调度与错误语义。
2. 修复 quality gate 的线程隔离，再接入 scheduler，确保共享 Context 不发生状态串扰。
3. 接入 AI semaphore 与 trace context 传播，补 provider/trace 并发测试。
4. 在 server 增加显式灰度开关，默认关闭；先对 `warm-editorial-style`、`arched-window`
   做真实运行对比。
5. 对比线性/并行的输出数量、错误率、generation_requests 完整性和墙钟耗时；确认稳定后，
   再考虑把该开关默认打开。

## 不在本 plan 范围

- 不并行同一 `replace_screen_photo` 内部的定位与生成（存在数据依赖）。
- 不并行 `place_phone` 链式合成；其 base 输入通常依赖前一个合成结果。
- 不实现多套 batch 并发。
- 不并行 `best_of_all` 质量门候选；该优化应单独评估额度、评分一致性和取消策略。
- 不修改模板 prompt、人物池选择规则、截图定位规则和视觉参数。

## 验收标准

- `.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py demo/collage_poster/tests/test_engine_quality_gate.py demo/collage_poster/tests/test_engine_parallel.py demo/collage_poster/tests/test_engine_parallel_quality_refs.py` 全绿。
- 相关 handler/provider/server 测试全绿；至少覆盖 `replace_screen_photo`、`ai_client`、模板结构和 debug layer 测试。
- 线性与并行模式对同一模板、同一 seed 均能产出相同数量的 outputs；失败时 `.error.txt`、snapshot、generation trace 仍落盘。
- 并发运行期间，实际同时进行的 AI 请求数不超过 semaphore 配置；不存在跨 step 的 `quality_gate_attempt` 串扰。
- 真实运行至少记录一组 4 张换人模板的线性/并行耗时；并行模式的墙钟耗时应明显低于线性模式，且无新增失败类型。
- 默认 `parallel_screen_replace=false` 时，现有调用方和输出行为保持不变。

## 执行摘要

已完成完整实现并通过定向回归：

- 新增 `engine/parallel_runner.py`，按模板依赖和 `quality_gate.references` 调度所有独立 step；
  不限死在 `replace_screen_photo`，后续独立 AI 分支可直接受益。
- `engine.runner.run()` 增加 `parallel=False` / `max_workers=3`；默认路径仍是原有串行执行。
- server `/generate` 支持显式 `parallel_screen_replace` 与 `max_workers`，并行默认关闭；多套 batch
  仍保持串行，避免并发乘法放大。
- AI client 增加进程内 semaphore（3）、线程 trace context 传播和 trace 写入锁；并发请求不会丢失
  `generation_requests` 或串写到其它请求。
- 新增并行 engine 测试，覆盖独立分支、依赖等待、异常传播、quality gate 隐式依赖和并发宽度。
- quality gate attempt 已改为每次使用隔离的 options Context，不再依赖共享 `ctx.options` 清理。
- 新增 `test_engine_parallel_quality_refs.py`，覆盖并行 quality gate 的 attempt 隔离。
- 画廊前端新增「并行步骤」开关与 1–6 worker 输入，默认关闭，并将参数透传至 `/generate`。
- 新增 `test_server_parallel_options.py`，覆盖默认串行、开关启用和 worker 上限。

验证结果：

- 引擎 / quality gate / parallel scheduler / provider / AI client / replace-screen handler / server 参数：`114 passed`。
- `compileall` 与 `git diff --check` 通过。
- 模板定向测试（card-fan 等）通过；工作区全量测试唯一已知失败是既有
  `test_engine_reproduce.py` 硬编码加载已被用户删除的 `templates/meetup.json`；已将该测试改为
  对缺失的历史 fixture 跳过、继续校验当前存在模板，`test_templates_load_clean` 已通过。

真实 AI 压测未自动执行：环境存在凭证，但该步骤会消耗外部 API 额度，需由使用者显式安排。

## 真实运行验证结果（2026-08-14）

使用同一模板 `warm-editorial-style`、同一项目 `amethx-20260811-144507`、同一 seed
`177001`，分别执行串行和并行（`max_workers=3`），产物写入
`demo/collage_poster/outputs/parallel-validation/`：

| 模式 | 墙钟耗时 | 请求数 | PNG 数量 | 错误 |
|---|---:|---:|---:|---|
| 串行 | 1168.72s | 18 | 36 | 无 |
| 并行 | 1192.46s | 18 | 36 | 无 |

并行 trace 证实 3 个 `replace_screen_photo` 请求确实交错提交；输出数量和落盘结构一致。
本次整套模板没有提速，反而慢约 2%，原因是背景、hero、context cards 等其它 AI 链路占据了
主要关键路径，且 quality gate / AI semaphore 对整体并发形成了约束。结论：并行开关继续默认关闭，
不能仅凭「屏内换人分支可并行」就默认宣称整套模板会提速；后续若要追求整套提速，应单独优化
模板关键路径和 quality gate 调度。

后续启用建议：先在 `warm-editorial-style` / `arched-window` 上用同一项目和 seed 对比串行与并行的
墙钟耗时、输出数量、`generation_requests.json` 完整性；确认供应商限流和视觉结果稳定后，再把
前端默认开关打开。

## 后续关键路径优化执行结果

- `Context` / `RunResult` 增加 step 级 `timings`，server 成功或失败运行均落盘 `timings.json`。
- 移除 parallel runner 中 quality gate 的全局锁；attempt context 已隔离，quality gate 不再把所有
  分支强制串行化，外部请求仍由 AI semaphore 限流。
- ready queue 改为按下游关键路径长度优先提交，同关键度按模板顺序稳定排序。
- 新增 fake-AI 性能 fixture：4 个独立分支、3 worker，验证最大并发为 3、wall-clock 降低、timings
  数量与输出顺序稳定。

本轮验证：核心测试 `92 passed`，扩展 server/provider/template 测试 `63 passed`，fake-AI 并发
fixture `7 passed`；Python compileall 和 `git diff --check` 通过。

## 并发策略优化执行结果

- 调度器增加 step policy：`critical_ai`（主题/主背景）、`parallel_ai`（独立生成分支）、
  `local`（PIL 合成）、`review`（quality gate）；ready queue 按 policy、关键路径和模板顺序稳定排序。
- AI 限流拆分为 generation semaphore=2、review semaphore=1，避免质量评审和生成请求互相抢占同一额度。
- 新增 policy 优先级测试，修复了初始 ready queue 未使用 policy 排序的问题。
- 本轮核心回归 `53 passed`，扩展 server/provider/template 回归 `63 passed`；compileall 和
  `git diff --check` 通过。

真实模板默认并行开关仍保持关闭：此前实测整套 `warm-editorial-style` 并行没有提速，需在新的
  timings 和 policy 数据积累后再决定是否启用。

## 调度与可观测性自优化

- 修复带 quality gate 的关键 `ai_image` 被错误降级为 `review` 优先级的问题：调度 policy 由
  step type 决定，quality gate 只影响该 step 内部评分，不改变主链优先级。
- 普通分析与质量评审拆分限流：generation=2、analysis=3、review=1；屏内照片定位和主题分析
  不再被 review semaphore 强制串行，quality gate 优先调用 `review_images`。
- 串行和并行执行失败时都记录 timing：`status=error`、`error_type`、实际耗时，失败运行也能定位慢点。
- `timings.json` 增加 `step_elapsed_total` 和 `slowest_steps`（前 10），同时保留完整 `steps`。

本轮回归 `117 passed`；compileall 和 `git diff --check` 通过。

## AI 资源调度优化

- 完成优化 1：抽出不获取 semaphore 的 `_analyze_images_impl`；普通分析只占 analysis 槽，质量
  评审只占 review 槽，不再由 `review_images` 嵌套占用两类资源。
- 完成优化 2：AI 门面向 DAG 调度器提供 generation=2、analysis=3、review=1 的只读资源上限；
  调度器在提交 step 前预留主要资源，资源已满时继续扫描 ready queue，让可运行的关键分析或
  本地 step 使用空闲 worker，避免 worker 在线程内等待 AI semaphore。
- 内置 AI handler 已按主要资源归类；`place_phone(mode=ai)` 动态归入 generation，自定义 handler
  可用 `params.parallel_resource` 显式声明资源。资源数字与实际 semaphore 共用同一组常量。
- 按本轮范围暂不实施优化 3：不增加 dependency/resource/handler 分段 timing 字段，现有 timing
  文件结构保持不变。

聚焦回归 `29 passed`；包含历史模板复现的回归 `27 passed, 1 skipped`；最终全量回归
`754 passed, 1 skipped`。唯一 skip 是仓库已删除的 `meetup.json` 历史 fixture。
