"""视觉回归基线用例（生成与比对共用，保证两侧参数一致）。

每个用例描述「用哪个预设、画什么文案、什么强调色、画布/截图尺寸」。
基线 PNG 由当前（重构后）text_effects 内核渲染并存档于 tests/_baseline/，回归测试
重渲染同一批用例与之做容差比对（见 test_text_visual_regression）。基线随内核口径
重生（plan 24），不再与旧版做像素 diff。

放在 tests/ 下而非源码，是因为它只服务测试；不依赖 PIL，纯数据 + 取 style 的 helper。
"""

from __future__ import annotations

from core.text_style import get_text_style

CANVAS = (1080, 1920)
APP_SIZE = (1179, 2556)
BG_RGB = (60, 30, 90)

# 每项：name（基线文件名，无扩展名）、style_id、title、accent_rgb。
# 覆盖关键引擎能力：纯霓虹胶囊 / 无胶囊纯白 / 超大首字 / 紧凑胶囊 / 固定深色普通段 /
# 整句大标题（uniform 分段）/ 斜体渐变+外发光 / 渐变立体胶囊。
# 注：plan 23 已全链路删除 show_subtitle，分段强调改由 style.emphasis_mode 声明，
# 故不再有「是否带副标题」维度；block_caps（emphasis_mode=uniform）覆盖整句等大路径。
# plan 32 追加 view_outline / learn_card 两条：覆盖「整块旋转 + 底卡 + 副标题描边」新路径。
CASES = [
    ("neon_pill", "neon_pill", "Capture Color Anchors", (255, 238, 88)),
    ("plain_white", "plain_white", "Capture Color Anchors", (255, 238, 88)),
    ("big_first", "big_first", "Capture Color Anchors", (120, 220, 255)),
    ("compact_pill", "compact_pill", "Snap Bright Moments", (255, 150, 90)),
    ("dark_sub", "dark_sub", "Save Every Detail", (255, 238, 88)),
    ("block_caps", "block_caps", "Add Fun Text Now", (255, 110, 200)),
    ("italic_neon", "italic_neon", "Mask Photo Stickers", (255, 78, 168)),
    ("gradient_pill", "gradient_pill", "Log Glow Day", (150, 102, 240)),
    ("view_outline", "view_outline", "Capture Color Anchors", (255, 238, 88)),
    ("learn_card", "learn_card", "Learn New Techniques", (138, 56, 224)),
]


def style_for(style_id: str):
    return get_text_style(style_id)
