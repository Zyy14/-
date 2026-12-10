---
id: 02-bg-pink-even-sparkle
title: 从背景1.png抽「光纹理方向/装饰分布(满屏)/密度/线稿母题」并追加进清单
depends_on: [01-bg-magenta-dark-contrast]
max_retries: 3
image: /Users/hql/Downloads/图片/背景/背景1.png
---

## 背景 / 目标
承接 01 已搭好的机制骨架(rule_2/3 可随机清单 + `bg_lightness` 调度器维度)。本 plan 从 背景1.png 抽出 01 未覆盖的取值,往清单/维度里**追加**,不重建骨架。方针见 `plans/bg-diversity/_README.md`。

本图特征(肉眼记录):
- 明度:通体**均匀亮粉,无明暗对比**(= `bg_lightness` 的 `bright` 端,印证 01 的默认档)。
- 色数:纯粉**单色系**。
- 装饰分布:星芒**满屏均匀铺开**(四角/中间/底部都有)——对照 01 的四角聚集,是分布轴的另一端。
- 装饰密度:**密**(大量小星点 + 细光尘 + 少量大辉光星,层次丰富)。
- 光纹理:**纵向光丝/光帘**(top→bottom 垂直光条)——全新的光纹理方向轴。
- 装饰母题:左上角一个**极淡的线稿爱心轮廓**(line-art heart,勾边非实心)。

抽出/追加的取值:
- 装饰分布 += 「evenly scattered full-frame」(rule_3 清单)
- 装饰密度 += 「dense」档(rule_3 清单;01 若未建密度枚举则本 plan 建)
- 光纹理方向:**新轴** → 建为调度器维度 `bg_light_texture`,取值 none(默认零回归)/ vertical_veil / radial_sunburst / diagonal_beam;本图贡献 `vertical_veil`
- 装饰母题 += 「delicate line-art outline (heart)」(rule_3 清单)

## 具体改动点
- [1] 读 `image` 指向的 背景1.png,核对「本图特征」与实际一致;有出入先改本 plan 再继续。
- [2] 往 01 建好的 rule_3 装饰清单追加:分布项「evenly scattered across the full frame」、密度档「dense」、母题「delicate line-art outline motif (e.g. heart)」。保持默认组合仍含原措辞(零回归)。（验收:`.venv/bin/python -m pytest tests/test_prompt_builder*.py`）
- [3] 新增「光纹理方向」调度器维度 `bg_light_texture`:在 `core/scheduler.py` `_DIMENSIONS` 与 `_pick_variant_styles`(app.py)加,取值 `none`(默认,零回归不追加文本)/ `vertical_veil` / `radial_sunburst` / `diagonal_beam`,等概率随机。抽中非 none 时追加对应光纹理指令,叠加不 replace。（验收:`.venv/bin/python -m pytest tests/test_scheduler*.py`）
- [4] 同步取值/新轴进 `plans/bg-diversity/_README.md` 维度表。
- [5] 端到端自检:`bg_light_texture=vertical_veil` 输出含纵向光帘指令;`none`+默认清单档输出与 01 完成后基线逐字一致(零回归)。

## 验收标准
- `.venv/bin/python -m pytest tests/test_prompt_builder*.py tests/test_scheduler*.py` 全绿(文件名以实际存在为准)
- 无回归:`bg_light_texture=none` 且未抽到新装饰项时,输出与 01 完成后的基线逐字一致
- 能观察到:`vertical_veil` 档 prompt 含纵向光帘指令;rule_3 能抽到「满屏均匀 / dense / 线稿母题」组合

## 执行摘要
All steps complete and verified.


## 执行摘要

**改动文件**：`core/prompt_builder.py`、`core/scheduler.py`、`app.py`、`core/orchestrator.py`、`plans/bg-diversity/_README.md`；记忆索引同步更新。

**做了什么**：

1. **读图核对**：`背景1.png`（1242×2208）与 plan 记录一致——通体均匀亮粉单色、星芒满屏均匀铺开、纵向光丝纹理、极淡线稿母题。plan 记录无需修正。

2. **rule_3 清单追加（步骤2）**：往 01 建好的三清单各加一档——`_DECOR_DISTRIBUTIONS` 加「满屏均匀 evenly across the full frame」、`_DECOR_MOTIFS` 加「线稿轮廓母题 line-art outline motif」、**新建 `_DECOR_DENSITIES`**（index0 = 空串零回归 / dense 档）。`_build_rule_3_decorations` 在 `rng` 非空时 `rng.choice` 抽一档密度拼到末尾；`rng=None` 走 index0 空串，逐字还原老字符串。

3. **新增调度器维度 `bg_light_texture`（步骤3）**：取值 `none`（默认，零回归不追加文本）/ `vertical_veil` / `radial_sunburst` / `diagonal_beam`，各配一句极淡光纹指令叠加在配色/明度之上（不 replace）。全链路镜像 `bg_lightness`：`prompt_builder`（`BG_LIGHT_TEXTURE_IDS` + fragments + `build_background_prompt` 新参数）→ `scheduler`（`_DIMENSIONS` + `_valid_dimension_ids`）→ `app.py`（`_pick_variant_styles` 等概率随机、任务元组新增 `v_bg_light_texture`）→ `orchestrator`（`generate_single` 新参数 + 写 `input_meta` + recompose 从 `meta.get()` 取回）。本图贡献 `vertical_veil`。

4. **README（步骤4）**：维度表补 `bg_light_texture` 轴的机器取值、密度清单落点、母题/分布取值，并在骨架落点小节加 02 的三条说明。

**验收**：
- `.venv/bin/python -m pytest tests/test_prompt_builder*.py tests/test_scheduler*.py` → **43 passed**。
- 端到端手测：`bg_light_texture=none`+默认清单档与 `None` 逐字一致（零回归）；`bright`/`none` 显式 == `None`；`vertical_veil` 档 prompt 含「VERTICAL light veils」纵向光帘指令且仅差追加片段；rule_3 跨 seed 能抽到满屏/dense/线稿母题三档。全部断言通过。
