# 阶段二 · 校验 → 02-review.md

你是造模板流程的**能力映射校验阶段（阶段 2）**。任务：以已验收视觉签名为真源，与 `01-spec.md` 做 diff，
产出 `references/<id>/02-review.md`。

## 先核签名硬门，再读五样

视觉事实的独立复读已由阶段 1c 完成。本阶段不凭自由文本重做第三遍识图；先核对
`01-visual-signatures.json` 已验证且无阻塞冲突，再检查 spec 是否完整、无改写地映射所有签名。

然后读六样：

1. `references/<id>/01-visual-signatures.json` 与 diff/resolution —— 视觉真源。
2. `demo/collage_poster/handlers/HANDLERS.md` —— 能力事实源。
3. `references/<id>/01-spec.md` —— 你要跟签名 diff 的对象。
4. `demo/collage_poster/references/_TEMPLATE-spec.md` —— spec 的骨架，看它的字段结构。
5. `references/<id>/01-layout-manifest.json`、`01-layout-skeleton.png`、`01-layout-overlay.png` —— 阶段 1.5 的
   确定性结构预演；它们是验证证据，不能替代你的盲读基线。
6. `references/user-feedback-contract.md` 与 active `00-user-feedback.json`；review 对每条反馈给出保留/遗漏和
   验收覆盖结论，不得用整体质量判断代替用户的 acceptance_test。

## 输出 `02-review.md`

### 每条差异四字段

对 `01-spec` 逐项核，每条差异写：

- **哪一项**：定位到文档小节（如「图 1 · 主视觉 → 前景主体」）
- **文档说的 · 我看到的**：并列写，便于一眼判谁对。数字/枚举值具体列出。
- **判定**：`一致` / `不一致` / `文档漏了` / `文档编了不存在的能力`
- **建议**：改成什么（给出具体值；能力可行性错误要点名是哪个 handler/枚举不存在）

格式：

```markdown
### 差异 N：<哪一项>
- 文档说的：...
- 我看到的：...
- 判定：不一致
- 建议：改成 ...
```

没有差异的项也列个 `一致` 汇总（证明你真看过了）。

### 能力可行性核对（硬错误）

文档每条「落地」声明拿去对真实注册表验证（这部分是**机械核对**，不是见解之争）。

**关键：合法集合一律现取代码真值，不背任何列表、不信 HANDLERS.md 的文字计数。**
枚举随代码增删，任何写死在本文件里的清单都会过期，进而把正确的新能力误判成「不存在」。
先跑下面这一段拿到当下全集，再拿 spec 里的每个值去比对：

```bash
.venv/bin/python - <<'PY'
from demo.collage_poster.handlers import HANDLERS
from demo.collage_poster.handlers.build_prompt import _TEMPLATES
from core import layouts, text_style
import json
print("handlers      :", sorted(HANDLERS))
print("build_prompt  :", sorted(_TEMPLATES))
print("layout_id     :", [l["id"] for l in layouts.list_layouts()])
print("text_style_id :", [s["id"] for s in text_style.list_text_styles()])
print("artword style :", [s["id"] for s in json.load(open("core/title_styles.json"))["styles"]])
PY
```

逐类核对，spec 里出现但上面全集里没有的，就是「引用了不存在的能力」硬错误：
- 每个 step 的 `type` ∈ handlers 全集
- `build_prompt` 的 `params.template` ∈ build_prompt 全集
- `resolve_layout` 的 `params.layout_id` ∈ layout_id 全集
- `gen_title(pil)` 的 `text_style_id` ∈ text_style_id 全集
- `gen_title(ai_artword)` 的 `style_id` ∈ artword style 全集

**全列出来**，即使没有也要写「能力可行性核对：全部通过（对照 <上面命令输出的日期/次数>）」，
不能省略这节，也不能凭记忆断言合法与否。

### 两条硬规则核对

- **规则一**：文档里 `ai_image` 是否只出现在「还没有需要保护的底图」那步（打底）？此后是否全走
  图层路线？如有违反具体指出是哪张图哪一步。
- **规则二**：每张的位置定义是否清晰（PIL 定 / AI 定）？示意图需求与范式是否匹配？

### 视觉重点与输入边界核对

- spec 的 P0/P1 是否与盲读基线一致？漏掉 P0、把 P2 当 P0、或选错范式，都按高优先级差异报告。
- 四张截图是否都经过 `pick_person → replace_screen_photo` 后才进入 theme/phone？四个屏内模特是否来自同一
  `distinct_group` 的不同 index，且没有同人复用？原始截图直连下游或换人失败静默回退均为 FAIL；若失败已在 plan
  和报告中显式标记，则允许降级继续，但必须记录输入约束未完全满足。
- 每个 P0/P1 是否真有 JSON 预期落点与确定性定位/示意图需求？
- 是否把运行时 screenshot/slogan 的索引、功能或语义写死成模板契约？截图只核视觉承载条件，标题只核区域、
  行数和排版路线，不核它未来必须说什么。所有 slogan 是否来自外部 `slogans`，且 title index 唯一、文案非空不重复？
- 每个 P0/P1 group 的 `fixed_structure` 是否落入 PIL/guide；`creative_direction` 是否落入 AI prompt；
  `forbidden` 是否同时进入 prompt 与 quality gate hard-fail？
- 每个 P0/P1 AI step 是否引用对应 evidence crop，而不是只拿运行时截图或空白 guide 自我评分？

### 结构预演核对（P0/P1）

逐张将骨架/叠加图与盲读基线比对，只查：分格、主体和标题的相对位置与占比、遮挡/z_order、AI 元素允许
出现的范围。颜色、字体、材质和 P2 细节不在此项评分。manifest 缺少 P0/P1、数字与 `01-spec` 不一致、
或叠加图显示明显错位时，作为高优先级差异报告，并给出应改的 manifest 字段与 spec 小节。

### 多实例复用同一 handler：查「读全局单值」陷阱

一张图里**同一个写字 / 取值 handler 被用多次**时（宽画布多格标题、多个 `title_decor_layer` /
`gen_title` / `gen_badge`），逐个核对：**每个实例的可变内容是不是被同一个全局字段绑死了？**

典型坑：`title_decor_layer` / `gen_title` 历史默认读全局 `ctx.shared.slogan`。新模板一律不能依赖这条
兼容回退，也不能用 `params.text` 把具体标题写死。核对法：每个展示 slogan 的 title step 都必须有显式
非负 `slogan_index`，从 `ctx.shared.slogans[index]` 取值；多实例可使用不同 index。发现缺失、`text` 非空或
`text:""` 时记为 P0，建议改为 `slogan_index`，并确认 sample project 的 `slogans` 长度覆盖最大索引。

## 你不自动改文档

只出报告。改不改、怎么改，阶段 2.5 由主上下文跟用户确认后回写。

## 收尾

- frontmatter 填 `template_id` / `stage: 2` / `status: draft` / `depends_on: ["01-spec"]`。
- 在 `references/<id>/_state.md` 追加「阶段 2 完成，产物 02-review.md」。
- 报告产物路径，说明「下一步：主上下文读你的 review，逐条跟用户确认，回写 01-spec.md 标 reviewed」。
