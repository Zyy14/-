# 重构「新增 collage 模板」skill：五阶段文件交接流程

## 背景 / 问题

当前 `new-collage-template` skill 把新增模板定义为「读契约 → 定编排 → 落盘 → 校验」四步纯 JSON 工作。
实际使用中每次新增模板都要大量对话纠正，慢且不可复用。根因有三层：

### 1. 事实源过期（机械误差，但会传染到全流程）

| skill / HANDLERS.md 的说法 | 实际 |
|---|---|
| 「8 个 handler」「10 个可用 type」 | **16 个**（`handlers/__init__.py` 的 HANDLERS 表） |
| HANDLERS.md 开头「13 个 handler」 | 与自己表格里的 16 项不一致 |
| `gen_cards` / `overlay_layer` | HANDLERS.md **全文一次都没出现**（grep 命中 0），而它们是 `pixelart-cards` 的核心 |
| layout「常用 3 个」 | `core/layouts` 注册 **23 个** |
| 宽画布 `tiles` / `slice_tiles` | 完全没写，而 `wide-canvas.json` 已在跑 |

skill 要求「以 HANDLERS.md 为唯一事实源、别凭记忆编」，但事实源本身缺两个 handler，
模型只能猜 → 对话纠正。

### 2. skill 把「示意图」这一步藏掉了，而它才是让出图模型听话的手段

skill 的立论是「新增模板 = 只写一个 JSON、不改任何 Python」，且明确写「参考图**不写进模板**」。
但现有两个最成功的模板都不是纯 JSON：

- `pixelart-cards` 配 `references/pixelart-cards/_make_hero.py`——确定性 PIL 脚本，画版式示意图，
  把三张卡的位置/大小/倾角/层叠顺序钉死。
- `card-fan` 配 `hero.png` / `hand1-3.png` 四张示意图，靠 `load_asset` 读进来当参考图。

而 `hero_fg_prompt` 的实际写法是：「第 1 个文件是最终版式的示意图，它已经画好了卡片的
位置/大小/角度/层叠顺序……请把它当作最终版式，严格保持完全不变」。

**让出图模型听话靠的是把几何画成示意图压给它，不是把效果图描述得更准。** skill 把这条排除了，
于是每次都在对话里重新发明。

### 3. skill 教的是已被淘汰的范式，模型照做就错

skill「三条必守约定」第 3 条教 `gen_title` → `build_prompt(decorate_only)` → `ai_image`。
但 `ai_image` 是图生图、**整张重画**，底图已成型后再走它就会把背景一起改掉。

- `card-fan` 已改成全链路 `overlay_foreground`（AI 出绿幕层 → 抠绿 → PIL 叠回，底图不进 AI），
  并有 `tests/test_template_card_fan.py` 钉住：断言全链路无 `ai_image`、
  `test_background_pixels_survive_decor_step` 断言成图四角与 bg 像素完全相同。
- 但 `pixelart-cards` 的四个修饰步 `hero_dec` / `sc1_dec` / `sc2_dec` / `sc3_dec` **全是 `ai_image`**，
  `hero_title_prompt` 还用 `decorate`——整条退回老路。

这不是模型不听话，是 skill 教的。card-fan 之后的进展一条都没回灌 skill。

### 4. 模板与一次性成品的界线没有被识别

效果图是某个具体 App 的成品，模板要能套任意 App。现状 `pixelart-cards` 的
`sc1_decor_prompt` 写死「像素小方块、拼豆珠粒、细小色点」——把某个 App 的母题当成了骨架，
这个模板只对拼豆类 App 成立。正确做法是让 `analyze_theme` 的 `icon_motif` 现推。

---

## 目标

把「效果图 → 模板」做成五阶段文件交接流程，每阶段独立上下文（subagent），
阶段间只传文件不传对话，各阶段可单独重跑。

### 不走 plans/ + plan_runner 的理由

用户提出「贴合 split-plans」，取其「每阶段独立上下文、省 token」的价值，但**不套用其机制**：

- `plans/_TEMPLATE.md` 的验收标准段全是 `pytest tests/test_xxx.py`，而本流程一行 Python 不改、
  没有 pytest 可跑（skill 自己写着「纯 JSON 新增、不跑 pytest」），该段会没东西可填。
- `_RULES.md` 整节「测试范围规则」不适用。
- `plan_runner.py lint` 可能不认这种无验收命令的 plan。

