# 背景多样性维度抽取 —— plan 系列总纲

## 为什么有这个系列
大批量(100~200 套)AI 背景高度重复。根因经代码核实有三条:
1. 背景池 `core/bg_prompt.py` 共 53 条,46/53 是粉/紫/品红**双色撞色**,颜色维度严重偏,且全是「高饱和亮底 glossy」——整池**无深暗底**。
2. `core/prompt_builder.py` 的 `rule_2_space` / `rule_3_decorations`(约 416~448 行)是**字字相同的固定字符串**,100 张图收到完全一样的装饰指令,骨架雷同。目前**零随机**(代码里 `random` 只服务模特参考图 `_dedup_picker`)。
3. 只有 fragment 命中 `_DECOR_KEYWORDS`(prompt_builder.py:79~86)时,`fragment_has_decor`(:408)才跳过那段固定铁律、改用片段自身——这是打破结构重复的**唯一开关**。

用户的核心方针:**单纯往池子加背景 prompt 不够**。要从真实背景样本里**归纳与配色正交的维度**,用「配色 × 维度」做**乘法**扩多样性,而不是加法堆条目。

## 运行方式(重要)
本系列不在仓库根 `plans/`,而在 `plans/bg-diversity/` 子目录。plan_runner 的 `discover_plans` 只扫一层、不递归,所以**必须显式指定目录**:
```
.venv/bin/python scripts/plan_runner.py lint   --plans-dir plans/bg-diversity
.venv/bin/python scripts/plan_runner.py status --plans-dir plans/bg-diversity
.venv/bin/python scripts/plan_runner.py run     --plans-dir plans/bg-diversity
```
本总纲文件名以 `_` 开头(`_README.md`),会被 `discover_plans`(第120行 `name.startswith("_")`)自动跳过,不当成 plan。

## 组织决策(已定)
**每个 plan 自包含改代码**:每张图对应一个 plan,自己读图、抽维度、直接改 `core/prompt_builder.py` / 调度器。**不设前置「骨架 plan」**。
因多个 plan 会改同一文件,**用 `depends_on` 严格串行**(NN 依赖 NN-1 的 plan_id),绝不并行执行同系列 plan。第一个真正动 rule_2/3 或新增调度器维度的 plan,顺带把「死写字符串 → 可随机抽取的清单/维度」这一机制骨架一并落好,后续 plan 往清单里追加取值即可。

## 每个 plan 的标准动作(三步,固定不变)
后续用户会陆续给一批背景图,**每张图对应一个 plan**。每个 plan 做且只做:
1. **读图**:读 plan frontmatter 里 `image:` 指向的背景图(在 `/Users/hql/Downloads/图片/背景/`,不在仓库内)。plan 正文须先把「肉眼可见特征」文字化记下(供无法读图时复现判断)。
2. **抽维度**:像总纲维度表那样,逐条判断这张图在各正交轴上的取值;**若发现新轴**,先追加进本 README 的维度表(所有 plan 共享同一张表)。
3. **改代码**:把抽出的取值落到代码——归为下面两类落点之一,并跑窄化验收。

## 两类落点(抽出的维度往哪改)
- **调度器维度**(每套随机抽一次,像 palette/font):适合「整套统一、跨套不同」的宏观轴,如**明度基调、色数、光纹理方向**。做法参照 [[scheduler-plan-state]]:在 `_pick_variant_styles` / `core/scheduler.py` 加新维度 + 追加一句 prompt 指令,`bright`/默认档不追加(零回归)。因一套 4 张共用一张背景(`core/cache_manager.py` 缓存键 = `batch_stamp+variant`),随机只需生成时抽一次即天然满足套内一致。
- **rule_2/3 随机清单项**(每次生成随机拼装):适合「装饰细节」微观轴,如**装饰分布、密度、母题**。做法:把 prompt_builder 里死写的 rule_2/rule_3 改成从清单 `rng.sample` 抽几项拼装,`rng` 由 `variant`/`batch_stamp` 派生保证可复现。

