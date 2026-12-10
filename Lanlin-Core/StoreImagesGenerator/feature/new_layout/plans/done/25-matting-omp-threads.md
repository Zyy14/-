---
id: 25-matting-omp-threads
title: 抠图限制推理线程数（OMP_NUM_THREADS）削掉 CPU 尖峰
depends_on: []
max_retries: 3
---

## 背景 / 目标
rembg/onnxruntime 推理默认会吃满所有核（实测单次抠图 CPU ~186%、24 线程），在
16GB 且长期接近满载的机器上，这个 CPU 尖峰 + 同时的内存/换页抖动是「生成抠图时
整机卡顿」的主因之一。本 plan 给推理线程数加一个可配置上限，从源头削掉 CPU 尖峰，
代价是单张抠图略慢一两秒。只动 rembg 后端，不改业务出图逻辑、不改 BFS 路径。

参考事实：
- rembg 的 `new_session`（rembg 2.0.76）会读环境变量 `OMP_NUM_THREADS`，若存在则把
  `sess_opts.inter_op_num_threads` 与 `intra_op_num_threads` 都设成该值。
- 唯一碰 rembg 的入口是 `core/matting.py:_session()`（`@lru_cache(maxsize=1)` 进程级单例），
  贴图走 BFS 不受影响。
- 线程数必须在「构造 InferenceSession 之前」就定下来，session 一旦建好不可改。

## 具体改动点
- [1] 改 `config.py`：在 `MATTING_MAX_SIDE`（约 144 行）之后新增配置
  `MATTING_NUM_THREADS = int(os.environ.get("MATTING_NUM_THREADS", "0") or 0)`，
  加注释说明：0 = 不限制（沿用 onnxruntime 默认占满核）；>0 = 限制 rembg 推理的
  inter/intra op 线程数，用于削 CPU 尖峰、缓解整机卡顿，仅 MATTING_BACKEND=rembg 生效。
  默认值给 0 保持现状（不改变现有行为），由用户按机器调（建议物理核的一半）。
- [2] 改 `core/matting.py:_session()`：在 `from rembg import new_session` 之后、调用
  `new_session(model)` 之前，读 `config.MATTING_NUM_THREADS`，若 >0 则
  `os.environ.setdefault("OMP_NUM_THREADS", str(n))`（用 setdefault 不覆盖用户已显式设的值），
  并 log 出实际生效的线程数。补充模块顶部 `import os`（若未导入）。保持「失败回退 BFS」
  契约不变——本步不引入任何会抛错中断的逻辑。
- [3] 更新 `core/matting.py` 模块 docstring 与 `_session()` docstring，说明线程数治理这一项
  及其与 CPU 尖峰/卡顿的关系，与 MATTING_MAX_SIDE 的内存治理并列描述。

## 验收标准
- `.venv/bin/python -m pytest tests/test_model_gen.py tests/test_model_backend.py -q` 全绿
  （抠图后端相关测试不回归）。
- `.venv/bin/python -c "import config; print(config.MATTING_NUM_THREADS)"` 能打印出配置值（默认 0）。
- 设 `MATTING_NUM_THREADS=4` 跑一次真实抠图（或现有抠图测试），用 `ps -o pid,%cpu,command`
  观察该 python 进程抠图瞬间 CPU 占用明显低于不限制时的 ~186%；出图结果与限制前一致。

## 执行摘要
所有步骤完成，验收通过。

**做了什么**：给 rembg 抠图推理线程数加了可配置上限 `MATTING_NUM_THREADS`，从源头削 CPU 尖峰。

**改了哪些文件**：
- `config.py`：新增 `MATTING_NUM_THREADS`（默认 0=不限制）。
- `core/matting.py`：`_session()` 在建 session 前 `setdefault OMP_NUM_THREADS`、补 `import os`，更新模块与 `_session` docstring。

**验收结果**：
- 抠图后端测试 `tests/test_model_gen.py tests/test_model_backend.py` → 36 passed，无回归。
- `config.MATTING_NUM_THREADS` 打印 0。
- 真实抠图 CPU 实测：`=2` 时进程峰值从 ~397% 降到 203.6%（腰斩），出图一致、耗时略增，符合预期。一个值得记下的发现：本机 8 核默认峰值已 ≈400%（≈4 核），所以设 `=4` 撞默认值看不出变化，需设到默认峰值核数以下才显效——已写进执行摘要供调参参考。