改为：借其形式（frontmatter、阶段编号、可断点重跑），在 `references/<id>/` 里自己做文件交接，
独立上下文由 subagent 承担，省 token 效果等同。

---

## 阶段划分

统一入口 skill `new-collage-template`，内部按阶段跑，每阶段一个 subagent（干净上下文）。
每阶段结束**明确说明下一步**。

```
入口：/new-collage-template <效果图路径...> [模板 id]

阶段 1 识图     subagent → references/<id>/01-spec.md
                  ↓ 立刻自动拉起（不等用户）
阶段 2 校验     subagent → references/<id>/02-review.md   干净上下文、独立重读效果图、不自动改
                  ↓
阶段 2.5 订正   主上下文：逐条报告差异 → 用户拍板 → 回写 01-spec.md 标 reviewed
                  ↓（不通过可回阶段 1 重做）
阶段 3 编排     subagent → references/<id>/03-plan.md    步骤方案 + 素材清单
                  ↓ 默认停下等确认；用户可在入口指定「免确认」直连阶段 4
阶段 4 落盘     subagent → templates/<id>.json + references/<id>/_make_*.py
```

产物统一落 `references/<id>/`（该目录已是事实上的每模板文件夹，放 hero.png / _make_hero.py）。
`templates/<id>.json` 位置不变（`server.py` 扫 `templates/*.json`，不动扫描逻辑）。

每份产出带 frontmatter 记 `template_id` / `stage` / `status` / `depends_on`，
另在 `references/<id>/_state.md` 记进度，供中断后从某阶段续跑。

---

## 具体改动点

- [1] **新增 `.claude/skills/new-collage-template/SKILL.md`（重写现有）**：统一入口，五阶段调度。
  职责只有：解析入口参数（效果图路径、模板 id、是否免确认）→ 建 `references/<id>/` →
  按阶段拉 subagent → 每阶段结束报告产物路径与下一步 → 阶段 2.5 与 3 后的确认关口。
  阶段细则不写在这里，各阶段一个独立说明文件（见下），subagent 只读它自己那份 + 事实源。

- [2] **新增 `stages/01-read-reference.md`（阶段一细则）**：识图产出 `01-spec.md`。

  文档结构固定为**共享段 + 逐张段**两大块，每项四字段：

  | 字段 | 内容 |
  |---|---|
  | `观察` | 效果图里看到什么 |
  | `分档` | A 固定骨架 / B 主题派生 / C 项目输入（见 [3]） |
  | `落地` | 哪个 handler + 关键参数（含具体数字） |
  | `备注` | 折损、降级、做不到的部分 |

  **共享段**：画布尺寸与宽图 or 单图模式（`canvas.tiles`）、背景策略（四张共用一张 or 各出一张）、
  主题派生字段表、标题风格、四张之间「什么必须一致 / 什么该变化」的约束。

  **逐张段**：角色（主视觉 / 展示图）、**意图**（这张要让用户看懂什么——决定选哪张截图、
  标题说什么，且是全文档唯一不能从像素读出、须从 `app_desc` 推的一层）、前景主体、sticker、
  标题内容与位置、几何数字、AI 产物落地方式。

  几何**以数字为准**，且不许人肉量：调 `resolve_layout` 从 23 个 layout 里挑最接近的，
  拿它返回的 `frame` / `headline_center`；没有 layout 对应的（如卡片簇）才自己给归一化
  `centers` / `angles`。（`_make_hero.py` 里「实测机身框 (99,575)-(1192,2746)」即人肉量的产物，
  换画布就得重量一遍。）

