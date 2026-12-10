# arched-window 造模板流程状态

- 阶段 1a 完成，产物 `01a-brief.md`。
  - 已核实结构事实：hero.jpeg = 1710×718，5 格竖版并排（tiles=5，单格 ~342×718 ≈ 竖屏比例）。
  - **重大前提**：本环境 Read 工具无法渲染图片，视觉判断均为「模板名 + 转述文字元素」推断，未经像素亲验，已在 01a-brief.md 疑点段以最高优先标出。
  - 下一步：主上下文按三档 + 意图报告用户；补充/亲验后回写 01a-brief.md 的「四、补充记录」，再拉阶段 1b 深读。

- 阶段 1b 完成，产物 `01-spec.md`。
  - 几何用真 `core.layouts` 引擎（.venv Py3.13）实取：手机在 tile 1/3（centered_top）、tile 4（centered_top_text_bottom）；5 句标题 headline_center 全部实算落进逐张段。
  - 编排：唯一 `ai_image` 仅打底整幅 6450×2796；相框/情境照/社交卡/横幅/气泡/徽记/挂卡全走 `overlay_foreground` 绿幕层贴回；手机 `place_phone(composite)`；标题 `gen_title(ai_artword, chat_bubble_gradient)`；末步 `slice_tiles`。
  - 标题选 `chat_bubble_gradient`（唯一色彩跟主题、不锁色相的 ai_artword 档）；折损：字形固定、徽记/帖卡文案不写字。
  - 品类替换自检：六项签名装饰 instruction 全为结构角色 + 主题字段，无品类名词，过 brief 4.4 判据。
  - 未做校验（阶段 2 的活）。下一步：阶段 2 独立重读校验。

- 阶段 2 完成，产物 `02-review.md`。
  - 干净上下文独立复核四类（枚举/几何/契约/编排硬规则/品类替换）；视觉维度未校（环境无法看图，归主上下文）。
  - 差异 8 条：0 硬错误 / 5 一致确认 / 2 存疑（差异7 编排概要漏 tile0/tile2 的 resolve_layout；差异8 阶段3 勿把逐张段散文当 instruction）/ 1 建议补强。
  - 枚举全通过（实跑 2026-08-03 全集）；5 句标题 headline_center + 3 台手机 frame 用真引擎复算逐值精确一致；两条编排硬规则通过。
  - 品类替换测试独立结论：六项装饰 instruction 措辞无品类名词，过 brief 4.4；仅提醒阶段 3 照规则三表抽象措辞写。
  - 下一步：主上下文读 review，逐条与用户确认，回写 01-spec.md「五、订正记录」并标 reviewed。

- 阶段 2.5 完成，`01-spec.md` 已标 `status: reviewed`，回写「五、订正记录」A~E 五条。
  - **订正 A（架构级·用户拍板）**：背景范式从「整幅 ai_image 出 6450」改为「单格 bg + `stitch_tiles` 硬拼」。
    出一张 1290×2796 满细节 bg（1456×3152 出图），`stitch_tiles` 引用 5 次拼成 6450×2796（schema 已验重复引用合法），
    再接回 wide-canvas 现有链。解了 6450 超宽画质糊的问题；仍是唯一 ai_image、仍只打底，规则一不破。
  - **订正 B（用户拍板·让 AI 写装饰文案）**：徽记改走 `gen_badge`（load_asset 麦穗 → gen_badge → overlay_layer，
    内部 LLM 自选 No.1/Trusted by 型文案，天生通用）；社交帖卡改走 `title_decor_layer`（AI 写用户名/短评/计数占位，
    instruction 仍守品类角色措辞）。其余装饰维持 decor_layer 不写字。
  - **订正 C（阶段2 差异7）**：编排概要补「5 格各自 resolve_layout」，tile0/tile2 只取 headline_center、frame 弃用，
    inputs 借任一 shot 取 app_size。
  - **订正 D（阶段2 差异8 防呆）**：阶段 3 的 instruction 一字一句照「规则三表」抽象措辞写，禁从逐张段散文摘品类名词。
  - **订正 E**：几何/标题选型/品类测试结论不变；两处新写字点文案也须过品类测试（已守）。
  - 下一步：拉阶段 3 编排，读 reviewed 的 01-spec.md（尤其五·订正记录为最高优先），产出 03-plan.md。

- 阶段 3 完成，产物 `03-plan.md`。
  - 34 步单链，宽画布切图范式 + 订正 A 的「单格 bg + stitch_tiles 硬拼」。
  - **关键落地修正**：bg 那步 `ai_image` 必须写死 `size:"1456x3152"`（不可 "canvas"，否则读 full_w=6450 退回糊底）；已在 plan 硬事实段标红。
  - 订正 B 落地：徽记 gen_badge+overlay_layer（step27/28）、社交帖卡 title_decor_layer+overlay_foreground（step15/16）；其余装饰 decor_layer 不写字。
  - 订正 C：5 格各自 resolve_layout（g0~g4），tile0/tile2 借 shot 取 app_size、只用 headline_center。
  - 订正 D：3 段 instruction 逐字稿全为结构角色措辞，无品类名词；3 张示意图内容同守。
  - 三条硬规则自检全过；素材需新建 3 张示意图（bg-decor/social-card/fg-decor），麦穗/机模复用现成。
  - 默认停下等用户确认（几何/尺寸档/徽记摆位为风险点）。下一步：用户确认后进阶段 4 落 JSON。

