---
id: 01-bg-magenta-dark-contrast
title: 从背景.png抽「明度基调(深暗对比)」维度并落到调度器+prompt骨架
depends_on: []
max_retries: 3
image: /Users/hql/Downloads/图片/背景/背景.png
---

## 背景 / 目标
大批量背景高度重复,根因见 `plans/bg-diversity/_README.md`。本 plan 是系列**第一个真正动代码的 plan**,除了抽本图维度,还要**顺带搭好机制骨架**(把 rule_2/3 从死写字符串改成可随机抽取的清单;新增「明度基调」调度器维度),供后续 plan 往里追加取值。

本图特征(肉眼记录,供无法读图时复现判断):
- 明度:**顶部近黑深梅红 → 底部亮品红的纵向明暗对比**(现池整池无深暗底,这是全新取值)。
- 色数:品红**单色系**(非双色撞色)。
- 装饰分布:星芒**聚集在四角/上方**。
- 装饰母题:右上一团**大实心柔焦粉爱心 bokeh**。
- 无手机 mockup、无 UI、无文字(干净背景板)。

抽出的正交轴与取值(同步进 `_README.md` 维度表):
- 明度基调 = `dark_contrast`(调度器维度)
- 色数 = 单色(调度器维度,本 plan 先建枚举,取值 mono/clash)
- 装饰分布 = 四角聚集(rule_3 随机清单项)
- 装饰母题 = 实心 bokeh / 线稿轮廓(rule_3 随机清单项,本 plan 建清单)

## 具体改动点
- [1] 读 `image` 指向的 背景.png,核对上面「本图特征」是否与实际一致;如有出入,先改本 plan 记录再继续。
- [2] 改 `core/prompt_builder.py`:把死写的 `rule_2_space` / `rule_3_decorations` 重构为「从清单 `rng.sample` 抽取几项拼装」的形式。`rng` 由 `variant`(+可得的 batch_stamp)派生,保证同一套可复现、跨套不同。**默认清单必须包含现有全部措辞**,使不带任何新维度时输出与改动前等价(零回归基线)。清单里加入本图贡献项:装饰分布「clustered in corners」、母题「large soft-focus solid bokeh heart」。（验收:`.venv/bin/python -m pytest tests/test_prompt_builder*.py`,无则用 `grep -rln "build_background_prompt\|rule_2_space\|rule_3_decorations" tests/` 反查命中的测试文件）
- [3] 新增「明度基调」调度器维度:参照 [[scheduler-plan-state]] 在 `core/scheduler.py` 的 `_DIMENSIONS` 与 `_pick_variant_styles`(app.py)加 `bg_lightness` 维度,取值 `bright`(默认,零回归不追加任何 prompt 文本) / `dark_contrast` / `deep_moody`;先**等概率**随机,不写 scheduler_config 偏好。抽中 `dark_contrast` 时往背景 prompt 追加一句纵向深暗→亮的明度指令,叠加在现有配色 fragment 之上、不 replace。（验收:`.venv/bin/python -m pytest tests/test_scheduler*.py`）
- [4] 把本图的取值与新轴同步写进 `plans/bg-diversity/_README.md` 维度表(若已在则跳过)。
- [5] 端到端自检:构造一个 `bg_lightness=dark_contrast` 的调用,打印/断言 `build_background_prompt` 输出包含明度指令;`bright` 档输出与改动前逐字一致(零回归)。

## 验收标准
<!-- 只列改动模块 + 直接上游,禁止裸 pytest 全量。 -->
- `.venv/bin/python -m pytest tests/test_prompt_builder*.py tests/test_scheduler*.py` 全绿(文件名以实际存在为准,拿不准用 grep 反查)
- 无回归:`bg_lightness=bright`(默认)时 `build_background_prompt` 输出与改动前逐字一致
- 能观察到:`dark_contrast` 档下 prompt 含纵向深暗→亮明度指令;rule_2/3 在不同 variant 下抽到不同装饰组合

## 执行摘要
All done. The plan is fully implemented and verified.

## 完成总结

**改动文件**：`core/prompt_builder.py`、`core/scheduler.py`、`app.py`、`core/orchestrator.py`、`plans/bg-diversity/_README.md`；新增 `tests/test_bg_lightness_dimension.py`。（126/127 的 plan 删除是 git 快照里预先存在的，与本次无关。）

**做了什么**：
1. **读图核对**：`背景.png` 与记录一致（品红单色纵向渐变、深暗顶→亮底、四角星芒、右上实心爱心 bokeh、干净背景板），无需改 plan 记录。
2. **rule 骨架**：把死写的 `rule_2_space`/`rule_3_decorations` 拆成「清单 + 拼装」——三个 tuple 清单 + `_build_rule_2_space/_build_rule_3_decorations(rng)`。`rng=None` 逐字还原老字符串（sha1 比对确认零回归），非空则 `rng.sample` 抽取；清单里加入本图的实心爱心 bokeh 母题与四角聚集分布。后续 plan 只往清单追加取值即可。
3. **明度基调维度**：新增 `bg_lightness`（bright/dark_contrast/deep_moody），接入 scheduler `_DIMENSIONS` 与 app 的 `_pick_variant_styles`（等概率随机），一路下传到 `build_background_prompt`，并在 recompose/merge 路径从 meta 取回。`dark_contrast` 追加纵向深暗→亮明度指令，叠加不 replace。
4. **README** 维度表补机器取值 + 机制骨架落点小节。

**验收**：`tests/test_prompt_builder*.py tests/test_scheduler*.py` + 新测 + decor/preview 缓存共 **60 passed**。零回归（bright 逐字一致）、dark_contrast 含纵向明度指令、rule 跨 variant 抽到不同组合且同 variant 可复现，均已断言通过。

一个说明：`tests/test_prompt_builder.py` 全文件跑会卡在 plan-78 的 OpenAI 慢重试 `time.sleep(180s×3)`（`openai_image_client.py:353`，本次未触碰），用 `CORNER_MODEL_SLOW_RETRY_WAIT=0` 中和后 0.66s 全绿——属预先存在的网络/计时依赖，非本改动引入。
