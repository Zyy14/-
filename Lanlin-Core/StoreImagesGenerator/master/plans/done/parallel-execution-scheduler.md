# collage_poster 并行执行调度器设计

## 一、现状与痛点

当前 `engine/runner.py` 是纯线性执行：
```python
for step in template["steps"]:
    product = handler(ctx, resolve_inputs(step, ctx), params)
    ctx.put(step_id, product)
```

痛点：
1. **AI 调用密集时串行等待时间长**：4 张图各自走 `build_prompt` → `ai_image`，当前是一张跑完再跑下一张，实际上这 4 组可以同时发起
2. **模板 steps 顺序必须严格手工排**：违反依赖关系会在运行时报错，调整顺序容易出错
3. **无法提前跑独立 step**：`load_asset` / `analyze_theme` 等不依赖任何人的 step 本可以一开始就发起，但当前也得排队

## 二、方案：DAG 自动调度 + 线程池并行

### 2.1 核心思路

模板的 `inputs` 关系已经是 DAG（schema 禁止了前向/自/环引用），只需在执行层加调度器：
1. **构建依赖图**：扫描 steps，记录每个 step 依赖谁、被谁依赖
2. **拓扑调度**：维护 `ready_queue`（所有依赖都满足的 step），用线程池并行执行
3. **动态更新**：step 完成后，检查下游 step 是否 ready，ready 的立即提交
4. **结果确定性**：同 seed 同结果，RNG 派生不依赖执行顺序（已满足，seed 在 ctx 构造时确定）

### 2.2 架构分层

```
┌─────────────────────────────────────────────────┐
│  run(template, ..., parallel=True)              │  ← API 层：向后兼容，默认 False 保持线性
├─────────────────────────────────────────────────┤
│  ParallelScheduler                              │  ← 调度层：构建 DAG、管理线程池、追踪完成状态
│  · build_dag(steps) -> {id: StepNode}          │
│  · submit_ready() -> list[Future]               │
│  · on_step_done(step_id, result) -> new_ready  │
├─────────────────────────────────────────────────┤
│  ThreadPoolExecutor                             │  ← 执行层：IO 密集用线程池（GIL 不挡 IO）
│  · submit(_run_step, step, ctx) -> Future      │
├─────────────────────────────────────────────────┤
│  handler(ctx, inputs, params) -> product        │  ← handler 层：完全透明，不感知并行
└─────────────────────────────────────────────────┘
```

### 2.3 数据结构

```python
@dataclass
class StepNode:
    """DAG 中的一个节点"""
    step_id: str
    step_type: str
    params: dict
    input_ids: list[str]           # 依赖的 step id 列表
    pending_deps: set[str]         # 尚未完成的依赖（动态减少）
    downstream: list[str]          # 依赖本 step 的下游 id 列表
    future: Future | None = None   # 提交后的 Future 对象
```

### 2.4 执行流程

```
1. 构建 DAG
   for step in template["steps"]:
       node = StepNode(...)
       node.pending_deps = set(step.inputs)  # 初始依赖集
       for dep_id in step.inputs:
           dag[dep_id].downstream.append(step.id)

2. 初始化 ready_queue
   ready = [node for node in dag.values() if not node.pending_deps]

3. 提交首批 ready step
   for node in ready:
       future = executor.submit(_run_step, node, ctx)
       node.future = future
       future.add_done_callback(lambda f, nid=node.id: on_done(nid, f))

4. 回调驱动后续调度
   def on_done(step_id, future):
       result = future.result()  # 可能抛异常
       ctx.put(step_id, result)
       
       # 通知下游：我完成了
       for downstream_id in dag[step_id].downstream:
           down_node = dag[downstream_id]
           down_node.pending_deps.remove(step_id)
           if not down_node.pending_deps:  # 依赖全满足
               submit(down_node)  # 立即提交

5. 等待全部完成
   for node in dag.values():
       node.future.result()  # 阻塞到完成，遇异常抛出
```

### 2.5 错误处理

**单 step 失败的影响范围**：
- 失败的 step 自身：Future.result() 抛异常
- 依赖它的所有下游 step：标记为 `skipped`，不提交、不阻塞其他分支
- 其他独立分支：不受影响，继续执行

实现：
```python
def on_done(step_id, future):
    try:
        result = future.result()
        ctx.put(step_id, result)
        # 通知下游...
    except Exception as e:
        # 标记失败
        dag[step_id].error = e
        # 递归标记所有下游为 skipped
        def _mark_skipped(nid):
            dag[nid].skipped = True
            for ds in dag[nid].downstream:
                _mark_skipped(ds)
        for ds in dag[step_id].downstream:
            _mark_skipped(ds)
```

### 2.6 向后兼容

API 层加可选参数：
```python
def run(template, shared, *, parallel: bool = False, max_workers: int = 4, ...):
    if not parallel:
        return _run_sequential(template, shared, ...)  # 现有线性逻辑
    else:
        return _run_parallel(template, shared, max_workers, ...)
```

