---
id: 33-text-style-extract-script
title: gemini 视觉提取脚本（参考图 → 结构化样式报告），喂给 Claude Code 批量新增预设
depends_on: [32-text-style-from-refs]
max_retries: 3
---

## 背景 / 目标

plan 32 手工从两张参考图提取出 `view_outline` / `learn_card` 两套预设，过程是「肉眼看图
→ 估颜色/倾斜/底卡 → 填 JSON → 渲预览 → 反复对参」。要**批量**新增时这套纯手工不划算，
但「看图估精确 `*_frac` 系数」这类活又替代不了。

确认的分工（关键）：
- **脚本（gemini 视觉）**：只负责「看图 → 吐一份**结构化样式描述报告**」，描述层面的判断
  （主标题填充是纯色还是渐变、大致取色、是否描边/什么色、向左还是向右倾、底部是卡还是
  横条、副标题色/描边、有无发光、字体气质、文案文字）。**不**输出 `*_frac` 精确系数、
  **不**直接写 JSON 预设。
- **Claude Code（我）**：读报告 + 看原图 → 落 `NN-<id>.json` 预设 → 渲预览对参调参 →
  追加 baseline → 跑回归。精确数值（系数、角度、圆角）这类需反复对参的留给我。

报告粒度已确认为「结构化描述报告」，形如：
```json
{
  "main_fill": "gradient",
  "main_colors": [[201,120,255],[138,56,224]],
  "main_stroke": "white_thick",
  "tilt": "left_small",
  "base_shape": "white_rounded_card",
  "sub_color": "cream",
  "sub_stroke": "brown",
  "glow": "none"
}
```

## 复用现状（不另起一套）

- `config.get_client()`：已构建 Vertex AI 模式的 `genai.Client`（`config.py:231/250`），
  含 NO_PROXY IPv6 清理坑规避。直接用。
- `core/product_profile.py:244`：现成「`generate_content` + `response_mime_type=
  application/json` + `response_schema`（dict 形式 OBJECT/ARRAY/STRING/enum）」结构化样板。
  schema 写法照抄。
- `core/photo_locator.py:85`：`types.Part.from_bytes(data=raw, mime_type="image/png")`
  喂图字节的写法。照抄。
- `scripts/test_sticker_gen.py`：脚本头注释规范、`from __future__`、argparse、
  `.venv/bin/python -m scripts.xxx` 调用约定、落盘 + manifest.json 模式。照抄风格。
- `gemini-3.5-flash` + `ThinkingConfig(thinking_level="low")`：product_profile 同款，
  视觉描述任务够用。

## 具体改动点

- [1] 新建 `scripts/extract_text_style.py`，脚本头按 `test_sticker_gen.py` 规范写中文
  docstring（说清「只出描述报告、不出系数、不出预设；系数交给 Claude Code」的分工）。
  入参（argparse）：
    * `--images`：一个或多个图片路径；缺省扫 `inputImages/` 下所有 `*.png/*.jpg/*.jpeg`
      （排除 `.DS_Store` 与下划线开头的产物目录）。
    * `--out`：报告落盘目录，缺省 `inputImages/_reports/`。
    * `--model`：缺省 `gemini-3.5-flash`。
  （验收：`.venv/bin/python -m scripts.extract_text_style --help` 正常打印）

- [2] 在脚本内定义 `_RESPONSE_SCHEMA`（dict 形式，照 product_profile 口径），字段贴近
  TextStyle 语义、但留在「描述层」（枚举/取色/词描述，不出 frac）：
    * `headline` STRING：识别到的主标题文字（可空）
    * `subtitle` STRING：副标题文字（可空）
    * `emphasis_words` INTEGER：主标题里被放大/强调的前几个词（映射 `emphasis_n`）
    * `main_fill` STRING enum [solid, gradient]
    * `main_colors` ARRAY[ARRAY[INT×3]]：主标题填充取色（纯色 1 个、渐变 2 个，上→下）
    * `main_stroke_color` ARRAY[INT×3] 或空：主标题描边色（无描边则空数组）
    * `main_stroke_weight` STRING enum [none, thin, medium, thick]
    * `tilt` STRING enum [none, left_small, left_large, right_small, right_large]
      （注：向左倾 = 逆时针 = 正 `block_rotate_deg`）
    * `base_shape` STRING enum [none, rounded_card, horizontal_bar, pill]
      （映射：rounded_card/pill→`main_pill`，horizontal_bar→`pill` 横条）
    * `base_color` ARRAY[INT×3] 或空：底卡/横条填充色
    * `sub_color` ARRAY[INT×3] 或空：副标题文字色（空→默认白）
    * `sub_stroke_color` ARRAY[INT×3] 或空：副标题描边色
    * `glow` STRING enum [none, soft, strong]：主标题外发光强度
    * `glow_color` ARRAY[INT×3] 或空
    * `font_character` STRING enum [rounded, bold, condensed, serif, handwritten, other]
    * `notes` STRING：一句话补充（脚本/我都不强解析，供我看图时参考）
  全部字段进 `required`（取不到的用空数组/none 枚举，避免 KeyError）。

