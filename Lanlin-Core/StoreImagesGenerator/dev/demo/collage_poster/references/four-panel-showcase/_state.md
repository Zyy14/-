# 进度记录 · four-panel-showcase

| 阶段 | 状态 | 产物 | 完成时间 |
|------|------|------|----------|
| 1. 识图 | done | 01-spec.md (宽画布模式) | 2026-07-31 |
| 2. 校验 | done | 02-review.md | 2026-07-31 |
| 2.5. 订正 | done | 01-spec.md (status: reviewed) | 2026-07-31 |
| 3. 编排 | done | 03-plan.md (宽画布单链, status: draft) | 2026-07-31 |
| 4. 落盘 | done | templates/four-panel-showcase.json (28 steps, 校验通过) | 2026-07-31 |

## 效果订正 v2 (2026-08-01)

用户复看后提四条订正，已全部落地：

1. **删除印章与按钮贴纸**：badge_prompt / badge / bg_with_badge 与 button_prompt / button /
   bg_with_button 共 6 个 step 全删；p0 直接引用 bg_with_lifestyle。

2. **Slogan 非写死、由外部传入**：模板 JSON 里的 `params.text` 是 sample_project 的示例文案
   （供画廊预览），实际出图时外部可通过两条路覆盖：
   - 传入 `ctx.shared.slogan`（ProjectInput 字段）→ gen_title._resolve_text 优先 params.text、
     回落 slogan，故 slogan 并非写死、是外部输入。
   - 或在 server/batch 层覆盖 step params（如 card-fan 那套动态替换机制）。
   新增测试 `test_gen_title_falls_back_to_shared_slogan` 验证回落逻辑。

3. **栏1 生活照与背景融合**：新增 `top_fade` handler（顶部 alpha 渐变透明 → 下方不透明）+
   新 step `lifestyle_faded`（top_fade height_frac=0.35，顶部 35% 淡出），让生活照上半部分虚化、
   自然融入背景色块，不再有生硬矩形边缘。handler 纯 PIL 确定性，已注册到 HANDLERS、有 6 个单测。

4. **栏0 手机左倾 15° + 向栏1延伸**：g0 内联布局改为 `tilt_angles=[15.0]`（正=左倾，逆时针）、
   保持 `phone_h_shift=0.14`（右移跨过接缝）。title_center x 调整到 0.42（偏左给手机让位）。

steps 从 28 → 24（删 6 个 badge/button step、加 1 个 lifestyle_faded）。测试：15 用例全绿
（模板 9 个 + top_fade handler 6 个）。

## 效果订正 v1 (2026-08-01)

用户看图后提三条修正，已落地 `templates/four-panel-showcase.json`：

1. **栏0 手机右倾 + 向栏1跨过去**：g0 从命名布局 `centered_top_bleed` 改为内联布局，
   加 `tilt_angles=[-8.0]`（负角=顶向右）+ `phone_h_shift=0.14`（右移，机身溢出跨到栏1）。
   `title_center` x 移到 0.42（给右移手机让位）。p0 在生活照之后合成，故溢出部分叠在栏1 上层。
2. **栏1 生活照改整幅真实场景**：原 `gen_layer`（绿幕层，会把草地/宠物毛色等绿色抠掉）
   改为 `ai_image(size=1456x3152 合法竖档，图生图带 shot2 参考)` → `crop_screenshot(cover 到
   1290×2796)` → `overlay_layer(offset=[1290,0] 整格铺满)`。prompt 走 clean_bg，指明主人与
   宠物互动等生活化场景、上下留白供标题。1456x3152 是 canvas_to_size(1290,2796) 的合法档。
3. **删除印章/徽章**：badge_prompt / badge / bg_with_badge 三个 step 全删；bg_with_lifestyle
   直接吃 bg。debug_outputs 里 bg_with_badge 换成 lifestyle。

steps 从 28 减到 26。测试：`tests/test_template_four_panel_showcase.py`（8 用例，结构+关键约束，全绿）。

## 阶段 4 完成 (2026-07-31)

