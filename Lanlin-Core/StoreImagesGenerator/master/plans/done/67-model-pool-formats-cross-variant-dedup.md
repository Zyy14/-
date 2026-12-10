---
id: 67-model-pool-formats-cross-variant-dedup
title: 扩模特池支持多图片格式（png/jpg/jpeg/webp）+ 一个项目多套图跨方案共享去重记忆
depends_on: []
max_retries: 3
---

## 背景 / 目标

用户反馈：**上架图右下角模特来来去去就那几个人**。读代码确认两处根因（问题 1a + 1b）：

- **1a 池子被砍半**：`core/prompt_builder.py:_model_refs` 用 `glob("assets/{gender}_models/*.png")`，
  **只认 `.png`**。实际素材里女性池有 33 张 `.jpg` 被完全忽略（可用 20 png / 实有 53），
  男性池 8 张 `.jpg` 被忽略（可用 10 png / 实有 18）。可用池不到一半。
- **1b 跨方案无去重记忆**：`app.py:_generate_product_images` 每个 variant **独立**调
  `allocate_model_refs`，只保证「单套 4 页内不重复」；一个项目生成多套（variants>1）时，
  套与套之间用同一个全局 `random`、无共享「已用过哪些」的记忆，导致跨套/跨方案撞脸。

目标：把模特池扩成支持常见图片格式（png/jpg/jpeg/webp，大小写不敏感），并让同一个项目的
多套图（多个 variant）在分配模特时**共享一份「本项目已用」记忆**，尽量跨套也不重复。
性别铁律不变（`_gender_for_index`：图 1~3 女、图 4 男）。池不足时优雅回退随机可重复 + 日志，
不报错。

## 具体改动点

- [1] 改 `core/prompt_builder.py:_model_refs`：把 `glob(*.png)` 换成扫描多后缀
  （`.png/.jpg/.jpeg/.webp`，大小写不敏感），去重后 `sorted` 返回。保留 `@lru_cache`
  （缓存的是池列表本身，随机化只在选取层做，不受影响）。
  （验收：`.venv/bin/python -c "from core.prompt_builder import _model_refs; print(len(_model_refs('female')), len(_model_refs('male')))"` 应显著大于旧的 20/10）
- [2] 改 `core/prompt_builder.py:allocate_model_refs`：新增可选入参
  `used: set[str] | None`（本项目跨套已用集合），把它作为 `pick_model_refs` 的 `exclude`
  合并项，抽完后把本次结果并入 `used`。缺省 `used=None` 时行为与现在完全一致（单套零漂移）。
- [3] 改 `app.py:_generate_product_images`：在 variant 循环外建一个 `used_refs: set[str]`，
  每个 variant 调 `allocate_model_refs(..., used=used_refs)`，让后续套避开前面套已用的模特；
  池耗尽（used 覆盖全池）时清空 `used_refs` 重新开一轮（保证不因去重耗尽而报错）。
- [4] 为 [1][2] 加/补单测（`tests/test_model_random_pick.py`）：多格式池被完整收录、
  跨 variant 传 `used` 时新套避开旧套、池耗尽时优雅回退不抛异常（注入固定 `rng` 复现）。
  （验收：`.venv/bin/python -m pytest tests/test_model_random_pick.py`）

## 验收标准

- `.venv/bin/python -m pytest tests/test_model_random_pick.py` 全绿；新增用例覆盖多格式收录 +
  跨套去重 + 池耗尽回退。
- `.venv/bin/python -m pytest`（仓库根目录）无回归。
- `_model_refs('female')` / `_model_refs('male')` 返回数量等于对应文件夹内 png+jpg+jpeg+webp
  去重后的总数（执行摘要附实测数字）。
- 单套（variants=1）路径行为与改造前一致（`used` 缺省，零漂移）。

## 执行摘要
plan 67 的四个改动点已全部落地并通过验收，执行摘要已回写。

改动集中在两个文件：`core/prompt_builder.py`（`_model_refs` 扫多后缀、`allocate_model_refs` 加 `used` 跨套去重）和 `app.py`（`_generate_product_images` 建 `used_refs` 并在耗尽时清空重开）；测试补在 `tests/test_model_random_pick.py`。

验收：模特池从 20/10 扩到 237/18（与目录实测一致），`test_model_random_pick.py` 13 passed；全量 705 passed / 13 failed，13 个失败全在文字渲染与模特后端套件的既有未提交 WIP，与本 plan 零交集。