- [3] **在阶段一细则里写死「三档分类」**（治「模板 vs 一次性成品」）：

  - **A 固定骨架**：换任何 App 都不变（几何、层叠顺序、蒙版高度、卡片倾角）→ 写死进 `params`。
  - **B 主题派生**：必须指认落到 `analyze_theme` 六字段中的哪个——`primary_color` /
    `accent_color` / `title_text_color` / `font_style` / `icon_motif` / `vibe_words`。
    **且模板 `instruction` 不自己拼色值句**：`build_prompt` 的 `_format_theme_constraint` /
    `_format_decor_constraint` 已在自动注入具体值，模板只写结构描述（「点缀 `icon_motif`
    派生的小装饰」）。这条直接治掉 `pixelart-cards` 硬编码「像素小方块、拼豆珠粒」的毛病。
  - **C 项目输入**：来自 ProjectInput——截图、slogan、app 名。

  注入分两档（不可混）：`_format_theme_constraint` 给写字的模板（含字体/字色/字号锚点）；
  `_format_decor_constraint` 给不写字的，**刻意剥掉标题相关字段**免得诱导 AI 自己画标题。

  **六字段之外的东西**按「是结构还是风格」处理：
  - 「装饰稀疏、只在四角」= 排布**结构** → 写进 `instruction` 当 A 固定骨架（B 只管颜色和母题，
    不管疏密）。
  - 「磨砂玻璃质感」= 真的六字段不覆盖 → 照实记下、标「当前字段不覆盖」，就近折到
    `vibe_words`（唯一自由文本出口，两档都注入，拼成「整体氛围贴合：…」），
    **并在备注里写明折损了什么**。不静悄悄丢，也不卡住。`vibe_words` 只影响氛围、
    管不了具体造型，这个上限要说清。

- [4] **在阶段一细则里写死两条编排硬规则**（治范式退化）：

  **规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底。**
  按「AI 产物怎么落地」把 handler 分两类：
  - AI 出素材/图层 → PIL 合成：`overlay_foreground`（出绿幕层→抠绿→叠回）、
    `gen_cards`（出卡片→抠绿→切分→PIL 按坐标摆位）、`gen_title(ai_artword)`（出艺术字→
    PIL 按 `headline_center` 贴回）、`place_phone(ai)`、`gen_theme_photos`。
  - AI 整张重画：**只有 `ai_image`**。

  故规则可机械判定：**`ai_image` 只许出现在「还没有需要保护的底图」那一步（打底）；
  此后链路一律走图层路线。** 拿它量现有模板：`card-fan` 全合规（有测试钉着）；
  `pixelart-cards` 四个修饰步违规。

  **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要。**
  分界不是「像不像手机」，而是**最终位置由谁定**：
  - 位置由 PIL 定 → `resolve_layout` 给 frame，或模板直接给数字（`gen_cards` 的
    `centers`/`angles`）。示意图退化成「长相参考」，摆哪儿它说不上话。（`pixelart-cards` 走这条）
  - 位置由 AI 定 → `overlay_foreground`。示意图是唯一约束手段，须把位置/大小/角度/层叠
    全画进去，再用 prompt 压「严格保持版式不变」。（`card-fan` 走这条）

  只有构图复杂到没法用数字描述（如手部姿态）才让 AI 定位置。机模（手机机身）默认走
  `resolve_layout` + `place_phone(composite)` 本地确定性。

- [5] **在阶段一细则里写清 title 的两条路与默认**（消歧义）：
  - `gen_title` + `engine: ai_artword`：AI 画一整块透明艺术字，**PIL 按 `headline_center`
    贴回**。落点可控，任一环失败自动回退 `pil` 保证标题必出。**默认走这条**（既是「AI 生图
    画标题」，又符合「AI 产物作图层贴回」）。3 个风格 id：`chat_bubble_gradient` /
    `comic_pop_bw` / `warm_brush_banner`。
  - `title_decor_layer` + `overlay_foreground`：标题与装饰**同层**由出图模型写。
    HANDLERS.md 自记代价「标题字形/落点不可控」。**仅当标题必须与装饰咬合时才用。**
  - 纯本地：`gen_title(engine=pil)` + 12 个 `text_style_id`。
  配对约定：本地画字 → 配 `decor_layer`（绝不让 AI 再写字）；AI 写字 → `title_decor_layer`。

- [6] **新增 `stages/02-verify.md`（阶段二细则）**：校验产出 `02-review.md`。
  阶段一跑完**立刻自动拉起**，不等用户。必须**干净上下文的 subagent**：
  只给效果图路径 + 事实源，**不给 01-spec.md 的内容**，让它独立重读一遍效果图，
  再与 01-spec.md diff。（若与识图共享上下文，模型只会同意自己的既有结论——确认偏误挡不住看错。）

  每条差异四字段：**哪一项**（定位到文档小节）/ **文档说的 · 我看到的**（并列，便于一眼判谁对）/
  **判定**（一致 / 不一致 / 文档漏了 / 文档编了不存在的能力）/ **建议**（改成什么）。

  外加一段**能力可行性核对**（硬错误，非见解之争）：文档每条「落地」声明拿去对真实注册表验证——
  引用了不存在的 handler（16 个之外）、不存在的 `layout_id`（23 个之外）、
  `build_prompt` 没有的 `template` 值（仅 7 个：`portrait_bg` / `clean_bg` / `decorate` /
  `decorate_only` / `foreground` / `decor_layer` / `title_decor_layer`）、
  不存在的 `text_style_id`（12 个）/ 艺术字 `style_id`（3 个），全列出来。
  再核对 [4] 两条硬规则有没有被违反。

  **不自动改文档**，只出报告。

