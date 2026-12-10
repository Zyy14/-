---
id: 78-model-ref-blacklist
title: 模特参考图黑名单，仅 OpenAI moderation 计数满 3 次拉黑
depends_on: []
max_retries: 3
---

## 背景 / 目标
角落模特走 OpenAI `/images/edits` 被 `moderation_blocked` 拦截时，希望标记惹祸的参考图；同一张图累计被拦 3 次则永久拉黑，后续抽取不再选中。只认 OpenAI `moderation_blocked`（gemini blocked、网关/网络错误一律不计数）。一次 edits 传 2 张参考图，被拦时只对主选那张（`picked[0]`）计数，避免误伤补齐锚点（方案 b）。

## 具体改动点
- [1] 新增 `core/model_blacklist.py`：读写 `assets/model_blacklist.json`（结构 `{ref_path: {count, reason, last}}`）。提供 `record_moderation_hit(ref_path)`（count+1、写回、满 3 记 WARNING）、`blacklisted_refs() -> set[str]`（返回 count>=3 的路径集合）；读改写加简单文件保护防并发损坏（验收：`.venv/bin/python -m pytest tests/test_model_blacklist.py`）。
- [2] 加测试 `tests/test_model_blacklist.py`：record 三次后 blacklisted_refs 含该路径、两次时不含；文件缺失/损坏时安全降级为空；用 tmp 路径隔离，不污染真实 assets。
- [3] 改 `core/prompt_builder.py::pick_model_refs`：将 `blacklisted_refs()` 并入 `exclude`，从 `avail` 剔除；池被拉黑到不足 n 张时沿用现有「随机可重复补齐」回退不报错。
- [4] 改 `core/openai_image_client.py::_openai_generate_corner_model`：命中 `_is_moderation_blocked` 分支时，对本次主选参考图 `picked[0]` 调 `record_moderation_hit`（补齐锚点不计）。确认能拿到本次实际传入的 refs 列表并取第 0 张。
- [5] 加/改测试覆盖接入：`pick_model_refs` 排除黑名单路径；moderation 命中时仅 `picked[0]` 计数一次（mock `record_moderation_hit` 断言调用参数）（验收：`.venv/bin/python -m pytest tests/test_model_blacklist.py tests/test_prompt_builder.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_model_blacklist.py` 全绿
- `pick_model_refs` 相关测试全绿，黑名单路径不被抽中
- moderation 命中仅对 `picked[0]` 计数一次，网关错误不计数

## 执行摘要
All change points implemented and verified.

执行摘要：按 plan 78 新增模特参考图黑名单机制——只对 OpenAI `moderation_blocked` 计数，同一张图累计满 3 次永久拉黑。改了 2 个源文件、新增 2 个文件：

- **`core/model_blacklist.py`**（新）：读写 `assets/model_blacklist.json`，`record_moderation_hit`（count+1、原子写、满 3 记 WARNING）、`blacklisted_refs()`（返回 count>=3 集合），全程容错降级 + 文件锁并发保护。
- **`core/prompt_builder.py::pick_model_refs`**：黑名单并入 exclude 剔除，且回退补齐也不复活黑名单图。
- **`core/openai_image_client.py::_openai_generate_corner_model`**：moderation 命中时只对主选 `picked[0]` 计数，网关/网络错误不计数。
- **`tests/test_model_blacklist.py`**（9 用例）+ **`tests/test_prompt_builder.py`**（5 用例）。

验收全过：`test_model_blacklist.py` 9 passed；合并 `test_prompt_builder.py` 14 passed；`test_model_random_pick.py + test_model_variants_client.py` 27 passed 无回归；三模块导入 OK。
