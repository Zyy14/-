# Word 主题全面改造为 Kawaii 泡泡风

**日期**: 2026-08-11  
**状态**: 已批准设计,待实施  
**影响范围**: `logo_workflow.py` word 主题(类别体系、矩阵、styles.json、LLM 元提示)

---

## 背景

当前 word 主题存在风格分裂:
- **参考素材已对**: `word/prompt_library.json` 里 66/67 是标准 kawaii 泡泡风(三层描边 + 糖果背景 + 装饰元素)
- **但生成逻辑把它带偏**: 6 个类别里 5 个(bold_display/geometric_modern/condensed_tall/decorative_ornate/script_flowing)往科技/体育/优雅方向拉,矩阵塞了 `geometric sharp angles`/`thin elegant`/`metallic sheen` 等反 kawaii 值,styles.json 有 `neon_glow`(futuristic)/`3d_extrude`,完全没有三层描边维度

**用户诉求**: 整个 word 主题全改为 kawaii 泡泡风,对标 App Store 上 Toti/Splat/Tacoo 那类可爱应用 logo。

---

## 设计目标

从源头重构 word 主题,让类别/矩阵/风格池/LLM 元提示四层全面对齐 kawaii 泡泡风,确保无论随机到什么组合都不会带偏到电竞/科技/几何方向。

**核心特征(对标参考图分析)**:
1. **字体结构**: 胖圆字母、像气球、挤在一起高低起伏、手写不规则
2. **三层轮廓**(最醒目特征): 白描边 → 黑描边 → 彩色底,贴纸质感
3. **装饰元素**: 大多数带小爱心/星星/闪光/气泡点缀(~80%),少量留白(~20%)
4. **糖果背景**: 放射光/漫画网点/糖果渐变/霓虹糖色,不留透明/几何/极简边框
5. **质感**: 光泽高光/柔和投影/贴纸厚度,但不是硬 3D 挤出
6. **关键词语系**: 用 `cartoon wordmark` / `bubble typography` / `kawaii wordmark`,不用 `logo design`(易触发企业 logo/电竞 logo)

---

## 方案选择

**方案 A(选中)**: 类别塌缩为 kawaii 子风格  
把 6 个类别(bold_display 等)整体换成 kawaii 内部的圆润变体(`chunky_bubble` / `puffy_sticker` / `squishy_soft` 等),target_category 无论随机抽到哪个都是泡泡风变体,从源头堵死带偏。

**方案 B(未选)**: 保留 6 个类别名,只改描述内容  
类别键名 still 是 `bold_display`/`geometric_modern`,只改描述文字,名不副实会埋坑。

---

## 详细设计

### 一、类别体系重构

`_WORD_CATEGORY_DESCS` 和 `_WORD_CATEGORY_ROTATION` 替换为 6 个 kawaii 圆润子风格:

```python
_WORD_CATEGORY_DESCS = {
    "chunky_bubble": (
        "chunky bubble lettering, extra thick rounded letterforms that look inflated like balloons, "
        "letters squeeze together with uneven heights, playful bouncy rhythm"
    ),
    "puffy_sticker": (
        "puffy sticker aesthetic, rounded letterforms with visible depth and thickness, "
        "soft edges like peelable stickers, slightly raised 3D effect"
    ),
    "squishy_soft": (
        "squishy soft typography, letterforms with organic irregular curves, "
        "slightly deformed as if squeezed, handcrafted playful imperfection"
    ),
    "balloon_round": (
        "balloon-like rounded letters, each letterform approaches circular or capsule shapes, "
        "full plump proportions, friendly and approachable"
    ),
    "jelly_glossy": (
        "jelly glossy letterforms, rounded chubby letters with strong highlights and reflections, "
        "semi-transparent candy texture, shiny sweet aesthetic"
    ),
    "marker_handdrawn": (
        "hand-drawn marker typography, thick rounded brush strokes with irregular edges, "
        "intentionally uneven and tilted, casual playful feel"
    ),
}

_WORD_CATEGORY_ROTATION = [
    "chunky_bubble",
    "puffy_sticker", 
    "squishy_soft",
    "balloon_round",
    "jelly_glossy",
    "marker_handdrawn",
]
```

