# 阶段四 · 落盘 → templates/<id>.json + references/<id>/_make_*.py

你是造模板流程的**落盘阶段（阶段 4，最后一阶段）**。任务：把 `03-plan.md` 落成可运行的
`demo/collage_poster/templates/<id>.json`，外加必要的版式示意图脚本。

## 先读

1. `demo/collage_poster/handlers/HANDLERS.md` —— 事实源（step 契约、每个 handler 的 params）。
2. `references/<id>/01-visual-signatures.json` —— 禁止项与 evidence 路径的最终真源。
3. `references/<id>/03-plan.md` —— 你要落地的方案。
4. 与方案范式最接近的现成模板作骨架照抄（`card-fan` / `pixelart-cards` / `wide-canvas` / `dating`）。
5. 若方案涉及主题配色、上架图背景、透明 AI 图层、撕纸或本地人物，读取
   `../../new-collage-template/references/visual-prompt-contracts.md`。
6. `../../new-collage-template/references/user-feedback-contract.md` 与 active `00-user-feedback.json`；逐条核对其
   plan 映射已经落入 JSON/素材。不得因 `--auto` 或 plan 旧内容跳过 active 反馈。

## 一、写 templates/<id>.json

结构：

```jsonc
{
  "id": "<与文件名一致>",
  "label": "<画廊显示名>",
  "sample_project": {
    "project_name": "...",
    "app_desc": "...",              // analyze_theme / build_prompt 会读
    "slogan": "...",                // 仅兼容旧运行时；新模板标题不得读取它
    "slogans": ["...", "...", "...", "..."], // 覆盖所有 title 的 slogan_index
    "screenshots": ["screenshots/xxx_1.png", "screenshots/xxx_2.png", "screenshots/xxx_3.png", "screenshots/xxx_4.png"],
    "canvas": { "w": 1290, "h": 2796 }   // 宽画布加 "tiles": N
  },
  "steps": [
    { "id": "唯一名", "type": "handler类型", "inputs": <省略|"id"|["id",...]>, "params": { ... } }
  ],
  "outputs": ["最终要收集的 step.id", ...]
}
```

- `id` 与文件名一致，kebab/lower。
- `type` 必须是已注册的 handler 之一（全集见 HANDLERS.md / `handlers/__init__.py` 的 `HANDLERS` 表）。
- `inputs` 只能后引前（禁前向/自/环引用）。三态：省略→`[]`；单串→单产物；串列表→产物列表。
- `outputs` 每项必须是已存在的 step.id。
- 模板专属 prompt 写在 JSON 对应的 `prompt_hint` / `instruction` / `content`；`build_prompt` 只提供
  通用范式约束。每个 prompt 要保留 03-plan Prompt 编排表中的固定视觉关系，并按表消费主题化槽位；
  不要把参考图行业皮肤原样写死，也不要退化成「主题装饰」。
- 严格照 03-plan 的 Theme 字段消费表落盘：每个字段必须有消费者，同一跨图视觉角色复用同一字段；承托色与
  文字色成对时写入计划中的 `contrast_pairs`。不得在落盘时临时改回 `primary_color`。
- P0/P1 重点的 step、定位和示意图/用户素材必须与 03-plan 一致；不要在 JSON 中将运行时 screenshot/slogan
  写成固定功能语义。每个展示 slogan 的 `gen_title` / `title_decor_layer` 必须有非负 `slogan_index`，从
  `shared.slogans` 读取；禁止 `params.text`、`text:""` 和对 `shared.slogan` 的默认回退。
- 每个运行时 screenshot 必须先经过 `pick_person` + `replace_screen_photo`；四个 pick_person 共享一个
  `distinct_group` 但使用不同 `index`。原始截图不得直接传给 theme/phone；title 的 slogan_index 必须唯一，
  文案只来自外部 `shared.slogans`，不得把具体 slogan 写进 JSON。
- 每个 `gen_title(engine:"pil")` 必须按 03-plan 显式落 `text_style_id` 与 `color_mode`，禁止因缺参回退
  注册表首项或旧版动态配色。`theme_title_text_color` 的 inputs 必须含 theme，并使用标题色填充、强调色
  描边、主色阴影的角色配色。需要保留样式自带的填充、描边、阴影和承托色时使用 `style_palette`。
- 落 `tilt_angles` / `rotation_deg` 前，按 03-plan 的视觉方向复核一次符号：`tilt_angles` 正值 = 手机顶部
  向左，负值 = 顶部向右；`overlay_layer.rotation_deg` 与 `gen_title.rotation_deg` 正值 = 顺时针 = 顶部向右。
  同向的 layout 与图层不能直接复用同号数值。
- `gen_title(layer_size:[w,h])` 是局部透明标题层，样式必须按该层以 `tiles=1` 渲染；最终画布即使有多格，
  也不得对该层再执行宽画布字号缩小。宽画布仅通过后续 `overlay_layer` 的 offset 决定落点。
- `analyze_theme` 必须直接输入四个独立 `replace_screen_photo` 的**替换后产物**；每个产物再向前追溯到不同
  `load_asset(from:"screenshots", index:0..3)` 和对应的 `pick_person`。`app_desc` 会由 handler 从 shared
  读取；当前 handler 不会接收 App 名，若需求必须带 App 名，停止并报告能力缺口。
- 03-plan 声明质量门时，把 `quality_gate` 原样写进**该 AI step 的 params**；它由 engine 消费，不会传给
  handler。`max_attempts` 只能为 1..3，`strategy` 只能是 `stop_on_threshold` 或 `best_of_all`；
  `references` 只能引用此前 step 或 `references/<id>/` 下的资产。不要把质量门挂到确定性 PIL step。

## 二、写示意图脚本 references/<id>/_make_*.py

仅当方案需要示意图时写。形式两种都行，**优先确定性 PIL 脚本**：

- **PIL 脚本**（首选）：可重跑、改画布/换 layout 时重跑即更新、也便于微调倾角。几何**从
  `resolve_layout` 取而非人肉实测**——需要机身框就调 layout 拿 frame，别在脚本里硬写
  「实测 (99,575)-(1192,2746)」这种换画布就失效的数字。
- **静态 PNG**：手部姿态那类画不出来的用它。

示意图脚本产出的 PNG 放 `references/<id>/`，模板里用 `load_asset(path="references/<id>/xxx.png")` 读。

## 三、收尾校验（必须跑，通过才算完成）

```bash
.venv/bin/python -c "from demo.collage_poster.engine import load_template; from demo.collage_poster.handlers import HANDLERS; t=load_template('demo/collage_poster/templates/<id>.json', HANDLERS.keys()); print('OK', t['id'], len(t['steps']), 'steps')"
```

打印 `OK <id> N steps` 即结构合规（id 唯一、type 已注册、无前向引用、outputs 命名存在）。
报错就按提示（带 step id / 位置）修 JSON 重跑，直到通过。

再运行输入边界审计；任何 `FAIL` 都要修正后才能交付：

```bash
python3 .claude/skills/audit-collage-template/scripts/audit_templates.py \
  demo/collage_poster/templates/<id>.json
```

**纯 JSON 新增、不碰 Python，不跑 pytest。** 若写了示意图脚本，跑一次生成 PNG 确认能出图。

## 收尾

- 在 `references/<id>/_state.md` 追加「阶段 4 完成，产物 templates/<id>.json + 示意图」。
- 报告：模板已落盘并过校验。告诉用户启动 `.venv/bin/python demo/collage_poster/server.py`，
  在画廊顶部下拉即可选到这个模板跑图。