## 累积维度表(每个 plan 都可能往这里补取值/加轴)
| 轴 | 落点建议 | 现池现状 | 已见取值(← 样本) |
|---|---|---|---|
| 明度基调 | 调度器维度 `bg_lightness` | 全亮底 | 亮 `bright`(默认,零回归,背景16/背景17/背景18/背景20) / 深暗对比 `dark_contrast`(暗顶→亮底,背景.png/背景11/背景222/背景30[单色品红,中心 App mockup 剔除后]) / 压暗 `deep_moody`(通体深暗低调,无过曝区,背景2[单色紫]) / 亮顶暗底 `bright_top_fade`(亮顶→暗底,与 dark_contrast 反向,背景10/背景15/背景4[单色品红,亮暗由饱和度驱动 V 恒 1.0]/背景8[单色蓝紫,V+饱和度双驱动]) / 对角角落 `corner_glow`(暗上角→亮对下角,对角走向,背景13/背景19[蓝紫]/背景23[品红]) / 对角阴影 `corner_shadow`(亮上角→暗对下角,corner_glow 的反相,背景26[单色紫]) / 纵向谷形 `vertical_valley`(亮顶+亮底、竖直中段最深最饱和,背景21[品红]/背景3[紫品红]) / 纵向脊峰 `vertical_crest`(深饱和顶缘+底缘、上中部淡亮脊峰,vertical_valley 的反相,背景22[品红]/背景24[紫品红]) / 横向扫掠 `horizontal_sweep`(亮左→暗右纯横向,本系列首个横向方向,背景9[单色青绿]) ；先等概率 |
| 色数 | 调度器维度 | 46/53 撞色 | 单色(背景.png/背景1/背景18[蓝紫]/背景2[紫]/背景8[蓝紫,配色池新增 `mono_blue_indigo` 蓝紫单色渐变]) / 双色撞色 |
| 光纹理方向 | 调度器维度 `bg_light_texture` | 无 | 无 `none`(默认,零回归,背景15/背景18) / 纵向光帘 `vertical_veil`(背景1) / 放射 `radial_sunburst`(背景16/背景17/背景2/背景20,中心辉光同心衰减) / 斜束 `diagonal_beam` / 向心晕影 `radial_vignette`(中心最暗→向边缘渐亮,radial_sunburst 的反相;背景27[deep_moody×]/背景29[bright×单色紫]) ；先等概率 |
| 装饰分布 | rule_3 随机项 `_DECOR_DISTRIBUTIONS` | 死写"四角更密往下渐稀" | 四角聚集(背景.png)/满屏均匀`evenly full-frame`(背景1)/边缘 |
| 装饰密度 | rule_3 随机项 `_DECOR_DENSITIES` | 固定一档 | 默认(index0,空串零回归)/密 `dense`(背景1) |
| 装饰母题 | rule_3 随机项 `_DECOR_MOTIFS` | 星芒为主 | 实心bokeh爱心(背景.png)/线稿轮廓爱心`line-art outline`(背景1)/星芒/几何 |
| 规则图案铺底 | 调度器维度 `bg_pattern`(与 rule_3 自由装饰语义相反,显式豁免 never-a-row) | 无 | 无 `none`(默认,零回归) / 星星网格 `star_grid` / 波点网格 `dot_grid` / 半调网点 `halftone_grid` / 爱心网格 `heart_grid` / **棋盘格纹 `checker_grid`**(棋盘/菱形格,顶部密往下渐隐,背景8——FFT 主周期 x≈44.5px/y≈44.1px,顶部残差 6.66→中部 1.94,低对比故初次高对比阈值漏检) ；先等概率 |