### 二、styles.json 重写

删除现有的 `neon_glow`/`3d_extrude`/`outline_stroke`/`textured`,替换为 6 种 kawaii 质感:

```json
[
  {
    "id": "candy_gloss",
    "name": "糖果光泽",
    "keywords": "candy glossy finish, vibrant gradient fill, sweet pastel colors, sticker sheen, playful highlights",
    "enabled": true
  },
  {
    "id": "jelly_soft",
    "name": "果冻软塑",
    "keywords": "soft jelly texture, semi-transparent letterforms, gentle inner shadow, squishy plastic feel, cute rounded",
    "enabled": true
  },
  {
    "id": "sticker_pop",
    "name": "贴纸鼓包",
    "keywords": "thick layered outline, subtle drop shadow, peel-off sticker effect, bold colorful, playful pop aesthetic",
    "enabled": true
  },
  {
    "id": "pastel_dream",
    "name": "马卡龙粉彩",
    "keywords": "soft pastel candy colors, low saturation dreamy hues, gentle glow, sweet macaroon aesthetic, friendly",
    "enabled": true
  },
  {
    "id": "frosting_sweet",
    "name": "糖霜甜点",
    "keywords": "frosting texture, creamy dessert colors, subtle highlights like icing, sweet soft finish, bakery aesthetic",
    "enabled": true
  },
  {
    "id": "neon_candy",
    "name": "霓虹糖色",
    "keywords": "vibrant neon candy colors, high saturation playful hues, energetic bright aesthetic, cheerful bold, kawaii pop",
    "enabled": true
  }
]
```

### 三、矩阵重构(7 维)

#### 1. `letter_style`(字母形态,8 个值)

删除 `geometric sharp angles` / `thin elegant sans-serif` / `metallic`,只留圆胖系:

```python
"letter_style": [
    "chunky bold bubble letters",
    "extra thick rounded letterforms",
    "soft puffy inflated shapes",
    "hand-drawn irregular curves",
    "squishy organic letterforms",
    "balloon-like rounded shapes",
    "compact chubby letters",
    "playful uneven rounded type",
],
```

#### 2. `outline_system`(描边层数,**新增维度**,8 个值)

这是图一最醒目、当前完全没有的特征。按"以描边为主"要求,三层/双层描边占 ~90%:

```python
"outline_system": [
    "thick white outline + thick black outline + colorful fill",  # 三层,重复 3 次提权
    "thick white outline + thick black outline + colorful fill",
    "thick white outline + thick black outline + colorful fill",
    "thick black outline + white inner glow",  # 双层
    "thick black outline + white inner glow",
    "thick colorful outline + white fill",  # 双层变体
    "subtle double outline soft shadow",  # 柔和双层
    "no outline solid fill only",  # 无描边,约 12.5%
],
```

#### 3. `letter_treatment`(字母排版,6 个值)

删除 `slightly tilted 5-degrees`(斜体是电竞风特征),其余微调:

```python
"letter_treatment": [
    "uppercase all letters bold",
    "lowercase rounded friendly",
    "mixed case playful bounce",
    "tight kerning letters squeeze together",
    "letters overlap slightly organic",
    "uneven baseline hand-drawn feel",
],
```

#### 4. `color_fill`(填充配色,12 个值)

删除 `transparent outlined only` / `metallic gold-silver sheen` / `textured patterned fill`,只留糖果色/渐变:

```python
"color_fill": [
    "pastel candy gradient pink-to-yellow",
    "vibrant rainbow multi-color spectrum",
    "soft peach-to-coral warm gradient",
    "mint-to-sky-blue fresh gradient",
    "lavender-to-pink dreamy gradient",
    "orange-to-fuchsia sunset gradient",
    "bubblegum pink solid bright",
    "lemon-yellow-to-lime cheerful gradient",
    "baby-blue-to-lilac soft gradient",
    "rose-gold blush gradient shimmer",
    "berry-purple-to-magenta rich gradient",
    "turquoise-to-aqua ocean gradient",
],
```

#### 5. `decorative_accent`(装饰元素,11 个值)

按"装饰为主 ~80%,少量留白 ~20%"要求,前 9 个装饰、后 2 个留白:

