---
id: 15-batch-respect-project-overrides
title: 批量生成读取项目页设置（默认 override 仅建页时写入）
depends_on: []
max_retries: 3
---

## 背景 / 目标
当前批量生成（`app.py:_run_batch_job`）对每个项目的每一页都现造一份
`dict(BATCH_DEFAULT_PAGE_OVERRIDE)`（标题/副标题/贴纸/角落模特/屏内换人五项全
`off`）并作为 `page_overrides` 下发。由于 `_generate_product_images` 的优先级是
「请求 override 优先，缺省才回落 `page["overrides"]`」，批量路径每页都填了 req_ov，
导致项目自身的页设置（如某页开启标题）在批量里永远被忽略——标题被强制移除。

目标：把 `BATCH_DEFAULT_PAGE_OVERRIDE` 收敛为「仅在导入 / 新增项目建页时作为默认
写入 meta」的唯一真相源；批量生成不再强制下发默认 override，改为回落读取项目自身
的 `page["overrides"]`，使「项目设了什么、批量就生成什么」。

## 具体改动点
- [1] 改 `app.py` 的 `_run_batch_job`（约 884-891 行）：删除「对每页现造
  `dict(BATCH_DEFAULT_PAGE_OVERRIDE)`」的 `page_overrides` 字典构造，改为
  `page_overrides = None` 传给 `_generate_product_images`，使其内部
  `eff_ov = req_ov if req_ov is not None else page.get("overrides")` 走回落分支、
  读项目页自身 overrides（页无 overrides 则为 None → generate_single 走全默认 on）。
  同步把该处中文注释改为「批量不强制下发默认，回落项目页自身设置」。
- [2] 核对（不改逻辑，仅确认唯一真相源）：导入路径 `_create_project_from_plan`
  （约 2617 行 `"overrides": dict(BATCH_DEFAULT_PAGE_OVERRIDE)`）与新增 / 更新项目
  upload 路径（约 2726-2731 行 page_overrides_in → existing_ov_by_idx 回落）仍在
  建页时写入默认 / 持久 override，确认默认值只在建页这一处产生。
- [3] 更新 `tests/test_batch_generate.py`：
  (a) 让 `_make_product` 的页带上 `overrides` 字段（模拟建项目时写入的默认）；
  (b) 调整 `test_batch_generate_randomizes_text_style_and_bg_prompt` 的断言：不再
  硬等五项全 off，改为断言 `generate_single` 收到的 `overrides` 等于该页 meta 里
  自带的 `page["overrides"]`；
  (c) 新增用例：项目页带自定义 `overrides`（如 `{"headline":"on"}`）时批量按其原样
  下传；页无 `overrides` 时 `generate_single` 收到 `overrides=None`。
  （验收：`.venv/bin/python -m pytest tests/test_batch_generate.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_batch_generate.py` 全绿
- 代码核对：`_run_batch_job` 不再引用 `BATCH_DEFAULT_PAGE_OVERRIDE`；
  `BATCH_DEFAULT_PAGE_OVERRIDE` 仅被建页路径（`_create_project_from_plan`）引用
- 行为：对「某页设了 headline=on」的项目跑批量，该页能正常叠标题（不再被强制移除）

## 执行摘要
全ステップ完了し、検証も通過しました。

## 执行摘要

plan 15「具体改动点」を全て実装し、検証基準を満たしました。改動は 2 ファイル。

**[1] `app.py` `_run_batch_job`（930 行付近）**
毎ページ `dict(BATCH_DEFAULT_PAGE_OVERRIDE)` を作って下発していた `page_overrides` 構造を削除し、`page_overrides = None` に変更。これで `_generate_product_images` 内部の `eff_ov = req_ov if req_ov is not None else page.get("overrides")` が回落分岐を通り、プロジェクトページ自身の `page["overrides"]`（建ページ時に書き込まれた持久値）を読みます。ページに overrides がなければ None → `generate_single` が全デフォルト on になります。注釈も「批量不强制下发默认，回落项目页自身设置」に更新。

**[2] 核対（ロジック変更なし）**
`BATCH_DEFAULT_PAGE_OVERRIDE` の参照は、定義(414)・注釈(2654)・建ページ路径 `_create_project_from_plan`(2657) の3箇所のみで、`_run_batch_job` からは消えました。upload 路径(2767-2771)も `page_overrides_in` 優先 → `existing_ov_by_idx` 回落で持久値を保持。デフォルト値の生成は建ページの一箇所に収束。

**[3] `tests/test_batch_generate.py`**
- (a) `_make_product` の各ページに `overrides` を付与
- (b) 既存ケースの overrides アサーションをページ自身の `page["overrides"]` 一致に変更
- (c) 新規2ケース追加：カスタム override 原様下传、override なし→None

**検証結果**：`pytest tests/test_batch_generate.py` で **12 passed**。コード核対・行為も全て確認済み。
