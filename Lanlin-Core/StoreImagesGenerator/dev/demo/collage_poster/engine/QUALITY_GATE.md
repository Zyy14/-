# Step 级质量门

`quality_gate` 是 `steps[].params` 的 engine 参数。它只适用于会产生不同候选的 AI 图像 step；engine 在 handler 返回候选图后评分，且只把选中的图写入黑板。未声明该参数的模板与 step 行为完全不变。

## 配置

```jsonc
"quality_gate": {
  "threshold": 70,
  "max_attempts": 3,
  "strategy": "stop_on_threshold",
  "instruction": "候选机模必须复刻几何参考中的外框平面，只替换内屏内容；内屏和外框必须共面。",
  "references": [
    {"source": "input", "id": "mockup", "label": "机身几何参考"},
    {"source": "input", "id": "screen", "label": "屏幕内容参考"},
    {"source": "asset", "path": "references/my-template/style.png", "label": "材质参考"}
  ],
  "dimensions": [
    {"id": "geometry", "weight": 0.4, "min_score": 75,
     "references": ["机身几何参考"],
     "requirements": ["机身完整且透视正确"],
     "failure_conditions": ["外框与内屏不共面或透视方向冲突"]},
    {"id": "screen", "weight": 0.6, "min_score": 80, "requirements": ["四边贴合屏幕边框"]}
  ],
  "rubric": ["不得出现额外手机或手指"],
  "hard_fail_rules": ["UI 乱码", "主体裁切"]
}
```

- `threshold`：0–100，最终分数的总门槛，默认 70。
- `max_attempts`：总候选次数，不是额外重试次数；只能为 1–5，默认 3。
- `strategy`：`stop_on_threshold` 在首个合格候选停止；`best_of_all` 必跑满次数再选最高分。
- `instruction`：该 step 的专属验收目标。它不是生成 prompt；用于告诉评分模型候选与各参考图之间
  应保持什么关系，例如“复刻机模平面、只替换屏幕内容”。
- `references`：字符串或 `source:"product"|"input"` 都表示此前 step id；`source:"asset"` 由 `resolve_asset` 加载。候选图总是评分输入的第一张，参考图随后按声明顺序传入。
- `dimensions`：评分模型须返回 `{id: 0..100}`。engine 按 `weight` 计算最终分数，任一 `min_score` 不满足即不合格；未声明时使用模型的总分。
- `failure_conditions`：某个维度一旦出现即必须低于该维度最低分，适合“内屏与外框不共面”这类
  几何错误。声明了 dimensions 却缺少任一维度返回时，报告 `valid=false`、最终分为 0，不能使用模型总分。
- `hard_fail_rules`：模型判为 `hard_fail` 时，不论分数多高都不合格。

## 选择与报告

所有尝试未通过时，engine 仍选最高的**有效质量分**候选，以便后续图层可继续生成；是否把这种情况升级为整套失败由调用方根据 `RunResult.quality_reports[step_id]["passed"]` 决定。若所有轮次都因维度返回缺失而无效，则仅用 `model_score` 作为 fallback 择优，并记录 `selection_basis: "model_score_fallback_invalid_dimensions"`；该 fallback 永远不会令 `passed=true`。

报告保存于 `RunResult.quality_reports[step_id]`，包括每次的分数、模型总分、维度分、问题和重试建议。选中单张 PIL 图的 `.info["quality_gate"]` 也包含已选次数、分数和所有尝试，供 debug 落盘。

## 限制

质量门不会让确定性 PIL step 变得可重试；也不会自动把 `retry_hint` 改写回生成 prompt。AI provider 本身通常会产生新候选；若某 handler 使用显式随机种子，应读取 `ctx.options["quality_gate_attempt"]` 以派生每次尝试的不同 seed。