- 阶段 2.5 第二轮订正（用户第三轮更正），已回写 spec「订正 F」六条，spec 仍 reviewed：
  1. 手机在 tile 1/2/3/4 = 4 台，仅 hero(tile0) 无手机（推翻 3 台 + tile2 社交卡）。
  2. bg = 同一张 ×5 贴（确认订正 A 为「同张」，非 5 张各异）。
  3. 全用 gpt-image-2，不用 gemini。
  4. tile1 是平躺仰视手机 → place_phone(ai) + 新建仰视 mockup 素材；其余手机走 composite。
  5. tile1 标题「Loved by 50K+ Explorers」三级强调 → 用户提供示意图，走 title_decor_layer + overlay_foreground 按示意图生成（不用 gen_title 两级硬拆）。
  6. tile2 帖子用真截图（字在截图内）→ 普通 place_phone，删掉订正 B 的 title_decor_layer 社交卡。唯一 AI 写字点收敛为：徽记(gen_badge) + tile1 标题(示意图)。
  - **03-plan 已过期**（手机数/几何/素材清单全变），须重跑阶段 3。
  - 待用户提供两素材：仰视手机 mockup、tile1 标题示意图（阶段 3 先引路径，阶段 4 前需就位）。
  - 下一步：重跑阶段 3 编排，据订正 F 重排 step 链与几何。

- 阶段 3 重跑完成（据订正 F），产物 `03-plan.md`（整体覆盖旧版）。
  - 34 步单链，宽画布切图 + 订正 A「单格 bg + stitch_tiles ×5 硬拼」；4 台手机（tile1 仰视 place_phone(ai)、tile2/3/4 composite）。
  - 几何真引擎复算：tile2 从「无手机」改「有手机」→ 重选 `centered_top_text_bottom`（手机吸顶 frame(2709,55,1031,2236) + 底标题 (3225,2560)）；tile3 `centered_top` frame(3999,503,1031,2236)、head(4515,234)；tile4 `centered_top_text_bottom` frame(5289,55,1031,2236)、head(5805,2560)；tile0 head(645,234) 无手机；tile1 无 resolve（ai 手机 param 定位 + 标题走示意图层）。
  - 硬事实：bg 那步 size 必须写死 `"1456x3152"`（"canvas" 会读 full_w=6450 糊底）；装饰/tile1 标题层 overlay_foreground(size:canvas) 会经 3152×1360 放大到 6450，稀疏装饰可容忍、tile1 文字偏软属订正 F#5 已接受代价。
  - 唯一 AI 写字点收敛为：tile0 徽记 gen_badge（step26/27）+ tile1 三级标题 title_decor_layer+overlay_foreground（step28/29，用户示意图）；删掉订正 B 的社交卡（tile2 改真截图）。
  - 素材：新建 3 张（phone-worm.png 仰视 mockup / bg-decor-schema.png / fg-decor-schema.png），用户提供 1 张（title2-schema.png），复用 wheat_laurel.png。
  - 三条硬规则自检全过（ai_image 仅打底 1 次 / 位置能 PIL 则 PIL / instruction 无品类名词）。
  - 默认停下等确认。风险点：tile1 place_phone(ai) 4 姿态 param 估算需首跑微调；tile2 挂卡簇与底标题空档 ~269px 偏紧；装饰放大偏软；徽记 offset 摆位需实测。

- 阶段 3.5：Python temperature 打通完成（TDD，本 skill 破例改 Python）。
  - **底层早已收 temperature**（`_dispatch_rgba` L95 + gemini provider + `foreground_on_greenscreen` + `gen_layer` handler，前序 plan 做的）；本次补齐中间层缺口：
    - `ai_client.py`：`text_to_image` / `image_to_image` / `phone_screen_replace` 加 `temperature` 形参并透传给 `_dispatch_rgba`。
    - handlers：`ai_image`（txt2img+img2img 两分支）/ `place_phone`(ai 模式) / `overlay_foreground` 从 params 读 temperature 透传。
    - 温度仅 gemini 吃，openai 分支忽略；None=模型默认（历史行为不变）。
  - **发现并修既有坏测试**：`gen_layer.py` 生产早已传 backend+temperature，但 3 处测试 stub 签名滞后 → 一跑就 TypeError（14 例）；`gen_theme_photos` 传 backend、`card_fan`/`pixelart_cards`/`engine_reproduce` 的 fake ai 签名滞后（18 例）。全是仓库未提交 WIP 遗留的、与我改动同源的坑。统一给这些 stub 加 `backend/temperature`（模板/引擎 fake 用 `**_kw` 兜底，不做断言）。
  - 新增 7 个 temperature 透传/缺省断言测试（place_phone/overlay_foreground/ai_image）。
  - 素材：用户提供仰视 mockup 已放 `references/arched-window/phone-worm.png`（2048×2048，P→RGBA 正常，四角 alpha=0 中心白屏）。
  - 03-plan 已更新：订正 G#1 删两张装饰示意图（装饰纯 prompt AI 生图，位置交 AI）；订正 G#2 仰视手机 step 加 `backend:"gemini", temperature:0.2`。资产从 9 步降到 7 步（总步数 34→32）。
  - 全量测试已确认全绿（562 passed, 0 failed, 415s）。

