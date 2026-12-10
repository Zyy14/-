---
template_id: arched-window
stage: 2
status: draft
depends_on: ["01-spec"]
---

# arched-window 校验报告（02-review）

> ⚠️ **视觉准确性未校**：本环境 Read 工具渲染不出图片（返回「上游协议不支持在工具结果中传图」），
> 本 subagent **看不到 hero.jpeg 像素**。因此「效果图与 spec 的构图/装饰/配色是否对得上」这一维度
> **本报告不覆盖**，归能看图的主上下文另行负责。本报告只覆盖不依赖看图也能独立查的四类：
> 枚举合法性、通用契约、两条编排硬规则、品类替换测试。
>
> 事实源：跑 `.venv/bin/python` 实取全集 + 复算 `core.layouts` 几何，非背清单。

## 结论速览

- 枚举合法性：**全部通过**（handler type / build_prompt template / layout_id / ai_artword style_id 逐个命中当下代码全集）。
- 几何数字：**全部通过**（5 句标题 headline_center + 3 台手机 frame 用真引擎复算，逐个与 spec 完全一致）。
- 通用契约：基本通过，**1 条存疑**（编排概要漏列 tile0/tile2 的 resolve_layout，见差异 7）。
- 两条编排硬规则：**全部通过**（ai_image 仅打底 1 次；机模 PIL 定位 + 结构角色 AI 定位配示意图）。
- 品类替换测试：**独立复核通过**——spec 逐条 instruction 措辞无一句写死品类名词（详见差异 8）。
- 差异总数：**8 条**（0 硬错误 / 5 一致确认 / 2 存疑 / 1 建议补强）。

---

## 一、枚举合法性核对（机械核对，现取代码真值）

实跑取当下全集（2026-08-03，Py3.13 .venv），逐个比对 spec 出现的枚举值：

### 差异 1：handler type 全集
- spec 用到的 type：`load_asset` / `analyze_theme` / `build_prompt` / `ai_image` / `overlay_foreground` / `resolve_layout` / `place_phone` / `gen_title` / `slice_tiles`
- 我核到的（代码全集 21 个）：`add_frame, ai_image, analyze_theme, bottom_mask, build_prompt, crop_screenshot, edge_fade, gen_badge, gen_cards, gen_layer, gen_theme_photos, gen_title, load_asset, overlay_foreground, overlay_layer, photo_collage, pick_person, place_phone, resolve_layout, slice_tiles, top_fade`
- 判定：**一致**（spec 用的 9 个全部命中；HANDLERS.md 文字仍写「19 个」，代码实为 21 个——新增 `edge_fade` / `top_fade`，与本模板无关，不影响本次校验）
- 建议：无需改 spec。

### 差异 2：build_prompt template
- spec 用到：`clean_bg`（打底）、`decor_layer`（背景装饰层 + 前景装饰层）
- 我核到的全集：`clean_bg, decor_layer, decorate, decorate_only, foreground, portrait_bg, title_decor_layer`
- 判定：**一致**。且 `decor_layer` 配 `overlay_foreground`、且「不写字（剥标题字段）」的口径经 HANDLERS.md L121/L128-129 确认——spec 用「装饰层不写字、徽记/帖卡出无字图形」的推理与 handler 真实行为吻合。
- 建议：无需改。

### 差异 3：resolve_layout 的 layout_id
- spec 用到：`centered_top`（tile 0/1/3）、`centered_top_text_bottom`（tile 2/4）
- 我核到的全集（23 个）：含 `centered_top`、`centered_top_text_bottom` 两者
- 判定：**一致**（两个 id 均真实存在、拼写正确）。
- 建议：无需改。

### 差异 4：gen_title(ai_artword) 的 style_id
- spec 用到：`chat_bubble_gradient`
- 我核到的 ai_artword 全集（3 个）：`chat_bubble_gradient, comic_pop_bw, warm_brush_banner`
- 判定：**一致**（命中）。spec 排除 `warm_brush_banner`（锁暖红橙）/`comic_pop_bw`（锁黑白）的理由与「跟主题变、不锁色相」目标自洽，选型合理。
- 建议：无需改。（spec 自记折损：三档字形均固定，`chat_bubble_gradient` 恒圆润气泡形，字形层面不跟主题——此折损属引擎能力边界，非本模板 JSON 可解，记录属实。）

**枚举可行性核对：全部通过（对照 2026-08-03 实跑全集）。spec 无一处引用不存在的能力。**

---

## 二、几何数字复核（确定性、不依赖看图）

按 resolve_layout.py 的真实算法复现：恒喂单格 `(1290,2796)` 算完 → 再 `+tile*1290` 平移 x。
逐个复算并与 spec 对照：

