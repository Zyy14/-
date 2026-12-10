# arched-window 派生字段接入 + 5 处图像修缮 设计

日期：2026-08-04
模板：`demo/collage_poster/templates/arched-window.json`
关联记忆：[[theme-template-derived-style-fields]]、[[text-palette-derived-at-generation-only]]

## 背景与问题

arched-window（拱窗五格，tiles=5）当前有 5 处图像内容"不太行"，用户列举：

| 用户所指 | tile index | 当前 step | 现在画的 |
|---|---|---|---|
| 第一张图 | 0 | `decor0` | 主题相框裹情境照 + 周围小相片/拍立得 |
| 第二张图 | 1 | `decor1` | 社会证明标题格轻点缀（无手机） |
| 第三张挂绳图 | 2 | `decor2` | 顶部垂下、绳串的主题小卡片 |
| 第四张图 | 3 | `decor3` | 圆形照片气泡 |
| 背景图 | — | `bg` | clean_bg 渐变底 |

问题经澄清后横跨两个正交维度：

- **维度 A｜内容语义**：装饰/背景/情境照的具体内容靠 `decor{i}_prompt`/`bg_prompt` 里**写死的一句话 instruction** 让出图模型自由脑补，不贴 App 品类、每次要手调（用户选中"内容不贴品类""背景不行"）。这是派生字段方案的靶心。
- **维度 B｜几何合成**：装饰盖住 hero 标题/手机（成图 `arched-window_20260804-165149_s1` 已确认：格0 相片瓦盖住 "bread ritual" 标题）。派生字段完全不解决，需布局手段（用户选中"遮挡/位置乱"）。

另有两个 title 层 bug（不在 5 处 decor 内，落在 `title2_prompt` → `gen_layer` 写字链）：
- 格1 社会证明标题出 `Trusted by 50K%`，`%` 是模型写字的杂 glyph。
- 灰卡蓝字对比度过低，`Trusted by 50K / Home Bakers` 几乎不可读。

## 关键调查结论（决定范围）

派生字段 Python 底层**已经建好**（记忆标"待实现"已过时）：

- `analyze_theme.py`：`params.derive`、`_build_schema`（基础6字段 + 派生字段 STRING+required、重名跳过）、`_coerce_theme` 派生分支、AI 挂时派生字段自然缺席——全在。
- `gen_theme_photos.py`：`_prompt_override` 吃外部 prompt——在（本模板用不到，见下）。
- `build_prompt.py`：`_fill_theme_placeholders`（颜色三字段"空留字面量" / 其它字段"空则移除占位符"两条规则）、`theme_photo` 模板——在。

**唯一断点**：`_decor_layer` 与 `_clean_bg` 两个模板函数**没有调 `_fill_theme_placeholders`**（只有 `_foreground`、`_theme_photo` 调了）。arched-window 的 5 处恰好全走 `decor_layer`（decor0-3，经 `overlay_foreground`）与 `clean_bg`（bg），且模板未声明任何 `derive` 块。

因此工作量远小于记忆设想：**Python 补 2 处一行级改动 + 模板接线 + prompt 措辞**。

`photo_subject` 消费路径澄清：arched-window 走 `overlay_foreground`(让 AI 看真格补装饰)，**不用** `gen_theme_photos`/`photo_collage`。故 `photo_subject` 由 **decor0/decor3 的 instruction 占位符**消费，不喂 gen_theme_photos。

## 方案选择

采用**方案 A**：补通 `_decor_layer`/`_clean_bg` 两个函数 + arched-window 声明 derive + 接占位符。

- 否决方案 B（纯模板、不碰 Python）：不走占位符=没接派生字段，回到模型自由脑补，"内容不贴品类"根治不了。
- 否决方案 C（只补 `_decor_layer`）：背景享受不到 `background_style`，用户明确选了"背景不行"，半拉子。

方案 A 的 Python 改动照抄现成 `_foreground` 写法，零新概念，且让 decor_layer/clean_bg 的派生占位符能力对**所有模板通用**。

## 设计详情

### 第 1 节：派生字段声明（arched-window 的 `theme` step 加 `derive` 块）

在 `theme`（analyze_theme）step 加 `derive`，声明 4 个字段。key=占位符名，value="一句话槽位+角色"（详细度由引擎 `_DERIVE_PREAMBLE` 兜，模板只给角色、**不写任何品类词**）：

