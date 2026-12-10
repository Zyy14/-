# dream-vision-board 造模板流程状态

- 阶段 1a 完成，产物 `01a-brief.md`。
  - 已完成概念级轻读：参考为 5 格连续竖版上架图，暂按「视觉愿景板 / 目标计划与追踪」App 解读；用户未提供 `app_desc`，全部功能意图均列为待确认。
  - 已将图 1 透明机模、图 2 卡片—图钉—虚线路径、五格叙事与主题化边界列为 P0/P1 素材/决策项。
  - 未做几何、handler 参数或枚举校验。
  - 补充关完成：`01a-brief.md` 已标记 `supplemented`。
  - 用户确认：目标打卡 App、5 张交付、图 1/4 独立主题化功能词、图 4 双手机 PIL 叠放；图 2 情境卡可按主题生成、图 5 只承载截图；其余手机用普通黑框；颜色随主题变化；保留可替换的内容卡—连接标记—进展路径关系，不锁手帐皮肤。
  - 下一步：阶段 1b 深读，产出 `01-spec.md`。

- 阶段 1b 完成，产物 `01-spec.md`。
  - 已按 1290×2796、tiles=5 实取五格命名 layout 与图 4 双机内联 layout 几何。
  - 已确定：单格高清背景 + stitch_tiles；图 1 用户机模固定素材层；图 2 卡片/路径由 PIL 定位；图 4 两次 composite 手机叠放；图 1/4 底部功能词为独立 AI 标题层。
  - 下一步：阶段 2 独立校验，读取效果图并对 `01-spec.md` 做差异报告。

- 阶段 2 完成，产物 `02-review.md`。
  - 阶段 2.5 完成：已按用户确认订正并将 `01-spec.md` 标为 `reviewed`；图 1 给定机模保持原样。
  - 阶段 3 完成，产物 `03-plan.md`，等待用户确认后进入阶段 4 落盘。

- 阶段 4 完成。
  - 产物：`templates/dream-vision-board.json`、`references/dream-vision-board/_make_hero_mockup.py`、`references/dream-vision-board/hero_mockup_layer.png`。
- 已运行机模层制备脚本；用户机模保持原有透视与方向，生成的透明宽画布图层为 6450×2796。

- 2026-08-05 迭代：`hero_mockup_layer.png` 已判定为错误历史产物，后续不得使用；现行模板读取
  `hero_mockup_source.png`，以 Gemini 贴屏并按最终 `1892×2217` 尺寸定位。
  - 已通过结构校验：`OK dream-vision-board 42 steps`。

- 阶段 2 完成，产物 `02-review.md`。
  - 独立盲读后完成与 `01-spec.md` 的逐项差异及注册表核对；未修改 `01-spec.md`。
  - 高优先级待阶段 2.5 决策：图 2 两卡大小递进与 `gen_theme_photos → gen_cards` 输入链、图 2 顶部胶囊文案、图 1 机模顺时针倾角、图 1/4 单格底词层的切格/贴回链。
  - 下一步：主上下文按 `02-review.md` 逐条与用户确认，并回写 `01-spec.md` 标记 `reviewed`。