```python
"decorative_accent": [
    "tiny hearts floating around letters",
    "tiny hearts floating around letters",  # 重复提权
    "small sparkle stars scattered around",
    "small sparkle stars scattered around",  # 重复提权
    "heart embedded in letter O center",
    "letter O becomes cute eyes winking",
    "small bubbles or drops accent",
    "mini rainbow arc above letters",
    "tiny flower or leaf accent",
    "no decorative elements clean",
    "no decorative elements clean",  # 留白 ~18%
],
```

#### 6. `effect_style`(效果质感,6 个值)

删除 `3d extrusion depth`,只留 kawaii 质感:

```python
"effect_style": [
    "glossy highlight sheen candy-like",
    "soft inner shadow depth sticker",
    "gradient overlay smooth transition",
    "subtle glow halo around letters",
    "flat matte pastel finish",
    "frosting texture sweet finish",
],
```

#### 7. `background_style`(背景,10 个值)

按"只留 kawaii 糖果背景"要求,删除 `transparent clear no-background` / `geometric shapes pattern` / `minimal frame border`:

```python
"background_style": [
    "radial burst rays pastel colors",
    "candy gradient smooth transition pink-yellow",
    "comic halftone dots pattern colorful",
    "soft clouds fluffy dreamy background",
    "confetti scattered playful background",
    "gradient sunset orange-to-pink vibrant",
    "bubblegum pink-to-lavender gradient",
    "rainbow stripes soft pastel",
    "starburst rays cute kawaii colors",
    "cotton-candy gradient baby-pink-to-blue",
],
```

### 四、LLM 元提示改动

`_build_logo_prompt` 的 word 分支(`logo_workflow.py:2479-2506`)改三处:

#### 改动 1: Step 1 加 kawaii 定性

现在:
```python
f"## Step 1 — Extract visual principles from reference\n"
f"Study the reference below. Extract ONLY its design principles, visual balance, "
f"and aesthetic mood — ignore specific letterforms and styles.\n"
f"REFERENCE: {base_prompt}\n\n"
```

改为:
```python
f"## Step 1 — Extract visual principles from reference\n"
f"Study the reference below. It exemplifies kawaii bubble lettering — chunky rounded letters, "
f"playful hand-drawn feel, candy colors, sticker aesthetic. Extract ONLY its design principles, "
f"visual balance, and aesthetic mood — ignore specific letterforms.\n"
f"REFERENCE: {base_prompt}\n\n"
```

#### 改动 2: Hard constraints 扩充

现在(2500-2505 行):
```python
f"Hard constraints:\n"
f"- Follow the mandatory combo exactly — all typography parameters are non-negotiable\n"
f"- Text is the primary visual element, filling most of the frame\n"
f"- Square canvas, no rounded corners\n"
f"- Legible and recognizable letterforms\n"
f"- English only, 80-150 words"
```

改为(加 4 条 kawaii 核心约束 + 负向兜底):
```python
f"Hard constraints:\n"
f"- Follow the mandatory combo exactly — all typography parameters are non-negotiable\n"
f"- Kawaii aesthetic: chunky rounded letterforms, playful proportions, candy colors, friendly feel\n"
f"- Letters should be bold and soft with rounded edges — avoid thin, sharp, geometric, or angular letterforms\n"
f"- If combo specifies outline system, render it exactly (white outline → black outline → fill layers)\n"
f"- Background must be vibrant and playful — radial burst, candy gradient, halftone dots, or cute patterns\n"
f"- Text is the primary visual element, filling most of the frame\n"
f"- Square canvas, no rounded corners\n"
f"- Legible and recognizable letterforms even with decorative style\n"
f"- NO esports logo, NO gaming logo, NO futuristic font, NO metallic effect, NO sharp angular letters\n"
f"- English only, 80-150 words"
```

新增的核心约束:
- kawaii 总纲(圆胖/可爱/糖果色)
- 反向禁止瘦/尖/几何字形
- 三层描边强制渲染(如果 combo 指定了 outline_system)
- 背景强制活泼(糖果渐变/网点/放射)
- 负向兜底 9 个词(no esports / no gaming / no futuristic / no metallic / no sharp angular)