### 差异 5：3 台手机的 frame
- spec 说的：
  - tile1 `centered_top` → `frame:(1419,503,1031,2236)`
  - tile3 `centered_top` → `frame:(3999,503,1031,2236)`
  - tile4 `centered_top_text_bottom` → `frame:(5289,55,1031,2236)`
- 我复算的（真引擎，app_size 竖屏）：tile1 `(1419,503,1031,2236)`；tile3 `(3999,503,1031,2236)`；tile4 `(5289,55,1031,2236)`
- 判定：**一致**（逐值精确相等）。
- 备注：`frame` 的宽/x 对 app_size 有轻微敏感（1206×2622 时宽=1028、x=131），但常见竖屏档（1290×2796 / 1179×2556 / 886×1920）均得 `(…,1031,…)`——spec 取值属主流竖屏档，属正常。

### 差异 6：5 句标题的 headline_center
- spec 说的：tile0 `(645,234)`、tile1 `(1935,234)`、tile2 `(3225,2560)`、tile3 `(4515,234)`、tile4 `(5805,2560)`
- 我复算的：tile0 `(645,234)`、tile1 `(1935,234)`、tile2 `(3225,2560)`、tile3 `(4515,234)`、tile4 `(5805,2560)`
- 判定：**一致**（逐值精确相等）。且实验证明 headline_center 对 app_size 不敏感（4 种尺寸恒得同值），故 tile0/tile2「无专属手机截图、随便喂一张取 app_size」不影响标题落点——spec L91 的说明成立。
- 备注：标题或顶（234，centered_top）或底（2560，text_bottom）与 brief 4.1「标题或顶或底」自洽。

---

## 三、通用契约核对

### 差异 7：编排概要漏列 tile0/tile2 的 resolve_layout（存疑，建议补强）
- spec 说的：逐张段（图1/图3）明确 tile0、tile2 各要 `resolve_layout(…, tile=n)` 取 headline_center；
  但「编排概要」第 5 步只写「三台手机：resolve_layout(tile 1/3/4) → place_phone」，第 7 步「5 句标题 gen_title」
  未显式说明 tile0/tile2 的 headline_center 从哪来（这两格无手机、第 5 步不覆盖它们）。
- 我核到的：gen_title 需要 headline_center（PIL 定位）；tile0/tile2 无手机 → 第 5 步的 resolve_layout 不含它们
  → 若阶段 3 照编排概要直译，tile0/tile2 的 gen_title 会缺 geom 来源。逐张段其实已给了这两格的 resolve_layout
  意图（图1 L90/L93、图3 L129/L131），只是概要没并进去。
- 判定：**存疑**（不是能力错误，是概要与逐张段的粒度不一致，易被阶段 3 漏实现）。
- 建议：编排概要补一句——**5 格都要各自 resolve_layout**（tile0/tile2 也要，只是产物只用 headline_center、frame 弃用），
  或把第 5 步改成「5 次 resolve_layout(tile 0..4)，其中 1/3/4 的 frame 喂 place_phone，全部 headline_center 喂 gen_title」。
  另注明 tile0/tile2 resolve_layout 的 inputs 要喂哪张截图（当前 load_asset 只列了 4 张 = 格2/3/4/5 的截图，hero 无专属截图，
  需指明 tile0 的 resolve_layout 借用哪张 shot 取 app_size）。

**其余通用契约（一致，逐条确认过）**：
- **inputs 只后引前**：编排 8 步为严格线性 DAG（load→analyze→build_prompt/ai_image→背景装饰→手机→前景装饰→标题→slice），
  每步只引更早的产物（decor_layer 引 theme + 底图；place_phone 引 resolve_layout + 底图；前景装饰引已叠手机图），
  无前向/自/环引用。**一致**。
- **analyze_theme 只一个且喂全部截图**：概要第 2 步「analyze_theme（喂全部截图，一次定主题）」，下游 build_prompt/gen_title
  只读同一份 theme。**一致**。
- **每张几何一处算**：tile1/3/4 由 resolve_layout 出 geom，place_phone 与 gen_title 共引同一个 geom（frame + headline_center 同源）。
  **一致**（符合 resolve_layout「几何真源单点产出」设计）。
- **outputs id 存在**：`outputs:["tiles"]`，slice_tiles 那步 id 需命名为 `tiles`——概要第 8 步「slice_tiles → outputs:['tiles']」意图明确，
  阶段 3 落 JSON 时对齐 step.id=tiles 即可。**一致（意图层面）**。

---

## 四、两条编排硬规则

### 规则一 · ai_image 只在打底出现
- 我核到的：全链路 `ai_image` 仅第 3 步 1 次（出整幅 6450×2796 底图，此时尚无需保护的底图）。此后
  背景装饰层/前景装饰层全走 `build_prompt(decor_layer)+overlay_foreground`（绿幕抠绿贴回、底图像素级保留），
  手机走 `place_phone(composite)`，标题走 `gen_title(ai_artword)` 贴回——**无一处在底图成型后再 ai_image 整张重画**。
