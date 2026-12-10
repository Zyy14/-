# journey-map 状态

- 阶段 1a 完成，产物 `01a-brief.md`。
- 阶段 1b 完成（draft），产物 `01-visual-signatures.draft.json`；已使用 `--allow-unresolved` 完成结构校验。
- 阶段 1c 完成（independent visual verification）：已先独立落盘 `01-visual-signatures.review.json`，再写入 `01-visual-signatures-diff.json`、`01-visual-signatures-resolution.md` 与已验收的 `01-visual-signatures.json`。接受文件已通过无 `--allow-unresolved` 的结构校验；36 项路由差异均已依据证据裁决，未读取 handler、模板或 plan，也未进入阶段 1d。
- 阶段 1d 完成，产物 `01-spec.md` + `01-layout-manifest.json`。
- 阶段 1.5 完成，产物 `01-layout-manifest.json` + `01-layout-skeleton.png` + `01-layout-overlay.png`；倾斜方向待最终合成复核。
- 阶段 2 完成，产物 `02-review.md`；阶段 2.5 已按自动模式接受并回写，`01-spec.md` 状态为 reviewed。
- 阶段 3 完成，产物 `03-plan.md`；自动模式直连阶段 4。
- 阶段 4 完成，产物 `templates/journey-map.json` + `_make_structural_overlay.py` + `structural-overlay.png`。
- 阶段 5/5.5 完成。经过真实生成与最小迭代，最终批次 `outputs/journey-map_20260817-005350_s1` 的五个 AI 质量门全部通过（88/85/98/90/96），五张交付图均为 `1290x2796`，人工视觉复核结论为 `PASS`。
- 截图换人证据已落盘：`screen0=replaced`；`screen1..3=no_qualifying_photo`，作为显式安全降级保留原图。
- 用户允许最终失败步骤增加到 5 次；仅 `bg_tile` 与 `metric_badge` 使用 `max_attempts:5`，其余质量门保持 3 次。引擎上限与测试已同步支持 1..5，默认仍为 3。