- 产物：`templates/four-panel-showcase.json`（严格按 03-plan.md 落地，28 个 step）。
- 收尾校验通过：`OK four-panel-showcase 28 steps`。
- canvas 标准常量 `{w:1290, h:2796, tiles:4}`；outputs=["tiles"]；debug_outputs 收 bg/三层叠加中间态/wide_final。
- 截图：screenshots/ 无食谱主题图，选现成 dating_1..4.png 填 sample_project（4 张能跑通）；sample_project 主题设为 RecipeKeeper 以贴合 plan 的四句标题文案。
- 无示意图（全走 gen_layer 纯 prompt），未写 _make_*.py。

## 入口参数

- 效果图: `/Users/hql/Downloads/图片/新模板/模板3/20260731-200651.png`
- 模板 id: `four-panel-showcase` (暂拟)
- auto 模式: 否

## 重做原因 (2026-07-31)

用户补充三条硬约束,推翻阶段 1 核心判断:
1. **宽图模式**:整幅 4968×2688 画布,内容可跨图展示,要走 slice_tiles 切 4 栏输出(不是 4 张独立图)
2. 背景不是各栏独立纯色,而是一整张带小点/图案对齐的跨栏背景
3. 图1 社交图标删掉(与业务无关)

旧 spec 按「4 张独立图、各出纯色背景」识的,已备份为 `01-spec.independent-4img.bak.md`。现回阶段 1 参考 `wide-canvas.json` 范例重做。

## 阶段 2.5 订正结论 (旧版,已作废)

- 订正①: 图2 补 resolve_layout(centered_top) 拿 headline_center,省 place_phone (gen_title 强制要 geom)
- 订正②: 图2 生活照不给参考图,inputs=[bg2, 生活照prompt],AI 按主题自由生成相近场景
- 订正③: 图4 去掉顶部 "Instructions" 小字,简化为 背景+手机+底部主标题

## 阶段 2 校验完成 (2026-07-31)

发现 4 条不一致硬错误,已按如下方式处理:

1. **差异1 · 四栏四句不同文案 — gen_title 无 per-step 文案能力(最重)** ✅ 已解决:
   - 效果图四栏标题各异,spec 给每栏配了不同文案
   - 但当时 gen_title 只能画 `ctx.shared.slogan`,无从 params 读 per-step 文案
   - 用户拍板方案B(改代码扩能力)
   - **gen_title.py 已由他人改好**:新增 `_resolve_text(ctx, params)` 函数,优先读 `params.text`,回落 `ctx.shared.slogan`。两条引擎(pil/ai_artword)都已调用它
   - **本模板流程现可继续**,阶段2.5 订正其余差异 + 阶段3 给每个 gen_title step 配 `params.text`

2. **差异2 · 栏1 overlay_layer anchor=center+offset 落到栏2/3 交界(几何硬错误)**:
   - spec 把 anchor 当「相对 tile」,实际 anchor 相对整幅底图算
   - `anchor="center"+offset=[1242,294]` 会把层落到 x≈3081(不在栏1)
   - 待订正:左基锚 + `offset=[tile*格宽+格内x, 格内y]`

3. **差异3 · 栏2 overlay_layer anchor=top-right+offset 飞出画布(几何硬错误)**:
   - `anchor="top-right"+offset=[3384,400]` 算出 x≈7952(画布外),贴纸整块消失
   - 待订正:左基锚 + `offset=[2*1242+格内x, 格内y]`

4. **差异7 · 装饰层与手机前后叠放顺序不统一(中)**:
   - 栏0 徽章在 place_phone 前、栏2 贴纸在 place_phone 后
   - 待订正:阶段三显式定序,参照 wide-canvas「标题一律排最后」纪律

宽画布四大重点均通过核对:tiles=4 链路正确、跨栏对齐机制成立、resolve_layout 按 tile 定位正确、三个关键 handler 全存在。

## 下一步

差异1 已由外部代码改动解决,现继续模板流程:
- 阶段 2.5:订正 spec(修差异2/3/4 + 标 reviewed)
- 阶段 3:编排 JSON plan(每个 gen_title 配 params.text 实现四句不同文案)
- 阶段 4:落盘 templates/four-panel-showcase.json