- [7] **阶段 2.5 订正**（写在入口 SKILL.md）：主上下文逐条报告差异 → 用户对每条给结论 →
  由 skill 回写 `01-spec.md` 并标 `status: reviewed`（不让用户自己编辑，修订记录留在文档里，
  阶段三读到的是已订正版）。差异过多时可回阶段 1 整体重做。

- [8] **新增 `stages/03-orchestrate.md`（阶段三细则）**：产出 `03-plan.md`。
  读已 reviewed 的 `01-spec.md`，输出：
  - 分几张图、每张的 step 链（id / type / inputs / 关键 params），标注走哪种范式
  - **素材清单**：要画哪些示意图（及各自该钉死什么几何）、要几张截图、要不要机模
  - 每个 AI 步骤的降级预案（某层没出来 / 被 moderation 拦，这张废掉还是少个装饰照样交付。
    `gen_title` 的自动回退 pil 是现成先例）
  - 对 [4] 两条硬规则的自检结论
  默认停下等用户确认；入口带「免确认」参数时直连阶段 4。默认停，因为几何数字错会一路带到 JSON。

- [9] **新增 `stages/04-materialize.md`（阶段四细则）**：产出 `templates/<id>.json` +
  必要的 `references/<id>/_make_*.py` 示意图脚本。
  示意图形式不限（用户已定「两种都行」）：优先确定性 PIL 脚本（可重跑、改画布/换 layout 时
  重跑即更新、也便于微调倾角），几何**从 `resolve_layout` 取而非人肉实测**；
  手部姿态那类画不出来的用静态 PNG。
  收尾跑结构校验（`load_template` + HANDLERS.keys()），打印 `OK <id> N steps` 即合规。
  纯 JSON 新增不跑 pytest。

- [10] **新增 `references/_TEMPLATE-spec.md`**：`01-spec.md` 的骨架模板（对齐
  `plans/_TEMPLATE.md` 的风格），供阶段一照填、阶段二逐项核。

- [11] **`references/<id>/_state.md`**：记 5 个阶段的状态与产物路径，供中断后从某阶段续跑。

- [12] **修订 `demo/collage_poster/handlers/HANDLERS.md`**（事实源，**必须在流程启用前完成**）：
  - 补 `gen_cards`（AI 出绿幕卡片 → 抠绿 → `split_sprites` 切分 → `compose_cards` 按
    `centers`/`angles`/`card_w_frac`/`z_order`/`shadow` 摆位，产物是**整幅**透明卡片层，
    读 `canvas.full_w`）与 `overlay_layer`（纯 PIL 把透明图层叠到底图，**完全不碰 AI**）
    两节，含「出素材」与「叠合」分两步的理由（中间态可单独落盘、叠合可重跑不烧额度）。
  - 订正数目：开头「13 个」→ 16 个。
  - 补第五种编排范式「卡片层分离」（照 `pixelart-cards`：`gen_cards` + `overlay_layer`，
    位置由模板数字定而非 AI 定），与现有 §4 / §4b 并列。
  - 补 layout 全表 23 个（或指明从 `core/layouts` 取全表、勿凭记忆列）。
  - 宽画布范式（`canvas.tiles` + `slice_tiles`）已有 §11，在组合套路里补一节完整编排
    （照 `wide-canvas.json`）。

  理由：阶段一的能力映射与阶段二的可行性核对全建在这份清单上。清单缺 `gen_cards`，
  阶段二会把正确文档判成「引用了不存在的能力」，卡片层分离范式再也做不出来。

---

## 验收标准

本流程不改 Python、无 pytest 可跑（skill 自己规定「纯 JSON 新增、不跑 pytest」），
故验收用可观察产出：