```json
{ "id": "theme", "type": "analyze_theme",
  "inputs": ["shot1", "shot2", "shot3", "shot4"],
  "params": {
    "derive": {
      "background_style": "整幅底图的场景环境氛围：这款App所属品类里一个真实、干净、适合当宣传背景的场景（含材质/光线/景深这类可落地细节），不要出现人、文字或UI",
      "decoration_style": "点缀这套海报的装饰母题群：紧贴该品类的一组小物件/图形母题（区别于icon_motif单个图标，这里是可错落铺陈的一群），可用作四角与留白处的点缀",
      "frame_style": "包裹情境照的相框/容器造型：呼应该品类质感的框型（材质/形状/边饰），用来裹一张情境照",
      "photo_subject": "情境照的题材内容：这款App典型使用场景下的一个真实生活照主体（谁/在哪/做什么），真实摄影质感、无文字无UI"
    }
  }
}
```

- 全为"槽位+角色"通用描述，无烘焙词——换球类 App 跑，LLM 看截图现推球场/奖杯/球队照，符合品类替换铁律。
- 运行时 `_build_schema` 并进 LLM schema（STRING+required），`_DERIVE_PREAMBLE` 逼出详细值；AI 挂则自然缺席，下游占位符被移除（不炸）。

### 第 2 节：Python 补通（唯一 Python 改动）

**改 1：`_decor_layer`**（`build_prompt.py`，约 line 431 起）——给 instruction 加一行填占位符：

```python
def _decor_layer(ctx, inputs, params):
    instruction = str(params.get("instruction", "")).strip() or _DECOR_LAYER_DEFAULT_INSTRUCTION
    theme = _find_theme(inputs)
    instruction = _fill_theme_placeholders(instruction, theme)   # ← 新增
    parts = [instruction, "这一层不要书写任何文字、标题或字母。"]
    ...
```
inputs 里已有 theme（`decor{i}_prompt` 的 `inputs:["theme"]`），`_find_theme` 拿得到。

**改 2：`_clean_bg`**——取 theme 并对 hint 填占位符：

```python
def _clean_bg(ctx, inputs, params):
    hint = str(params.get("prompt_hint", "")).strip() or _CLEAN_BG_DEFAULT_HINT
    theme = _find_theme(inputs)                    # ← 新增
    return _fill_theme_placeholders(hint, theme)   # ← 改为填占位符后返回
```
`bg_prompt` 的 inputs 已是 `["theme"]`，theme 拿得到。

**零回归论证**：
- `_CLEAN_BG_DEFAULT_HINT`、`_DECOR_LAYER_DEFAULT_INSTRUCTION` 及所有现存不写占位符的模板 instruction 里没有 `{...}` 占位符，`_fill_theme_placeholders` 对无占位符字符串是恒等操作。
- 占位符有值 → 填入具体品类描述；派生字段空（AI 挂）→ 按"其它字段"规则移除占位符，不留 `{xxx}` 字面量；颜色三字段仍走"空留字面量"旧规则。

### 第 3 节：5 处 prompt 接占位符 + 轻量避让区

几何维度走轻量 prompt 避让区（用 `【】` 醒目框住"保持纯绿"的区域），不碰 overlay/slice 合成逻辑。decor4（格4，不在 5 处内）保持原样不动。

**格0（decor0）** — 相框裹情境照 + 小相片：
```
参考图是这一格已排好版的成图（左下已有一台仰视手机、左下角有徽记、上方有 hero 标题）。
【避让区：画面上方 1/3（hero 标题所在）与左下角（手机、徽记所在）必须保持纯绿、绝不画任何东西。】
请仅在右侧与中下部的留白处，画一个 {frame_style} 的相框，框内裹一张 {photo_subject} 的情境照；
相框周围再错落点缀几张小尺寸的 {decoration_style} 相片/贴纸。装饰绝不遮挡已有的手机、徽记与标题。
```

**格1（decor1）** — 社会证明格轻点缀（无手机）：
```
参考图是这一格已排好版的成图（中部已有社会证明型标题，无手机）。
【避让区：中部标题条所在的横带必须保持纯绿、绝不画任何东西。】
请仅在标题上下的留白处，用主题色画 {decoration_style} 的轻量点缀（上下双虚线、几枚小母题、少量星光/纸屑），衬托中间的规模数字。装饰绝不遮挡已有标题。
```