### 机制骨架落点(plan 01 已建,后续 plan 只往清单追加取值)
- `core/prompt_builder.py`：rule_2/3 拆成「清单 + 拼装」——`_SPACE_DEPTH_CUES` / `_DECOR_MOTIFS` / `_DECOR_DISTRIBUTIONS` 三个清单 + `_build_rule_2_space` / `_build_rule_3_decorations`(rng=None 全量按序拼装=逐字还原老字符串,零回归;rng 非空 `rng.sample` 抽取)。**后续 plan 往这三个 tuple 追加取值即可**。
- `bg_lightness` 明度基调：`BG_LIGHTNESS_IDS` + `_BG_LIGHTNESS_FRAGMENTS`(bright 无文本);已进 `core/scheduler.py` 的 `_DIMENSIONS` 与 `app.py` `_pick_variant_styles`(等概率随机,仅 AI 背景),经 `generate_single`→`build_background_prompt(bg_lightness=)` 下传;非 bright 档同时激活 rng 随机装饰拼装(rng 由 variant 派生,同套可复现)。**plan 03 追加 `bright_top_fade`**(亮顶→暗底,与 dark_contrast 反向)、**plan 05 追加 `corner_glow`**(暗上角→亮对下角,对角走向,区别于既有纯纵向与无方向压暗)、**plan 13 追加 `vertical_valley`**(亮顶+亮底、竖直中段最深最饱和,对称纵向谷形,区别于单调纵向的 dark_contrast/bright_top_fade)、**plan 14 追加 `vertical_crest`**(深饱和顶缘+底缘、上中部淡亮脊峰,vertical_valley 的镜像/反相——深边缘夹亮内脊,亮暗由饱和度驱动而非 value)、**plan 18 追加 `corner_shadow`**(亮上角→暗对下角,对角走向,corner_glow 的反相——恰如 bright_top_fade 之于 dark_contrast)、**plan 25 追加 `horizontal_sweep`**(亮左→暗右**纯横向**扫掠,本系列首个横向方向——既有八档全为纵向/对角/无方向,无横向;plane fit dLum/dX 远大于 dLum/dY,来自 背景9)——只往 `BG_LIGHTNESS_IDS`/`_BG_LIGHTNESS_FRAGMENTS` 加一档,scheduler/app 因读 `set/list(BG_LIGHTNESS_IDS)` 自动纳入,零改动扩散。
- `bg_light_texture` 光纹理方向(plan 02 建)：`BG_LIGHT_TEXTURE_IDS` + `_BG_LIGHT_TEXTURE_FRAGMENTS`(none 无文本,零回归);同样进 `_DIMENSIONS` / `_valid_dimension_ids` / `_pick_variant_styles`(等概率随机,仅 AI 背景),经 `generate_single`(新增 `bg_light_texture=` 参数)→`build_background_prompt` 下传,并写入 input_meta / recompose 从 meta 取回。非 none 档追加一句极淡光纹指令,叠加不 replace,**不**触发 rng 装饰随机(那由 bg_lightness 控)。**plan 19 追加 `radial_vignette`**(中心最暗→向边缘渐亮的向心晕影,radial_sunburst 的几何反相——恰如 bright_top_fade 之于 dark_contrast——来自 背景27)——只往 `BG_LIGHT_TEXTURE_IDS`/`_BG_LIGHT_TEXTURE_FRAGMENTS` 加一档,scheduler/app 因读 `set/list(BG_LIGHT_TEXTURE_IDS)` 自动纳入,零改动扩散。
- 装饰密度 `_DECOR_DENSITIES`(plan 02 建)：rule_3 第三条随机项(index0=空串零回归);`_build_rule_3_decorations` 在 rng 非空时 `rng.choice` 抽一档拼到 rule_3 末尾。

