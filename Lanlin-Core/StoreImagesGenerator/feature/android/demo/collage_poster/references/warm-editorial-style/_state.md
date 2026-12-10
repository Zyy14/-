# warm-editorial-style 造模板流程状态

- 阶段 1a 完成，产物 `01a-brief.md`；补充记录已确认并标为 `supplemented`。
  - 用户明确：四格共用一张严格连续的宽背景；格 2 的主题成果照默认由 AI 作为独立图层生成；四个标题均读取 `slogans`。
  - 关键纠正：格 0 是不含手机、不含截图的 AI 主题 Hero，需先由 `app_desc` 与四张截图做主题分析，再生成清晰主题情境。
- 阶段 1b 完成，产物 `01-spec.md` + `01-layout-manifest.json`。
  - 下一步：阶段 1.5 根据 manifest 生成并验收 `01-layout-skeleton.png`，作为所有 AI 定位图层的 schema 参考。
- 阶段 1.5 完成，产物 `01-layout-manifest.json` + `01-layout-skeleton.png` + `01-layout-overlay.png`。
  - 骨架图按 manifest 原样渲染；tile-1 至 tile-3 的 `phone.rect` 为横向全图坐标，按单格 canvas 渲染时越界，需在结构确认时决定坐标系，阶段 1.5 未修改 manifest。
  - `result_photo.rotation_deg: -4` 的可见倾斜方向待最终合成复核，骨架渲染器仅绘制 bbox。
- 阶段 2 完成，产物 `02-review.md`。
  - 发现的 P0 坐标差异已在阶段 2.5 订正：manifest 预演统一使用单格局部坐标，最终合成保留 `resolve_layout(tile)` 的宽画布绝对坐标；用户已确认重渲染骨架。
- 阶段 2.5 完成：`01-spec.md` 已标为 `reviewed`，可进入阶段 3 编排。
- 阶段 3 完成，产物 `03-plan.md`；用户已确认编排方案。
- 阶段 4 完成，产物 `templates/warm-editorial-style.json`；模板结构加载与静态输入边界审计均通过。审计提示 `analyze_theme` 不消费 `project_name`，但本模板的主题分析明确只依赖 `app_desc` 与四张截图。
- 阶段 5 尝试真实成图：默认 OpenAI relay 在宽背景图生图阶段连续返回 HTTP 403；显式切换 Gemini 图像 provider 后也未形成可保存输出目录。静态验收已重跑通过，但视觉 QA 暂不能判定，需待可用图像生成 provider 恢复后重跑。
- 阶段 3 完成，产物 `03-plan.md`。
  - 确定为一次 `ai_image(size:"canvas")` 生成 `5160×2796` 连续背景，后续所有主题视觉均以 tile-scoped `gen_layer → overlay_layer` 贴回。
  - 格 0 保持无手机的 AI 主题 Hero；格 1-3 的 AI 层由 `app_desc` 与四张真实截图分析出的实际功能证据动态决定，不固化参考图的行业语义。
  - 四个标题均由 PIL `gen_title` 显式读取 `slogans[0..3]`；下一步需用户确认 03-plan 后进入阶段 4 落盘。