- 用户第五轮（订正 H）：**hero(tile0) 标题也改装饰标题层**。
  - 用户一次给了 3 张标题图；采纳 2 张：`标题(2页).png`→`title2-schema.png`（tile1 三级，1290×399）、`标题首页-1.png`→`title0-schema.png`（hero 二级，1290×519）。首页-2（924×414）未用。
  - tile0 由「gen_title + headline_center 纯文字」改为 `title_decor_layer + overlay_foreground`（同 tile1）：删 g0、删 t0 gen_title；加 title0_prompt + withtitle0。资产 7→8、总步 32→33。
  - 全模板 AI 写字点：tile0 hero 标题(示意图) + tile1 三级标题(示意图) + tile0 徽记(gen_badge)。gen_title 仅剩 tile2/3/4 三句。
  - title0/title2 的 instruction 仍守品类替换（示意图有 baking/面包，但只作骨架，AI 按主题重画/重写；已在规则三表补 title0 行，换球类社区出「Find your sports crew」）。
  - **3 张素材全部就位**：phone-worm.png / title2-schema.png / title0-schema.png。
  - 下一步：阶段 4 落 33 步 JSON（无素材缺口），跑结构校验（load_template）。

- 阶段 4 完成，产物 `templates/arched-window.json`（33 步），过结构校验。
  - `id: arched-window`、`label: 拱窗五格`；`sample_project.canvas = {w:1290, h:2796, tiles:5}`（full_w=6450）。
  - 33 步严格按 03-plan 顺序落地：8 load_asset → analyze_theme → clean_bg/ai_image(size 写死 "1456x3152")/stitch_tiles×5 → decor_layer/overlay_foreground(背景装饰) → 3 resolve_layout(g2/g3/g4) → 4 place_phone(p1 ai+gemini+temp0.2 / p2·3·4 composite) → decor_layer/overlay_foreground(前景装饰) → gen_badge/overlay_layer(徽记 tile0) → title_decor_layer×2 + overlay_foreground×2(tile1 三级/tile0 hero 标题层) → 3 gen_title(ai_artword, chat_bubble_gradient, tile2/3/4) → slice_tiles。
  - `outputs: ["tiles"]`；`debug_outputs: ["bg","wide_bg","bgdecor","p1","p4","fgdecor","badge","withtitle2","withtitle0","wide_final"]`（照 03-plan 末尾建议）。
  - instruction 全为结构角色措辞（照规则三表抽象口径），无写死品类名词；具体色值/字体运行时 build_prompt 自动注入。
  - 结构校验：`load_template` 打印 `OK arched-window 33 steps`（id 唯一 / type 全注册 / 无前向引用 / outputs 命名存在）。
  - 纯 JSON 新增、未碰 Python、未跑 pytest。

- 首跑微调（订正 I）：跑图后用户报 2 问题 → 独立量化 debug 层定位到 4 个根因，改 handler(TDD)+调模板 4 处。
  - **问题量化**（不靠肉眼，量 debug 层像素）：tile1 手机层非透明包围盒 1989px 宽 > 单格 1290（scale 0.72 太大）；
    tile0 hero 标题差异盒宽 5095px（横跨近整幅，未限列）；两标题 prompt 都写「Find your baking tribe」（撞车）。
  - **4 根因**：A 两标题文案撞车（`_title_decor_layer` 只读全局 slogan）；B 标题过大（硬编码 12% 整幅高≈335px）；
    C tile0 标题横跨整幅（instruction 未限列）；D 手机 scale 0.72 溢出单格。
  - **改 handler（TDD，`_title_decor_layer` 加 3 旋钮）**：`params.text` 三态（无键→回落 slogan 护 card-fan／非空→用它／显式空串→不写预设文案、交 instruction 让 AI 自拟）；
    `params.title_size_frac`→ `_hero_title_size_spec(frac)` 拼字高句（无则回落 12% 护 card-fan）。新增 5 断言测试；card-fan 消费方零回归（67 passed）。
  - **改模板 4 处**：p1 scale 0.72→0.42；title0 加 `title_size_frac:0.07`+instruction 限「第一格」（文案走 slogan）；
    title2 加 `text:""`+`title_size_frac:0.06`+instruction 描述社会证明型文案(AI 按主题自拟英文、限「第二格」)。
  - **品类替换保住**：tile1 文案由用户拍板「AI 按主题自拟」（不写死、不加 sample 字段）；实渲染确认 title2 无预设文案句、含"自拟"、限第二格；title0 文案=slogan、字高 7%、限第一格。
  - 结构校验 OK 33 steps。手机 scale 0.42 与两标题字高（7%/6%）均为首跑估算起点，需再跑图人眼核（offset/限列听不听话、抠绿干净否）。