#### 改动 3: combo_lines 新增 outline_system 维度

word 分支的 combo_lines(2456-2465 行)新增一行:

```python
elif theme == "word":
    combo_lines = (
        f"\n## Mandatory variation combo (MUST follow exactly)\n"
        f"- Letter style: {combo.get('letter_style', '')}\n"
        f"- Outline system: {combo.get('outline_system', '')}\n"  # 新增
        f"- Letter treatment: {combo.get('letter_treatment', '')}\n"
        f"- Color fill: {combo.get('color_fill', '')}\n"
        f"- Effect style: {combo.get('effect_style', '')}\n"
        f"- Composition: {combo.get('composition', '')}\n"
        f"- Decorative accent: {combo.get('decorative_accent', 'no decorative elements clean')}\n"
        f"- Background style: {combo.get('background_style', '')}\n"
    )
```

---

## 文件改动清单

1. **logo_workflow.py**:
   - 替换 `_WORD_CATEGORY_DESCS`(6 个键全换)
   - 替换 `_WORD_CATEGORY_ROTATION`(6 个键全换)
   - 重构 `_WORD_VARIATION_MATRIX`(7 维,新增 `outline_system`,其余 6 维全换值)
   - 修改 `_build_logo_prompt` word 分支的 Step 1 引导(加 kawaii 定性)
   - 修改 word 分支的 Hard constraints(扩充 4 条 + 负向兜底)
   - 修改 word 分支的 combo_lines(新增 outline_system 行)

2. **logo_workflow/word/styles.json**:
   - 删除 6 个旧条目(`flat_solid` / `gradient_fill` / `3d_extrude` / `outline_stroke` / `textured` / `neon_glow`)
   - 新增 6 个 kawaii 质感条目(`candy_gloss` / `jelly_soft` / `sticker_pop` / `pastel_dream` / `frosting_sweet` / `neon_candy`)

3. **docs/code-map.md**:
   - 更新 `_WORD_CATEGORY_DESCS` 行(第 100 行):类别名从 bold_display/script_flowing/geometric_modern/decorative_ornate/condensed_tall/playful_rounded 改为 chunky_bubble/puffy_sticker/squishy_soft/balloon_round/jelly_glossy/marker_handdrawn
   - 更新 `_WORD_VARIATION_MATRIX` 行(第 102 行):维度从 7 维(letter_style/letter_treatment/color_fill/effect_style/composition/decorative_accent/background_style)改为 7 维(letter_style/**outline_system**/letter_treatment/color_fill/effect_style/composition/decorative_accent/background_style,明确列出 outline_system 的三层描边)
   - 更新 word combo_lines 行(第 122 行):说明新增了 outline_system 维度

---

## 验证标准

改完后生成一批 word logo,目测检查:
1. 字母形态:全部是圆润胖字母,没有瘦/尖/几何字形
2. 描边:大多数(~90%)有明显描边(三层或双层),少量无描边
3. 装饰:大多数(~80%)有小爱心/星星/闪光等点缀
4. 背景:全部是糖果渐变/放射光/网点等活泼背景,无透明/极简边框
5. 质感:有光泽/贴纸厚度/柔和投影,但不是硬质 3D 挤出
6. 整体:无一张是电竞/科技/几何现代风格

---

## 风险与取舍

**风险**:类别键名全换,如果有外部脚本/工具硬编码了 `bold_display` 等旧键名会失效。  
**缓解**:grep 全项目确认无硬编码依赖,word 主题只在 `logo_workflow.py` 内部使用,外部只通过 `--theme word` 调用,键名改动不影响外部。

**取舍**:牺牲了原 word 主题的多样性(原本覆盖优雅/几何/现代等多种排版风格),全面向 kawaii 泡泡风收敛。  
**理由**:用户诉求明确"主要做圆润泡泡风",且原矩阵的多样性实际导致风格分裂、参考素材与生成结果不匹配,不如专注做好一个风格。

---

## 后续扩展

如果未来需要其他 wordmark 风格(如优雅脚本/几何现代/复古装饰),建议新开独立主题(如 `word_elegant` / `word_geometric`),而不是把它们塞回 word 主题,避免再次风格稀释。