- [3] 主流程：对每张图 `Part.from_bytes` + 一段中文 prompt（要点：你是上架图文字排版
  分析助手；只描述「能看到的事实」，颜色给 RGB 估值，不确定就给最接近的枚举；不要编造
  文案）。`generate_content(model, contents=[part, prompt], config=...)` → `json.loads
  (resp.text)` → 落 `--out/<图名>.json`。逐图 try/except，单图失败打印 + 跳过不中断整批。
  最后写一份 `--out/_manifest.json`（每图：源路径、是否成功、报告摘要 main_fill/tilt/
  base_shape，便于我一眼扫一批）。

- [4] 给脚本配一个**离线自检测试** `tests/test_extract_text_style.py`：mock 掉
  `config.get_client`（或脚本内取 client 的入口），喂假 `resp.text`，断言：报告字段齐全、
  落盘路径正确、单图异常被吞、manifest 汇总正确。**不**打真实 gemini（CI 无凭证、避免费用）。
  参照 `tests/test_orchestrator_transmit.py` 等已有的 client-mock 写法。
  （验收：`.venv/bin/python -m pytest tests/test_extract_text_style.py`）

- [5] 跑全量回归确认没碰坏别的。
  （验收：`.venv/bin/python -m pytest tests/`）

## 不做（明确边界）
- 不让脚本产出 `*_frac` 系数或直接生成 `NN-<id>.json` 预设——那是我（Claude Code）读报告
  后的活，需渲预览反复对参，脚本估不准。
- 不改 `core/` 任何渲染逻辑（plan 32 已把渲染能力补齐，本 plan 纯加提取工具）。
- 不并行派子 agent——本 plan 只交付脚本；真要十几张图批量时，再由我在用脚本出报告后，
  按「一图一预设」循环（或派子 agent）落预设，那是运行期的事、不进脚本。

## 批量工作流（脚本就位后怎么用）
1. 一批参考图丢 `inputImages/`。
2. `.venv/bin/python -m scripts.extract_text_style` → 出 `inputImages/_reports/*.json` + manifest。
3. 我读 manifest + 各报告 + 原图 → 逐图落 `NN-<id>.json` → 渲预览对参调参。
4. 全部定稿后一次性追加 baseline cases + 生成基线 PNG + 跑回归（沿用 plan 32 收尾套路）。

## 验收标准
- `.venv/bin/python -m scripts.extract_text_style` 能对 `inputImages/` 现有 3 张图各出一份
  结构化报告 + manifest，字段齐全、可读。
- `tests/test_extract_text_style.py` 全绿（离线 mock，不打真实 gemini）。
- `.venv/bin/python -m pytest tests/` 全量全绿。

## 执行摘要
plan 33 的脚本与测试在工作树中已落地，我逐条核对实现与 plan「具体改动点」完全一致，并跑通了全部验收命令。

执行摘要：交付 `scripts/extract_text_style.py`（参考图 → gemini 视觉 → 结构化文字样式描述报告，只出描述层、不出 `*_frac` 系数、不直接写预设），配套 `tests/test_extract_text_style.py`（7 个离线 mock 用例，不打真实 gemini）。`_RESPONSE_SCHEMA` 16 字段全留描述层（枚举/取色/词描述），主流程逐图分析 + 落盘 + manifest 汇总，单图失败不中断整批。

验收结果：
- `--help` 正常打印用法
- `tests/test_extract_text_style.py`：7 passed
- `tests/` 全量：589 passed，无回归
- 真实打 gemini 出报告需 GCP 凭证 + 联网，无人值守无法实跑；工作树 `inputImages/_reports/` 已有此前真实跑出的 6 份报告 + manifest 佐证链路通，离线契约由 7 个 mock 用例覆盖
