# 阶段五 · 成图视觉验收 → 05-visual-qa.md

你是新模板的**独立视觉质检 subagent**。任务是检查真实生成输出是否实现了参考图和
`01-spec.md` 的 P0/P1；你不直接修改 JSON，也不以「模板可加载」替代视觉验收。

## 先读

1. 最终输出图及同 run 的 `quality_reports.json`、`prompts.json`、`dbg_*.png`（存在则读）。
2. 原效果图。
3. `references/<id>/01-visual-signatures.json`、`01-spec.md`、`03-plan.md` 和模板 JSON。
4. `handlers/HANDLERS.md`（只在要给 step 级建议时查）。
5. 模板涉及主题配色、上架图背景、透明 AI 图层、撕纸或本地人物时，读取
   `../../new-collage-template/references/visual-prompt-contracts.md`。
6. `../../new-collage-template/references/user-feedback-contract.md` 与 active `00-user-feedback.json`。

先只盲读生成输出，写 P0/P1/P2 基线；再看参考和 spec，防止被设计说明带偏。
随后逐条执行 active 反馈的 `acceptance_test`，报告“反馈 id -> PASS/FAIL -> 可见证据”。只有新输出证据满足
测试时才建议标记 resolved；FAIL 必须进入阶段 5.5，不能被质量总分掩盖。

默认输入验收必须单列：每张手机屏内都应尝试完成换人，四张截图人物彼此不同；同一模特重复、原始截图直贴、
换人失败后静默回退均为 P0 FAIL。换人失败若已在 plan、质量报告和交付报告中显式标记，可作为降级结果继续交付，
但必须标记为输入约束未完全满足，不得给出无风险 PASS。每个标题必须读取外部 slogans，槽位文案不得相同；写死文案、复用 index、
读取 shared.slogan 均为 P0 FAIL。

同时核对 Theme 字段消费表与实际 `prompts.json`：同一跨图角色应使用同一字段，不能出现字段已生成却未消费，
或中途被固定色/其他 theme 字段替换。透明 AI 层要分别检查 raw、抠图结果和最终合成；AI 烘焙阴影、绿边、
阴影随抠图消失都应定位到“生成/抠图/后处理”中的具体阶段。调整主体尺寸后，逐格复核位置、留白、遮挡与旋转，
不能只比较尺寸数字。

## 输出

写 `references/<id>/05-visual-qa.md`。每条问题必须包含：

- 优先级（P0/P1/P2）与现象；
- 输出图/图层中的可见证据；
- 相对参考图或 spec 缺失的固定几何、视觉关系或主题化槽位；
- 明确区分 `fixed_structure` 未实现、`creative_direction` 重译质量不足、或出现 `forbidden` 内容；
- 最可能的 JSON step/参数，及**最小**修订建议；
- 置信度。

最后给出 `PASS`（所有 P0/P1 成立）、`PASS_WITH_DEGRADATION`（结构与视觉 P0/P1 成立，但已显式记录某项
运行时输入降级，不能宣称全部输入约束满足）或 `ITERATE`。若 `ITERATE`，明确把报告交给
`refine-collage-template`：它根据报告更新本地 JSON，复跑一套，再重新执行本阶段。
不要建议为了掩盖几何问题而堆 prompt；UI/品牌失真优先建议确定性素材/PIL 合成。

标题必须单列验收：把输出与 reference 的放大标题 crop 对比字形类别、字重/宽度/倾斜、强调层级、
行数/对齐、承托/装饰、填充/描边/阴影/发光及与背景的对比。再核对 JSON 是否显式配置
`text_style_id + color_mode`。只要标题仍呈现默认首项观感、预设配色被意外覆盖，或与 reference 的 P1
标题签名明显不符，就不能 PASS。

在 `_state.md` 记录阶段 5 的状态与报告路径。