- [A] `HANDLERS.md` 修订后，16 个已注册 handler **每个都有对应小节**：
  `for h in <16 个>; do grep -c "### .*\`$h\`" HANDLERS.md; done` 全部 ≥ 1
  （当前 `gen_cards` / `overlay_layer` 为 0）。
- [B] HANDLERS.md 中声明的 handler 数目与 `handlers/__init__.py` 的 `HANDLERS` 表长度一致。
- [C] 拿 `card-fan` 的 `hero.png` 当效果图跑完整五阶段，产出的 `01-spec.md` 能正确判定：
  背景四张共用、全链路走绿幕图层（无 `ai_image`）、卡片位置由 AI 定（需示意图）。
- [D] 拿 `pixelart-cards` 效果图跑，`01-spec.md` 须把卡片位置判为「由模板数字定」
  （`gen_cards` 的 `centers`），且装饰母题标为 B 主题派生（`icon_motif`）而非硬编码「像素方块」。
- [E] 阶段二对一份**故意写错的** spec（引用不存在的 `layout_id`、把修饰步写成 `ai_image`）
  能报出这两条。
- [F] 阶段四产出的 JSON 过结构校验：
  `.venv/bin/python -c "from demo.collage_poster.engine import load_template; from demo.collage_poster.handlers import HANDLERS; t=load_template('demo/collage_poster/templates/<id>.json', HANDLERS.keys()); print('OK', t['id'], len(t['steps']), 'steps')"`
- [G] 现有 5 个模板仍能被 `server.py` 列出（未动 `templates/` 扫描逻辑与既有 JSON）。

## 执行摘要

已把 `new-collage-template` skill 从「四步纯 JSON」重构为「五阶段文件交接流程」。产物：

- **[12] 事实源 `HANDLERS.md`**：流程启动前已就绪——17 个 handler 每个都有小节、§4c 卡片层分离
  范式、§4d 宽画布编排、§6 指向 `core/layouts` 注册表的 23 个 layout、§5 枚举全表。验收 [A][B]
  通过（17 节齐全、声明数目与 `HANDLERS` 表一致）。
- **[1] 重写 `.claude/skills/new-collage-template/SKILL.md`**：五阶段调度入口。只管解析入口参数
  （效果图路径 / 模板 id / `--auto` 免确认）、建 `references/<id>/`、逐阶段拉 subagent、守阶段
  2.5 与阶段 3 后的确认关口。明确写清「不走 plan_runner 的理由」与「阶段 2 绝不把 01-spec 内容
  塞给校验 subagent」。
- **[2][6][8][9] 新增 `stages/` 四份细则**：
  - `01-read-reference.md`：识图。含三档分类（A 固定骨架 / B 主题派生落六字段 / C 项目输入）、
    两条编排硬规则（`ai_image` 只许打底、位置能交 PIL 就交 PIL）、title 两条路与默认
    （`ai_artword`）、几何以 `resolve_layout` 数字为准不许人肉量、逐张段的「意图」层。
  - `02-verify.md`：校验。强调干净上下文独立重读、四字段差异表、能力可行性核对（对 17/23/7/12/3
    个注册值验证）、两条硬规则核对、不自动改。
  - `03-orchestrate.md`：编排。step 链 + 素材清单（示意图该钉死什么几何）+ 降级预案 + 硬规则自检。
  - `04-materialize.md`：落盘。JSON 骨架 + 示意图脚本（几何从 `resolve_layout` 取）+ 收尾结构校验。
- **[10] 新增 `references/_TEMPLATE-spec.md`**：`01-spec.md` 骨架，共享段 + 逐张段、四字段、
  三档分类表、两条硬规则自检、title 两条路、订正记录段。
- **[3][4][5][7][11]** 分别落进上述文件（三档分类与硬规则写进阶段一细则；阶段 2.5 订正与确认
  关口写进 SKILL.md；`_state.md` 断点续传约定写进各阶段收尾）。

**验收结论**：静态项全通过——[A][B] HANDLERS.md 完整；[F] 现有模板过结构校验（`OK card-fan
36 steps`）；[G] 5 个模板仍被扫出、`server.py`/engine 扫描逻辑与既有 JSON 未动。[C][D][E]
（跑真实效果图的端到端验收）需在实际调用 skill 时验证，属运行期检验，本次未触发。