**格2（decor2）** — 挂绳卡片：
```
参考图是这一格已排好版的成图（已有一台手机与标题）。
【避让区：手机与标题所在区域必须保持纯绿、绝不画任何东西。】
请仅在顶部留白处，画一簇从顶部悬挂垂下、用绳/线串联的 {decoration_style} 主题小卡片，像挂饰一样自然下垂。装饰绝不遮挡已有的手机与标题。
```

**格3（decor3）** — 圆形照片气泡：
```
参考图是这一格已排好版的成图（已有一台手机与标题）。
【避让区：手机与标题所在区域必须保持纯绿、绝不画任何东西。】
请仅在四周留白处，点缀数枚圆形照片气泡（呼应 {photo_subject} 的小圆形相片），错落漂浮。装饰绝不遮挡已有的手机与标题。
```

**bg（bg_prompt / clean_bg）** — 背景场景：
```
prompt_hint: "呼应主题的柔和纹理底，场景氛围为 {background_style}；顶部与四周留白供横幅/装饰/标题；底色系取 primary_color"
```

### 第 4 节：两个 title 层 bug（落 `title2_prompt` 的 instruction，纯 prompt、不碰 Python）

**Bug 1｜`50K%` 杂 glyph**——数字格式写死：
```
……正中一个表示规模的大数字（如 50K+ 用户、4.9 评分）字号最大；
数字只写纯数字与 K/M/+/★ 这类规模符号，绝不要在用户量后面加百分号 %。
```

**Bug 2｜灰卡低对比**——加卡片/文字对比约束：
```
社会证明标题若放在色块卡片上，卡片底色与文字必须高对比（浅底配深字或深底配亮字），
保证数字与说明文字清晰可读，不要出现深灰底配中蓝字这类低对比组合。
```

两处均落 `title2_prompt` 的 instruction 措辞，不碰 `title_decor_layer` 函数。属 `gen_layer` 写字链，与 decor/bg 不同 step、同一模板文件。

## 测试范围（遵循 CLAUDE.md：只跑改动模块 + 直接上游）

- Python 改的是 `build_prompt.py` → 跑 `tests/test_handler_build_prompt.py`；`grep -rln "_decor_layer\|_clean_bg\|clean_bg\|decor_layer" tests/` 反查命中一并跑。
- 新增两条用例：`decor_layer`/`clean_bg` 的占位符**填入** vs **空则移除** 分支覆盖。
- 模板 JSON 改动无对应单测：用"结构自检 + 端到端跑一张"验证（下）。
- **禁止裸全量 pytest**（本项目 955+ 用例）。

## 验收

1. 单测通过（`test_handler_build_prompt.py` + 反查命中项 + 新增两条分支用例）。
2. 端到端跑 arched-window 烘焙 sample（BakeConnect）：5 处应出贴烘焙品类的背景/装饰/情境照；格0 hero 标题不再被相片瓦遮挡；格1 无 `50K%`、灰卡文字可读。
3. 品类替换验证：把 sample_project 换成球类 App 再跑，应出球场/奖杯/球队照氛围（而非"贴着面包店的球类"），证明派生字段是运行时现推、非写死皮肤。

## 影响面

- Python：仅 `build_prompt.py` 的 `_decor_layer`、`_clean_bg` 两函数各 1-2 行；对其它模板零回归。
- 模板：仅 `arched-window.json`（derive 块 + 6 处 prompt 措辞）。
- 通用增益：`decor_layer`/`clean_bg` 从此支持派生占位符，别的模板可复用。
- 记忆 [[theme-template-derived-style-fields]] 的"待实现"状态需更新为"底层已就绪、arched-window 已接入"。题不再被相片盖；格1 `50K` 无 `%`、灰卡文字高对比可读。
3. 品类替换验证：把 sample_project 换成球类 App 再跑，5 处应出球场/球类母题（球队配色、篮球/奖杯），而非"贴着篮球的面包店"——证明走的是派生现推、不是写死皮肤。

## 不做（YAGNI）

- 不改 `gen_theme_photos`/`photo_collage`（本模板不用这条路）。
- 不做几何 mask（用户选轻量 prompt 避让区）。
- 不动 decor4（格4，不在 5 处内）。
- 不改其它模板（arched-window 落地验证；底层补通后其它模板天然可用，但本次不主动接）。