## 样本 → plan 对应
- 背景.png → `01-bg-magenta-dark-contrast.md`(明度=深暗对比, 分布=四角, 母题=实心爱心bokeh)
- 背景1.png → `02-bg-pink-even-sparkle.md`(明度=亮, 光纹理=纵向光帘, 分布=满屏, 密度=密, 母题=线稿爱心)
- 背景10.png → `03-bg-10.md`(明度=**亮顶→暗底** `bright_top_fade` 新取值, 单色青绿[配色池范畴], 分布=上半屏星芒[已覆盖])
- 背景11.png → `04-bg-11.md`(**全已覆盖，无代码改动**：明度=暗顶→亮底 `dark_contrast`[01], 单色紫[配色池范畴], 分布=上半屏聚集[默认档], 密度=中[默认档], 母题=星芒+bokeh[已覆盖])
- 背景13.png → `05-bg-13.md`(明度=**对角角落** `corner_glow` 新取值[暗上角→亮对下角,对角走向], 单色品红/玫红[配色池范畴], 无新分布/密度/母题/正交轴)
- 背景15.png → `06-bg-15.md`(**全已覆盖，无代码改动**：明度=亮顶→暗底 `bright_top_fade`[03], 单色粉/玫红[配色池范畴], 纯纵向渐变无装饰[相对亮斑/near-white 全 0], 光纹理=none[默认], 无新正交轴)
- 背景16.png → `07-bg-16.md`(**全已覆盖，无代码改动**：明度=亮 `bright`[默认档], 单色粉/玫红[配色池范畴,hue≈327], 光纹理=**放射 `radial_sunburst`**[既有取值,plan 02 建轴,本图为其首个样本——中心质心 0.55/0.44 同心明度衰减], 无可辨离散母题[near-white 0.7%], 无新正交轴)
- 背景17.png → `08-bg-17.md`(**全已覆盖，无代码改动**：明度=亮 `bright`[默认档,竖直 band4 峰值/全局 L≈0.89], 双色暖调**高饱和撞色**桃橘珊瑚 hue16~49 + 粉红 hue358/sat≈0.90[配色池范畴], 光纹理=**放射 `radial_sunburst`**[既有取值,本图为其第二个样本——最亮质心居中/四角衰减], 无可辨离散母题[near-white≤0.3%], 无新正交轴)
- 背景18.png → `09-bg-18.md`(**全已覆盖，无代码改动**：明度=亮 `bright`[默认档,val 0.93/std 0.03 通体平无方向], 单色蓝紫/长春花[配色池范畴,hue≈248° sat0.22 偏淡], 光纹理=none[质心近中心但 std 仅 0.03,无衰减], 无背景装饰[测到的亮块是居中 App 手机截图 mockup=产品内容,非背景母题], 无新正交轴)
- 背景19.png → `10-bg-19.md`(**全已覆盖，无代码改动**：明度=**对角角落 `corner_glow`**[既有取值,plan 05 建,本图为其第二个样本——右上区暗~111/左下角亮168,亮质心 0.25/0.92], 单色蓝紫[配色池范畴,hue 215~237°], 光纹理=none[明度全由对角渐变解释], 无可辨离散母题[near-white 0.00%/mid-band 亮斑 0.000%], 无新正交轴)
- 背景2.png → `11-bg-2.md`(**全已覆盖，无代码改动**：明度=**压暗 `deep_moody`**[既有取值,plan 01 建,本图为其**首个样本**——全局 lum 82.6/std 35.9,val<0.4 占 18%,near-white 各带 0.00%,通体深暗无过曝], 单色紫/品红[配色池范畴,hue 270~360°/sat 0.74], 光纹理=**放射 `radial_sunburst`**[既有取值,本图为其第三样本——亮质心 0.57/0.19 上中部同心衰减,横向亦向中心聚集故非纯纵向], 无可辨离散母题[各带精细亮斑近 0], 无新正交轴。本图是 deep_moody × radial_sunburst 两既有取值的**新组合（乘法）**)
- 背景20.png → `12-bg-20.md`(**全已覆盖，无代码改动**：明度=亮 `bright`[默认档,全局 lum 212.4/std 21.4/val 0.973,竖直峰值在中部 band3~4,无强方向], 单色粉/品红[配色池范畴,hue 集中 300~360°/sat 0.222 偏淡], 光纹理=**放射 `radial_sunburst`**[既有取值,plan 02 建轴/背景16 首用,本图为其**第四个样本**——同心环明度衰减 center 238.7→225→209→外 203.1,9×9 网格最亮质心在中部绕之衰减], 无可辨离散母题[near-white 集中顶部渐变噪声,mid-band 亮斑近 0], 无新正交轴)
- 背景21.png → `13-bg-21.md`(明度=**纵向谷形 `vertical_valley`** 新取值[亮顶 band0≈183→中部最暗 band5≈144→亮底 band9≈174,5×5 顶行≈187/底行≈179/中行≈140;val 均值 0.992 全高、中段的「暗」是同色相里最深最饱和段 sat 0.581,故落明度基调轴而非降 value;区别于单调的 dark_contrast/bright_top_fade、无方向的 deep_moody、对角的 corner_glow], 单色品红/玫红[配色池范畴,hue 100% 落 300~360°], 分布=顶底稀疏点缀[near-white 仅 band0=0.30%/band9=0.66%,中段全 0], 光纹理=none[同心环 center 149→edge 179 边缘更亮,与 radial_sunburst 相反,明度全由谷形解释], 无新正交轴)
- 背景22.png → `14-bg-22.md`(明度=**纵向脊峰 `vertical_crest`** 新取值[深饱和顶缘 sat0.88+底缘 sat0.63、上中部 band3 淡亮脊峰 sat0.44,竖直亮度 111→198(band3 峰)→144;关键 val 几乎全 1.0,亮暗由**饱和度**驱动;是 `vertical_valley` 的镜像/反相——深边缘夹亮内脊 vs 亮边缘夹深中段], 单色品红/玫红[配色池范畴,hue 100% 落 300~360°], 无可辨离散装饰[near-white 各带 0.000%,明暗全由饱和度渐变解释], 光纹理=none, 无新正交轴)
- 背景222.png → `15-bg-222.md`(**全已覆盖，无代码改动**：明度=**暗顶→亮底 `dark_contrast`**[既有取值,plan 01 建/背景.png/背景11 同方向——纵向 band0 lum 117→band6 峰 164→plateau ~160,顶缘最饱和 sat0.795→中下 ~0.60;val 0.980/val<0.4=0% 通体明亮,「暗」在顶而非压暗,排除 deep_moody;方向与 bright_top_fade 相反;top L139/M137/R129 vs bot L149/M160/R176 横向近均匀故非对角 corner_glow;非对称故非 valley/crest], 单色品红/粉[配色池范畴,hue 直方图 300+330 主导 16162 计数], 光纹理=none[无同心/斜束衰减,明度全由 dark_contrast 纵向解释], 无可辨离散母题[near-white 各带≈0、bright-speck 0%、bright-outlier 0.083%、无中心 mockup 块], 无新正交轴)
- 背景23.png → `16-bg-23.md`(**全已覆盖，无代码改动**：明度=**对角角落 `corner_glow`**[既有取值,plan 05 建,**第三样本**——背景边距[避开中心 App mockup]左边距纵向 145.6→201.1,四角 TL155/TR151/**BL201**/BR162,最亮质心落左下角,「暗上区→亮对下角」对角走向;区别于纯纵向 dark_contrast(底部横向均匀)、无方向 deep_moody(val0.954/val<0.4=0 通体明亮「暗」仅上区);左边距 sat 顶0.61→底0.29 越亮越淡], 单色品红/粉[配色池范畴,hue 300~330° 主导 6659+3775/sat0.533], 光纹理=none[明度全由对角渐变解释], 无可辨离散母题[边距 bright-speck 0.85% 中位8px 零星噪声,大组件为中心 mockup 边缘], 无新正交轴)
- 背景24.png → `17-bg-24.md`(**全已覆盖，无代码改动**：明度=**纵向脊峰 `vertical_crest`**[既有取值,plan 14 建/背景22 首用,**第二样本**——竖直 10 带 lum 109(band0)→166(band3 峰)→103(band9),深饱和顶缘 band0 sat0.878+深饱和底缘 band9 sat0.762 夹住上中部 band3 最淡最亮脊峰 sat0.530;关键 val 全带 0.86~0.99、val<0.4=0%,亮暗由**饱和度**驱动;对称纵向脊峰,区别于单调纵向 dark_contrast/bright_top_fade、无方向 deep_moody、对角 corner_glow、及反相的 vertical_valley], 单色紫/品红[配色池范畴,hue 直方图集中 270~360° 共 15833/sat0.705], 光纹理=none[明度全由 vertical_crest 纵向解释,无同心/斜束衰减], 无可辨离散母题[背景板 near-white 各带 0%;底部 band6~9 bright-speck 5.6%→20% 是下半屏 App 手机截图 mockup=产品内容非背景装饰,同背景18], 无新正交轴)
- 背景26.png → `18-bg-26.md`(明度=**对角阴影 `corner_shadow`** 新取值[亮上角→暗对下角的对角渐变,是既有 corner_glow 的反相——恰如 bright_top_fade 之于 dark_contrast;四角 TL107/TR153/BL118/**BR24**(右下角极暗),最亮质心落 (0.38,0.35) 上左/中区,横向落差强 mid L178→R120/bot L131→R54(非纯纵向,排除 dark_contrast/bright_top_fade/valley/crest),竖直饱和度单调 band0 0.62→band9 0.79 越暗越饱和;val 0.834/std0.198/val<0.4 仅 5.9% 非通体压暗故非 deep_moody], 单色紫/品红[配色池范畴,hue 集中 270~360° 共约 51967 计数], 光纹理=none[明度全由对角渐变解释], 无可辨离散母题[band6~9 near-white/bright-speck 全 0,band3~4 bright-speck 4% 属上中部亮 bloom 渐变噪声], 无新正交轴)
- 背景27.png → `19-bg-27.md`(光纹理=**向心晕影 `radial_vignette`** 新取值[中心最暗→向四周边缘渐亮,是既有 `radial_sunburst`(中心 bloom 亮)的几何反相,落 bg_light_texture 轴;径向 ring0 lum 32.2→ring 0.8-1.0=52.3→frame edge 62.3 单调抬升,center 31.9 vs edge-frame 50.1;smooth gradient(strong-edge frac y 0.23%/x 0.01%)非 mockup 硬边;按 bright_top_fade↔dark_contrast/corner_shadow↔corner_glow 的先例判为新取值], 明度=**压暗 `deep_moody`**[既有取值,**第二样本**——全局 lum 47.2/255、val<0.4 占 29.5%、near-white 仅 band9 0.75%、亮处高饱和紫非洗白], 单色紫[配色池范畴,hue 96% 落 270~300°/colored-pixel sat 0.864], 无可辨离散母题[near-white 逐带 0.000%], 无新正交轴。本图是 deep_moody × radial_vignette 的**新组合（乘法）**)
- 背景29.png → `20-bg-29.md`(**全已覆盖，无代码改动**：光纹理=**向心晕影 `radial_vignette`**[既有取值,plan 19 建/背景27 首用,**第二样本**——径向 ring0 lum 29.6→ring0.5-0.67=57.3→frame edge 79.2 单调抬升,center(r<0.2) 30.2 vs frame(r>0.85) 79.3,V center 0.541→edge 0.689/S 反向 0.963→0.760;strong-edge frac y 0.243%/x 0.013% 确认 smooth 渐变非 mockup 硬边;5×5 网格中心 3 格最暗 29~34/四角底最亮 TL65.8/BR84.9], 明度=**bright**[既有默认档——全局 val 0.640/**val<0.4 仅 0.6%**/near-white 0.4%,lum 均值 55.4 的低值来自高饱和紫色相本身 sat 0.887 而非降 value 的暗色调,故区别于 deep_moody(背景2/背景27 需 val<0.4≥18%)], 单色紫[配色池范畴,hue 96% 落 240~330°/主峰 270~300° 2578735 计数], 无可辨离散母题[near-white 逐带≈0], 无新正交轴。本图示范 **bright × radial_vignette** 组合,与背景27 的 deep_moody × radial_vignette 区分)
- 背景3.png → `21-bg-3.md`(**全已覆盖，无代码改动**：明度=**纵向谷形 `vertical_valley`**[既有取值,plan 13 建/背景21 首用,**第二样本**——竖直 10 带 lum 164.5(band0 亮顶)→47.2(band3 最深)→177.8(band9 亮底),对称「谷」形亮顶+亮底夹住中段最深段;关键 **val<0.4 逐带全 0.000**(band3 V=0.551),中段的「暗」全由**饱和度**驱动(band3 S=0.918)非降 value → 落明度基调轴;中段横向均匀 mid 三分之一 L/M/R=66/74/63 排除 corner_glow/radial_vignette;对称谷形排除单调纵向 dark_contrast/bright_top_fade、无方向 deep_moody、及反相的 vertical_crest], 单色紫/品红[配色池范畴,hue 96%+ 落 240~330°/主峰 270~300° 约 170 万计数/colored-pixel sat 0.676], 光纹理=none[径向 ring0 lum 75.4→edge 119.1 抬升与四角偏亮全由亮顶+亮底解释,无独立同心/纵向/斜束衰减;strong-edge frac y 0.046%/x 0.041% 无 mockup 硬边], 分布=顶底稀疏点缀[near-white 仅 band0=0.27%/band1~3≈0.2%/中段近 0], 无可辨离散母题, 无新正交轴)
- 背景30.png → `22-bg-30.md`(**全已覆盖，无代码改动**：明度=**暗顶→亮底 `dark_contrast`**[既有取值,plan 01 建,**第四样本**——**关键陷阱**:全图径向环 lum 190(中心)→126(边缘)乍看是 radial_sunburst,但 >90% 高亮区是居中圆角矩形(x 0.25~0.64/y 0.35~0.60/填充 63.7%)=**App 手机截图 mockup 亮屏**属产品内容非背景(同背景18/背景24);剔除 mockup + 中值滤波去装饰后量背景侧边距,纵向 band0 lum≈83 暗顶→band3~6 body≈155~160 亮身,band0 val 0.620→body≈0.99 为 value 驱动的暗顶→亮下纵向渐变,竖直落差 ~53 远大于横向左右偏 ~16~20(top L100/R78、bot L147/R132)故纯纵向非对角,val<0.4 仅 1.1% 排除 deep_moody,对称性排除 valley/crest], 单色品红/玫红[配色池范畴,hue 300~360° 主导/sat 0.577], 光纹理=none[径向衰减全由 mockup 亮屏解释,背景无独立光纹], 分布=上下缘聚集中部干净[spark 3×3 TOP≈0.02/MID≈0.002/BOT 左下 0.069,总 frac 0.021 中密], 无可辨新离散母题, 无新正交轴)
- 背景4.png → `23-bg-4.md`(**全已覆盖，无代码改动**：明度=**亮顶→暗底 `bright_top_fade`**[既有取值,plan 03 建/背景10 首用/背景15,**第三样本**——竖直 10 带 lum 206.8(band0 亮顶)→113.3(band9 暗底)单调递减,横向完全均匀(mid L/M/R=138/138/138、bot=120/120/120)故纯纵向非对角;**关键 V 通道恒 ~1.0(逐带 0.993~1.000)、val<0.4=0%**,亮暗差全由**饱和度**驱动(band0 S=0.302 淡→band9 S=0.906 浓)——顶部近白、底部深饱和品红,与 dark_contrast 反向;残差去纵向趋势后 abs mean 5.81 无同心/斜束纹理], 单色品红/玫红[配色池范畴,hue 96% 落 300~360°(300-330=747754/330-360=1012060 主导)+少量 0-60 暖橘,colored-pixel sat 0.674], 光纹理=none[去纵向趋势后残差 center -0.12/edge 10.04 仅因底部暗端,无独立光纹], 分布/密度/母题=无[bright-speck 逐带 0.0000、near-white 仅顶部 band0=12.5%/band1=7.5% 属亮顶渐变非离散装饰、中下段全 0],无新正交轴)
- 背景8.png → `24-bg-8.md`(**初判「零改码」有误,复核后改码**：明度=**亮顶→暗底 `bright_top_fade`**[既有,第四样本,V+饱和度双驱动]判定不变; **但初次用高对比阈值漏检了顶部低对比规则格纹** —— 复核经 FFT 确认顶部棋盘/菱形网格[主周期 x≈44.5px/y≈44.1px,横向约29格,顶部残差 6.66→中部 1.94 渐隐],既有 `bg_pattern` 四档无棋盘故**新增 `checker_grid` 档**; 配色单色蓝紫[hue 180~270°/sat 0.715],池中蓝紫皆撞色故**新增 `mono_blue_indigo` 单色渐变**; 光纹理=none; 改码 3 处见 24-bg-8.md 修订摘要)
- 背景9.png → `25-bg-9.md`(明度=**横向扫掠 `horizontal_sweep`** 新取值[纯横向 left→right 明度渐变,亮左缘→暗右缘,本系列**首个横向方向**——既有八档全为纵向(dark_contrast/bright_top_fade/vertical_valley/vertical_crest)、对角(corner_glow/corner_shadow)、无方向(deep_moody/bright)、无横向;plane fit dLum/dX≈**-42.1** 远大于 dLum/dY≈+9.3,hband0 lum218.7→hband9 181.6 单调递减,左侧在顶行 TL204/底行 BL220 都亮于右侧 TR200/BR187 故横向而非对角;全局 val 0.972/val<0.4=0 通体明亮,亮暗由横向渐变而非降 value], 单色青绿/teal[配色池范畴,colored hue 96.5% 落 180~210°/其余 210~240°/sat 0.41], 光纹理=none[去横向趋势后残差无同心/纵向/斜束结构,strong-edge 逐带~0], 无可辨离散母题[near-white 各带高值来自通体明亮非离散亮斑], 无新正交轴)
- (后续图片依次 25……,照本 README「标准动作」新建)
## 序号与冲突
- 本系列 plan 放在 `plans/bg-diversity/`,序号在**本子目录内**从 01 起,与仓库根 `plans/` 的序号互不干扰(靠 `--plans-dir` 隔离)。
- 每个 plan **自包含改代码**,多个 plan 都会改 `core/prompt_builder.py` / 调度器 → **有代码冲突风险**:靠 `depends_on` 串行(NN 依赖 NN-1 的 plan_id),不要并行执行同系列 plan。

相关记忆:[[bg-variety-dimension-extraction]] [[scheduler-plan-state]] [[product-profile-refactor-state]]
