---
template_id: pink-journal
stage: 2
status: draft
depends_on: ["01-spec"]
---

# pink-journal 独立校验（02-review）

## 视觉重点基线（先于阅读 01-spec）

参考是五张各自独立的竖版上架图：浅灰竖缝只是拼图展示间距，并非待跨越的构图内容。全套以粉色渐变、白色圆点/闪光、圆角白卡和荧粉描边统一。

| 图 | 一眼焦点与优先级 | 不可丢失关系 | 最可能范式 |
| --- | --- | --- | --- |
| 1 | 人物手持护肤本（P0）；顶部大标题、底部条目贴纸（P1） | 人物居中大面积；运行时标题在顶部；底部 journal/头像/胶囊为辅助结构 | 单图底图 + 人物/贴纸透明层 |
| 2 | 右侧斜放长手机（P0）；左侧三张 Day 卡、顶部标题（P1） | 卡簇左上→右下错位并压住手机左缘 | 单图 + PIL 手机 + gen_cards |
| 3 | 日历/照片长手机、底部 No.1 桂冠（P0）；顶部标题（P1） | 日历和照片均在同一手机屏内；桂冠居中在机下 | 单图 + PIL 手机 + gen_badge |
| 4 | 后层表单手机和下方上溢详情面板（P0）；顶部标题（P1） | 面板从下向上覆盖主界面；不是 before/after | 单图 + 手机 + 透明详情层 |
| 5 | 纵向内容流手机（P0）；顶部标题/稀疏闪光（P1） | 标题在顶端；内容卡在手机内向下递进；不借相邻图承接 | 单图 + PIL 手机 + 轻装饰 |

全套最多三条不可丢失关系：① 粉色圆润视觉系统一致；② 每图标题都在顶部安全区；③ 图 2 卡簇、图 3 桂冠、图 4 上溢详情分别是差异化重点。

## 与 01-spec 的逐项核对

### 差异 1：共享段 → 画布与模式 / 范式决策与视觉重点
- 文档说的：五格是“连续横幅”，图 3 主机和图 5 左缘 UI 明确跨接缝；“横向阅读与跨格接续”是 P0，据此选宽画布。
- 我看到的：五张竖图之间均有约 15–32px 的浅灰展示缝；所有可读主体止于各自图内。图 3 主机在第三图内，图 5 左缘没有来自图 4 的可读 UI 延续。
- 判定：不一致（P0，选错范式证据）。
- 建议：删除“跨格接续”这一 P0 与范式理由。默认按五张独立图编排；若仍保留 tiles:5，只把它定义为批量切图便利，明确元素不得跨 tile。

### 差异 2：图 1 · 人物日记开场 → 标题区域与排版
- 文档说的：标题区域是 rect_norm:[.05,.02,.90,.16]，但实际采用 g0.headline_center=(645,2560) 的底部标题；manifest title 也在 [.05,.78,.90,.16]。
- 我看到的：最大、最先读到的 Post 位于顶部约 y=.03–.16；底部 Today's Mask Journal 是与条目贴纸共同构成的辅助 journal 文案，不应替代运行时 slogan。
- 判定：不一致（P0）。
- 建议：运行时 gen_title 改为顶部 centered_top 的 headline_center=(645,234)（宽图时为 tile 0 的绝对值），title zone 固定 [.05,.02,.90,.16]；底部 journal 仅作为 hero_layer 内的非 slogan 结构。

### 差异 3：图 5 · 内容流管理 → 标题区域与排版 / 几何数字
- 文档说的：图 5 用 centered_top_text_bottom、headline_center=(5805,2560)，manifest title 在底部 [.05,.78,.90,.16]。
- 我看到的：Manage Your Skincare 位于顶部约 y=.03–.17；底部只有手机导航，没有标题槽位。
- 判定：不一致（P0）。
- 建议：改为 layout_id: centered_top、tile 4 绝对 headline_center=(5805,234)、title zone [.05,.02,.90,.16]；手机 frame 随该布局重新从 resolve_layout 取值，勿沿用 [5289,55,1031,2236]。

### 差异 4：图 3 · 时间回顾与桂冠 → 前景主体 / temporal_layer
- 文档说的：主手机外另以 temporal_layer 在 [.10,.49,.80,.29] 贴“时间结果内容”，列为 P1。
- 我看到的：日历、照片结果、底部导航都在同一长手机的屏内；手机外只有下方居中的 No.1 桂冠，没有独立时间/结果浮层。
- 判定：文档编了不存在的能力（视觉层级）（P1）。
- 建议：删除 temporal_layer 与 manifest.temporal_result；时间回顾只保留为 p2 的截图承载条件，保留 g2 → p2 与 gen_badge。若需强化时间感，仅用不遮挡手机的低密度 decor_layer。