## 三、实际收益预估（以 card-fan 为例）

card-fan 模板的关键路径：
```
analyze_theme (AI)
    ↓
gen_theme_photos (AI, n=4 张一次请求)
    ↓
photo_collage (PIL)
    ↓
四张图各自分支（可并行）:
    add_frame → gen_layer (AI) → overlay_layer → overlay_foreground (AI) → bottom_mask
```

**当前线性执行**：
- analyze_theme: ~3s
- gen_theme_photos: ~5s
- photo_collage: ~0.2s
- 每张图: add_frame(0.1s) + gen_layer(4s) + overlay_layer(0.1s) + overlay_foreground(4s) + bottom_mask(0.1s) ≈ 8.4s
- 四张串行: 8.4s × 4 = 33.6s
- **总计: 3 + 5 + 0.2 + 33.6 ≈ 42s**

**并行执行**（4 线程池）：
- analyze_theme: ~3s
- gen_theme_photos: ~5s
- photo_collage: ~0.2s
- 四张并行: ~8.4s（同时发起，墙钟时间等于最慢那张）
- **总计: 3 + 5 + 0.2 + 8.4 ≈ 17s**

**收益: 42s → 17s，提速 2.5 倍**

## 四、实施计划

### 4.1 第一阶段：核心调度器（不改 API）
1. 新增 `engine/scheduler.py`：实现 `ParallelScheduler` 类
2. 新增 `engine/parallel_runner.py`：实现 `_run_parallel()`
3. 修改 `engine/runner.py`：在 `run()` 里加 `if parallel` 分支
4. 单测：`tests/test_parallel_scheduler.py`
   - 测依赖图构建
   - 测简单 DAG（线性链、菱形依赖、多分支）
   - 测错误传播（单 step 失败、下游跳过、其他分支继续）

### 4.2 第二阶段：集成到 server.py
1. `/generate` 端点加可选参数 `parallel: bool`
2. 前端画廊 UI 加勾选框「并行执行」
3. 默认关闭（向后兼容），用户手动开启验证

### 4.3 第三阶段：可视化进度（可选）
1. 调度器暴露实时状态：`{pending: [...], running: [...], done: [...], failed: [...]}`
2. 新增 `/progress/<batch_id>` 端点，返回当前 DAG 执行状态
3. 前端轮询展示（哪些 step 在跑、哪些在等、哪些完成）

## 五、风险与缓解

### 5.1 Handler 非纯函数的风险
**风险**：如果某个 handler 内部就地修改 ctx 或 inputs（而非返回新对象），并行执行可能踩数据竞争。

**缓解**：
1. 现有 handler 审查：我看了 `place_phone` / `overlay_layer` / `gen_title` 等关键 handler，都是 `base.convert("RGBA")` 创建新图、`Image.alpha_composite` 返回新图，符合纯函数约定
2. 文档约束：在 `HANDLERS.md` 里明确「handler 必须是纯函数、不得就地修改 inputs」
3. 测试保护：并行跑完的结果必须与线性跑的结果像素级一致（同 seed 比对）

### 5.2 线程池大小
**风险**：线程开太多会增加上下文切换开销，开太少发挥不出并行度。

**缓解**：
1. 默认 `max_workers=4`（经验值，多数模板的并行分支 ≤4）
2. 可配置：`run(..., max_workers=N)`
3. 后续可根据模板 DAG 的宽度（最大并行度）自动调整

### 5.3 AI 接口限流
**风险**：同时发起多个 AI 请求可能触发第三方 API 的并发限流。

**缓解**：
1. 并发数由 `max_workers` 控制，不会无限制发起
2. AI client 内部已有重试逻辑（`ai_client.py`），限流 429 会自动重试
3. 用户可按需调低 `max_workers`

## 六、待确认问题

1. **并行执行是否默认开启？**  
   我建议默认 `False`（保持线性行为），画廊 UI 加勾选框让用户手动开启。稳定后再考虑默认开启。

2. **线程池 vs 进程池？**  
   AI 调用是 IO 密集（网络请求），线程池就够。PIL 操作虽然是 CPU 密集，但占比小（< 10%），GIL 影响不大。如果后续发现 PIL 成瓶颈，再考虑混合池（AI 用线程、PIL 用进程）。

3. **是否需要「仅并行 AI 调用」模式？**  
   即：只有 `ai_image` / `analyze_theme` 等 AI step 才并行，PIL step 仍串行。这样实现简单、风险低，但收益也有限。

4. **wide-canvas 这种链式修改底图的模板，并行空间在哪？**  
   - 当前模板：`bg → stack → bg1 → sticker → bg2 → p2 → p3 → t0 → t1 → t2 → t3 → tiles`，确实是串行链条
   - 但 `stack` / `sticker` 这两个 `gen_layer` 可以并行（它们都只依赖 bg，互不依赖）
   - 如果把四个 `gen_title` 改成先各自渲染到独立透明层、最后一次性 composite，就能四个并行

你觉得这个方案如何？我先确认方向对不对，再开始写代码。