- 判定：**通过**。

### 规则二 · PIL 能定就 PIL，示意图只在 AI 定位时才需
- 我核到的：手机（tile1/3/4）位置由 `resolve_layout` 给数字 frame + `place_phone(composite)` 确定性摆位；
  标题位置由 `resolve_layout` 的 headline_center 数字定。结构角色（相框/情境照/社交卡/挂卡/徽记/横幅/气泡）
  layout 表无法表达其形态 → 走 `overlay_foreground` + 示意图钉死位置 + prompt 压版式。
  「位置由 AI 定的配示意图、由 PIL 定的给数字」对应关系正确。
- 判定：**通过**。
- 备注：示意图（背景装饰示意图、前景装饰示意图）spec 明确留给阶段 3 制备，本 spec 只定角色与位置意图——分工正确。

---

## 五、★品类替换测试（重点 · 独立复核）

逐条读 spec 每个 build_prompt(decor_layer) instruction 的措辞（散见逐张段「落地」+ 三节规则三表 + 编排概要 4/6 步），
独立判定有无写死品类名词，并各自代入「球类运动社区」验：

### 差异 8：六项签名装饰 instruction 措辞（一致 · 通用性成立）
- spec 说的（逐条措辞，均为**结构角色 + 主题字段**）：
  1. 拱顶窗框 → 「开口位放一个裹一张情境照的主题相框，形状呼应 `icon_motif`/`vibe_words`」
  2. 遮阳篷 → 「顶部一条横贯整幅、用 `accent_color`、呼应 `icon_motif` 的主题横幅」
  3. 圆形照片气泡 → 「四周漂浮数枚圆形照片气泡，内容呼应 App 主题」
  4. 荣誉徽章 → 「一枚荣誉徽记，环内母题由 `icon_motif` 诠释」
  5. 晾衣绳挂卡 → 「一簇悬挂/串联的主题小卡片」
  6. 四角图标 → 「四角点缀 `icon_motif` 派生的小装饰」
- 我独立核到的：逐句读，**无一句出现「面包/羊角包/遮阳篷/晾衣绳/糖果条纹/裱花/法棍」等烘焙具体名词**，
  也无「篷/绳/环」这类锁死单一品类的形状硬词——全部抽象为「相框/横幅/气泡/徽记/悬挂卡片/角落点缀」结构角色，
  形状语义交 `icon_motif`/`accent_color`/`vibe_words` 现诠释。
  代入球类社区逐条仍成立：看台弧顶相框 / 球队记分横幅 / 球员照气泡 / 奖杯绶带徽记 / 记分板挂卡 / 篮球哨子角标——
  出的是「球队色底 + 运动结构装饰」，不是「贴着篮球的面包店」。
- 判定：**一致**（过 brief 4.4 判据）。
- 存疑提示（留阶段 3 盯）：spec 逐张段的**散文描述**里仍出现「有人在裱花」「举面包」「纸杯蛋糕」「法棍」等词，
  但这些是**描述效果图内容/意图**的文字，**不是要写进 JSON 的 instruction**（编排概要第 4/6 步的 instruction 是
  「相框+情境照+社交卡」「横幅+气泡+徽记+挂卡+角标」的角色缩写）。**风险点**：阶段 3 把逐张段散文误当 instruction 直写，
  就会漏进品类名词。建议阶段 3 落 JSON 时，instruction 一字一句照规则三表的抽象措辞写，不得从逐张段散文摘句。

---

## 六、附：非阻断观察（供主上下文参考，非差异）

- **6450 宽 ai_image 的合法档**：实跑 `canvas_to_size(6450,2796)="3152x1360"`（对比 5160→`3152x1712`）。
  即整幅底图实际只出到 3152×1360 再放大到 6450×2796，横向像素密度比 wide-canvas(5160) 更稀。
  这是 spec「共享段·画布」已自记的质量/耗时风险点，**归阶段 3 实跑 + 主上下文人眼核**，非本报告可裁。
- **视觉维度全部未校**（拱窗/横幅/气泡/徽记/挂卡的形态与效果图是否对得上、5 格意图与格序是否属实、
  配色字体是否吻合）——环境无法看图，归主上下文。本报告的「通过」仅限枚举/几何/契约/编排/措辞五个非视觉维度。

## 七、给主上下文的下一步
主上下文读本 review，逐条与用户确认。最需拍板的 2 条：
1. 差异 7（编排概要补 tile0/tile2 的 resolve_layout，并指明其 inputs 借哪张截图）——避免阶段 3 漏实现标题落点。
2. 差异 8 存疑提示（阶段 3 instruction 须照规则三表抽象措辞写、勿从逐张段散文摘句）——守住通用性判据。
确认后回写 01-spec.md「五、订正记录」并标 reviewed。
