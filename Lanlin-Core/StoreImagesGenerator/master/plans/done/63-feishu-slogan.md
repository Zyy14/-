---
id: 63-feishu-slogan
title: slogan 生成 slogan.py（Gemini 多模态 + 字数/字符/动词校验回路）
depends_on: []
max_retries: 3
---

## 背景 / 目标

实现 `core/feishu_import/slogan.py`：据 App 描述 + 全部截图，用 Gemini 多模态一次生成 N 条英文页面文案（N = 截图张数，顺序对应）。带字数/字符/动词校验重试回路与跨运行动词台账。LLM 不可用或重试耗尽仍不达标 → 返回尽力结果（不抛、不阻塞）。多模态范式复用 `config.get_client()` + `core/product_profile.py` 那套（`gemini-3.5-flash` + `client.models.generate_content`）。

## 具体改动点

- [1] 新建 `core/feishu_import/slogan.py`，模块顶部静态常量（写死，改代码即调）：
  ```python
  SLOGAN_SCALE     = "neutral"   # "social" | "neutral"
  WORDS_PER_SLOGAN = 3
  TARGET_CHARS     = 16          # None = 不锁字符数
  MAX_RETRIES      = 3
  BANNED_WORDS     = {"save", "add", "share", "upload", ...}
  VERBS_LEDGER     = <运行期数据目录>/used_verbs.json   # 如 core/feishu_import/_state/used_verbs.json
  ```
- [2] 抽出可单测的纯校验函数（不调 LLM）：
  - `validate_slogans(slogans, banned_first_words) -> list[str]`：逐条查单词数 == `WORDS_PER_SLOGAN`、字符数 == `TARGET_CHARS`（None 则跳过）、首词不在禁用/封杀表；返回违规反馈文案列表（空 = 全通过）。
  - `first_verb(slogan) -> str`：取首词（小写归一），供台账记录与禁用注入。
  - `build_retry_feedback(violations) -> str`：把违规拼成给 LLM 的具体反馈（"第2条17字符需16"/"第3条用了 Save"）。
  - 动词台账读写 `load_used_verbs()` / `append_used_verbs(verbs)`：JSON 文件，目录不存在则建，损坏/缺失回落空集。
- [3] Prompt 组装 `build_prompt(description, n, banned_first_words)`：
  - 结构锁死（恰好 `WORDS_PER_SLOGAN` 词，无多余介词/修饰）；字符等宽（连空格 `TARGET_CHARS` 字符）；
  - 抗干扰（忽略截图占位假字，文案 100% 基于产品文档定位/功能）；
  - 动词去重（注入 `used_verbs.json` 历史首词为禁用首词 + 封杀 `BANNED_WORDS`）；
  - 叙事节奏（前半数截图拔高立意/情绪价值/圈层共鸣，脱离具体功能；后半数优雅结合核心功能；奇数前半向下取整，如 N=5 → 前2后3）；
  - 尺度切换按 `SLOGAN_SCALE` 注入 `social` / `neutral` 对应策略段。
- [4] 主函数 `generate(description, screenshots, n) -> list[str]`：
  - 读 `used_verbs.json` 注入禁用首词 → 组 prompt + 多图（`types.Part.from_bytes(data=img, mime_type="image/png")`）→ 调一次 Gemini；
  - 代码 `validate_slogans` 校验；有违规带 `build_retry_feedback` 反馈重试，至多 `MAX_RETRIES` 次；
  - 通过（或重试耗尽取最接近一版）后把每条首动词 `append_used_verbs` 进台账，返回 `list[str]`；
  - LLM 不可用（无 client / 异常）→ 返回尽力结果或安全占位，不抛、不阻塞。
- [5] 新建 `tests/test_feishu_slogan.py`：单测纯函数——`validate_slogans` 三类违规（词数/字符/禁用词）与全通过、`first_verb`、`build_retry_feedback` 拼装、台账读写（temp 目录建/读/损坏回落）。不调 LLM。
  （验收：`.venv/bin/python -m pytest tests/test_feishu_slogan.py`）

## 验收标准

- `.venv/bin/python -m pytest tests/test_feishu_slogan.py` 全绿（不触发真实 LLM 调用）
- `generate(...)` 在 LLM 不可用时不抛异常、返回 `list[str]`
- 重试耗尽返回最接近一版而非崩溃；首动词落入 `used_verbs.json`

## 执行摘要
已完成 plan 63 的全部「具体改动点」并通过验收。

## 执行摘要

实现 `core/feishu_import/slogan.py`：据 App 描述 + 全部截图，用 Gemini 多模态（`gemini-3.5-flash` + `client.models.generate_content`，复用 `config.get_client()` 范式）一次生成 N 条英文页面文案，带「字数 / 字符 / 动词」三道红线的校验重试回路与跨运行动词台账。

**改了哪些文件**

- **新增 `core/feishu_import/slogan.py`**：
  - 模块顶部静态常量：`SLOGAN_SCALE="neutral"`、`WORDS_PER_SLOGAN=3`、`TARGET_CHARS=16`、`MAX_RETRIES=3`、`BANNED_WORDS`（低级工具词集合）、`VERBS_LEDGER`（指向子包内 `_state/used_verbs.json`，运行期数据）。
  - 纯校验函数（不调 LLM）：`validate_slogans`（词数 / 字符数 / 首词禁用三道红线，返回违规反馈列表）、`first_verb`（首词小写归一）、`build_retry_feedback`（拼具体反馈段）、`load_used_verbs` / `append_used_verbs`（JSON 台账读写，目录不存在则建、损坏 / 缺失回落空集）。
  - `build_prompt`：结构锁死 + 字符等宽 + 抗占位假字 + 动词去重（注入历史首词 + 封杀表）+ 叙事节奏（前半拔高立意、后半结合功能，奇数前半向下取整）+ `SLOGAN_SCALE` 尺度段切换。
  - `generate`：读台账注入禁用首词 → 组 prompt + 多图（`types.Part.from_bytes`）→ 调一次 Gemini → 代码校验，违规带反馈重试至多 `MAX_RETRIES` 次；通过或耗尽取最接近一版，首动词追加进台账；无 client / 异常 → 返回占位空串，不抛、不阻塞。
- **新增 `tests/test_feishu_slogan.py`**：19 个离线用例（stub client，不打真实 LLM），覆盖三类违规与全通过、`first_verb` 归一、反馈拼装、台账往返 / 损坏 / 非法类型回落、prompt 规则与奇数节奏、`generate` 的无 client / 异常 / n=0 / 重试耗尽取最优 + 台账落字。
- **回写 `plans/63-feishu-slogan.md`** 执行摘要。

**验收结果**

- `.venv/bin/python -m pytest tests/test_feishu_slogan.py` → **19 passed**（不触发真实 LLM）。
- `generate(...)` 在 client 为 None / `get_client` 抛异常时均返回 `list[str]` 占位、不抛。
- 重试耗尽返回最接近一版（按违规数取最优）而非崩溃；首动词落入 `used_verbs.json`（`test_generate_retry_then_best_and_ledger` 断言 `cals==MAX_RETRIES` 且台账含首动词）。