### 差异 5：图 1、图 5 → P0/P1 优先级与结构预演
- 文档说的：图 1、图 5 的顶部主标题在 spec/manifest 均被预演成底部 P1。
- 我看到的：两图均先读顶部大标题，再读人物/手机；这是首屏阅读路径，非 P2 字体细节。
- 判定：不一致（P0）。
- 建议：按差异 2、3 同步更新 manifest 的 title.rect_norm/headline_center，并重做 skeleton/overlay，检查标题不压住人物头部或手机刘海。

### 一致汇总
- 粉色柔和背景、白色星点/圆点、白色圆角 UI 卡与高饱和粉边：一致。
- 图 2 的“右侧倾斜手机 + 左侧三张递进卡”及 centers:[[.22,.57],[.36,.47],[.51,.64]]、angles:[-10,-4,7] 的方向：一致。
- 图 3 的“主机 + 下方居中 No.1 桂冠”及 gen_badge(out_size:[520,360], size:"2048x2048")：一致；该 size 通过出图尺寸硬闸。
- 图 4 的后层主界面、前层详情面板自下向上覆盖：一致，且不是 before/after 对照。
- 单个 analyze_theme 供背景/装饰 prompt，ai_image 仅作单格 bg_tile 后 stitch_tiles：一致。
- screenshot/slogan 不绑定业务功能或固定文案，只分配版面槽位：一致。

## 能力可行性核对

核对时间：2026-08-11 16:13:49 CST；已按阶段命令从当前代码读取全集。

- step type：analyze_theme、build_prompt、ai_image、stitch_tiles、resolve_layout、place_phone、gen_layer、overlay_layer、gen_cards、gen_badge、slice_tiles 均已注册。
- build_prompt template：clean_bg、foreground、decor_layer 均存在。
- layout_id：centered_top_text_bottom、centered_top_tilt_left_5、centered_top_tilt_right_5、centered_top 均存在。
- gen_title(pil) 的 text_style_id: big_first 存在。
- gen_title 的 slogan_index：真实代码支持 ctx.shared.slogans[index]；ProjectInput 也有 slogans。索引 0..4 合法，阶段 3 sample_project.slogans 必须至少 5 项，否则回落全局 slogan。
- gen_badge 未写 main_text/sub_text，会走动态信任文案；符合不写死 No.1 文案要求。

能力可行性核对：全部通过。未发现引用不存在的 handler、prompt template、layout、文字样式或艺术字样式。

## 两条硬规则核对

- 规则一：一致。ai_image 仅用于 bg_tile；其后 hero、详情、装饰均走 gen_layer → overlay_layer，手机/卡簇/徽章均为透明层或 PIL 合成。
- 规则二：部分不一致。手机、标题、卡簇、徽章和详情面板均有 PIL 数字定位，图 1 hero 的允许区域也在 manifest；但 temporal_layer 并非参考中的独立对象，应删除。图 4 详情层内部可 AI 生成、整体 bbox 由 overlay_layer(offset:[3930,1580]) 定：一致。

## 视觉重点与输入边界核对

- P0/P1：图 1、图 5 顶部标题误落到底部，“跨格接续”误列 P0；见差异 1–5，均为高优先级。
- 其余 P0/P1 有 JSON 预期落点：图 1 hero、图 2 phone/cards、图 3 phone/badge、图 4 main phone/detail panel、图 5 phone。修正顶部 title 后才完整。
- 输入边界：截图只受手机/内容流的视觉密度约束；slogan 只受区域、两行容量和 slogan_index 约束：一致。
- 多实例：五个 gen_title 均规划显式 slogan_index:0..4、没有 params.text，不依赖全局单值；阶段 3 sample project 须提供至少五条 slogans。

## 结构预演核对（P0/P1）

已对照 01-layout-manifest.json、01-layout-skeleton.png、01-layout-overlay.png。

- tile-1 的 phone/card/title、tile-2 的 phone/badge/title、tile-3 的 phone/detail panel/title：相对位置与 z_order 一致，且未允许 AI 重画底图。
- tile-0、tile-4 的 title overlay 均在底部，与参考顶部大标题明显错位：高优先级；按差异 2、3 改 manifest 的 title.rect_norm/headline_center 并重做预演。
- tile-2 的 temporal_result 预演为手机下半部大面积 AI 区域，参考没有对应独立层：高优先级；删除 temporal_result 和 temporal_layer。
- manifest 未漏列修正前的 P0/P1；问题在于以上对象的类别/几何不符。

## 建议处理顺序

1. 确认是否放弃“跨格”契约，并确定独立五图或仅批量切片的实现。
2. 图 1、图 5 主标题改回顶部并重做结构预演。
3. 删除图 3 不存在的 temporal_layer。
4. 阶段 3 sample project 提供五条非空 slogans，覆盖 slogan_index:4。

下一步：主上下文读本 review，逐条跟用户确认，回写 01-spec.md 标 reviewed。
