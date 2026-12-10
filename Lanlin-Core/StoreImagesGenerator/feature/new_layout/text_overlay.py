"""标题文案叠加（第六步）。

AI 图像模型直接渲染文字不可靠（拼写错误、字体不圆润、看不清）。
因此采用混合方案：模型只生成场景（不画标题），标题由本模块用 PIL 精确叠加。

风格对齐『最终产物参考』（StoreImages/StoreImages03、04）：
  - 圆润粗体字（Arial Rounded MT Bold / SF Rounded）
  - 首单词霓虹发光强调色 + 白色描边（neon glow + white outline）
  - 副标题放进白色圆角胶囊，文字用跟随主题强调色派生的深色（白底可读）
  - 浮起的玻璃质感投影（drop shadow），而非平淡半透明条

样式参数全部收口到 core.text_style.TextStyle（与 core.layouts 对称）。
渲染内核已迁移到 core.text_effects 声明式效果管线：本模块退化为「一进一出」
的薄壳（add_headline 开/存文件、add_headline_im 转发内核），不再持有合成逻辑。
"""
from pathlib import Path

from PIL import Image, ImageFont

from core.text_style import DEFAULT_TEXT_STYLE, TextStyle
from core.text_effects import render_text_layer
# 导入各 effect handler 模块以触发 @register 注册（fill/stroke/glow/decor/long_shadow）。
from core.text_effects import fill as _fill  # noqa: F401
from core.text_effects import stroke as _stroke  # noqa: F401
from core.text_effects import glow as _glow  # noqa: F401
from core.text_effects import decor as _decor  # noqa: F401
from core.text_effects import long_shadow as _long_shadow  # noqa: F401
from core.text_effects import shadow as _shadow  # noqa: F401


def _font_path(candidates) -> str:
    for p in candidates:
        if Path(p).exists():
            return p
    return ""


def _load_font(size: int, candidates) -> ImageFont.FreeTypeFont:
    fp = _font_path(candidates)
    if fp:
        return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def add_headline(
    image_path: str,
    title: str,
    accent_rgb=(255, 238, 88),
    out_path: str | None = None,
    layout_obj=None,
    app_size: tuple[int, int] | None = None,
    style: "TextStyle | None" = None,
    text_pos=None,
    text_palette=None,
) -> str:
    """
    叠加高级 App Store 风格文案：
    - 强调段大标题：霓虹强调色 + 白描边 + 高斯模糊投影。
    - 普通段：白色圆角胶囊（带投影）+ readable_on_white(accent) 派生的深色文字。
    - 阴影用独立高斯模糊层合成，保证在任何渐变底色上的清晰度与高级感。

    所有样式参数读自 style（默认 DEFAULT_TEXT_STYLE）。分段强调由 style 的
    emphasis_mode / emphasis_n 声明（不再有 show_subtitle 入参）。
    text_pos（可选）：文字位置覆盖 {x_frac, y_frac}，None = 走布局默认 band。

    薄包装：开文件 → add_headline_im → 存盘。空标题原样返回输入路径。
    """
    if not (title or "").strip():
        return image_path
    base = Image.open(image_path).convert("RGBA")
    base = add_headline_im(
        base, title, accent_rgb=accent_rgb, layout_obj=layout_obj,
        app_size=app_size, style=style, text_pos=text_pos,
        text_palette=text_palette,
    )
    target = out_path or image_path
    base.convert("RGB").save(target)
    return target


def add_headline_im(
    base: "Image.Image",
    title: str,
    accent_rgb=(255, 238, 88),
    layout_obj=None,
    app_size: tuple[int, int] | None = None,
    style: "TextStyle | None" = None,
    text_pos=None,
    text_palette=None,
) -> "Image.Image":
    """内存版叠加文案：在 base（RGBA）上画大标题 + 普通段，返回新 RGBA 图。不读写文件。

    空标题直接返回原图（RGBA）。渲染内核已迁移到 core.text_effects 的声明式效果管线：
    本函数仅做「一进一出」薄壳转发，签名与返回不变。无自定义 effects 的内置预设走
    内核的内置默认渲染（逐像素复刻历史合成），带 effects 的模板走 handler 管线。

    分段强调由 style 的 emphasis_mode / emphasis_n 声明（不再有 show_subtitle 入参）。
    text_pos（可选）：文字位置覆盖 {x_frac, y_frac}，None = 走布局默认 band。
    """
    if not (title or "").strip():
        return base.convert("RGBA")

    style = style or DEFAULT_TEXT_STYLE
    return render_text_layer(
        base, title, accent_rgb=accent_rgb, layout_obj=layout_obj,
        app_size=app_size, style=style, text_pos=text_pos,
        text_palette=text_palette,
    )
