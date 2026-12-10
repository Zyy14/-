# 文字样式抽象 + 副标题胶囊 设计文档

日期：2026-06-15
状态：已实现

## 背景与目标

参考图（`StoreImages/StoreImages03`、`StoreImages04`）的标题版式是「大首单词（霓虹发光）+
下方白色圆角胶囊里放彩色副标题」，例如 `Capture` 大字 + 白胶囊内深色 `Color Anchors`。

重构前 `text_overlay.add_headline()` 与参考图有两点不符：

1. **视觉差距**：副标题渲染为纯白文字、无胶囊；参考图是「白色圆角胶囊 + 跟随主题的彩色文字」。
2. **结构问题**：170 行函数里所有样式参数（字号系数、描边比例、阴影偏移/模糊/透明度、行距、侧边距）
   都是散落的魔法数字，与已抽成 `core/layouts` 包的布局抽象**不对称**——布局管「放哪」已模块化，
   样式管「长啥样」还没有。

**目标**：把文字样式抽象成一套数据类（与 `core/layouts` 对称），并补齐参考图里的白色副标题胶囊与
跟随主题的彩色文字。

## 范围

### 做

- 新建 `core/text_style.py`：`TextStyle` / `PillStyle` frozen dataclass + `DEFAULT_TEXT_STYLE` +
  `readable_on_white()`。
- 重写 `text_overlay.add_headline()`：魔法数字改读 `style.*`，新增 `style` 参数（默认 `None` →
  `DEFAULT_TEXT_STYLE`，向后兼容）。
- 视觉升级：副标题进白色圆角胶囊（带高斯模糊投影），文字色由 `readable_on_white(accent_rgb)` 自动
  派生「白底可读」深色。
- 新建 `tests/test_text_style.py`：守护默认值、对比度逻辑、`add_headline` 冒烟。
- 新建 `.claude/skills/store-image-style/SKILL.md`。

### 不做（YAGNI）

- 不固定品牌色：副标题色跟随每页 `accent_rgb` 自动派生，零配置。
- 不动 `core/layouts`、`core/orchestrator.py`、`config.py`。
- 不引入前端可视化样式编辑器。
- 不改 `headline_box()` 文案带坐标契约（layout golden 保持像素级一致）。

## 架构

### 新模块 core/text_style.py

与 `core/layouts/base.py` 对称的纯数据抽象，只依赖标准库（不 import PIL / image_utils）。

- `PillStyle`（frozen）：`enabled` / `fill_rgba` / `radius_frac` / `pad_x_frac` / `pad_y_frac` /
  `shadow_blur` / `shadow_alpha`。
- `TextStyle`（frozen）：`font_candidates` / `main_size_frac` / `sub_size_frac` / `min_main` /
  `min_sub` / `line_gap_frac` / `side_margin_frac` / `main_stroke_frac` / `main_stroke_rgba` /
  `shadow_offsets` / `shadow_alpha` / `shadow_blur` / `pill`（`field(default_factory=PillStyle)`）。
- `DEFAULT_TEXT_STYLE = TextStyle()`。
- `readable_on_white(rgb) -> (r,g,b)`：按 Rec.601 感知亮度，亮度 >120 时等比压暗（保持色相），
  否则原样返回。

所有尺寸都是相对系数（`*_frac`），由 `text_overlay` 按画布宽 W 或字号换算成像素，保证同一套样式在
不同画布尺寸上视觉一致。

### 重写 text_overlay.add_headline()

```python
def add_headline(image_path, title, accent_rgb=(255, 238, 88),
                 out_path=None, layout_obj=None, app_size=None,
                 style: "TextStyle | None" = None) -> str:
```

- `style is None` → `DEFAULT_TEXT_STYLE`。
- 字号/行距/侧边距/描边/阴影全部改读 `style.*`。
- 首单词：霓虹强调色填充 + 白描边 + 模糊阴影（沿用现逻辑，参数化）。
- 副标题：若 `pill.enabled`，按每行文本宽 + padding 画白色圆角胶囊（独立投影层高斯模糊），文字以
  `readable_on_white(accent_rgb)` 深色画在胶囊中央；`enabled=False` 时回退「纯白 + 阴影」。
- 文案带坐标仍由 `layout_obj.headline_box()` 给，底对齐逻辑不变。
- 分 4 个独立图层合成：胶囊投影 → 胶囊本体 → 文字阴影 → 文字。

### 调用点

`core/orchestrator.py:400` 不动，继续不传 `style`，默认产出即参考图风格。

## 测试

`tests/test_text_style.py`：
- `TextStyle` / `PillStyle` 默认值快照 + frozen 校验（防误改默认风格）。
- `readable_on_white()`：高亮色亮度显著下降并 ≤121；通道比例保持；暗色原样返回。
- `add_headline` 冒烟：纯色图 + 标题 → 产物存在、尺寸不变、不抛异常；空标题返回原图；关胶囊路径冒烟。

回归：`pytest tests/test_layouts.py` 9 个几何 golden 不漂移（视觉升级不覆盖文字渲染，不撞 golden）。

## 关键约束

- `tests/test_layouts.py` 只守护几何，不覆盖文字渲染——视觉升级不撞 golden。
- `generator.py` 兼容导出层不导出 `text_overlay` 符号，重构只需保持默认参数兼容。
- `core/orchestrator.py:400` 调用点不传 `style`，照常工作。

## 改动文件清单

| 文件 | 操作 |
|------|------|
| `core/text_style.py` | 新增 |
| `text_overlay.py` | 重写 `add_headline` + 读 TextStyle |
| `tests/test_text_style.py` | 新增 |
| `.claude/skills/store-image-style/SKILL.md` | 新增 |
| `docs/superpowers/specs/2026-06-15-text-style-design.md` | 新增（本文档） |
| `core/orchestrator.py` / `config.py` / `core/layouts/*` | 不动 |

## 验证结果

- `pytest tests/test_layouts.py tests/test_text_style.py`：通过（layout golden 无漂移，新测试全绿）。
- `pytest tests/`：59 passed。
