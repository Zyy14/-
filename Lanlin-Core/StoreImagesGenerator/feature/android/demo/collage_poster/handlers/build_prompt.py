"""build_prompt handler：按命名模板把「项目输入 + 模板私有风格字段」拼成一条 prompt。

三个内置命名模板（迁自 pipeline.py，不改拼法与措辞）：
  - `portrait_bg`：人像图生图背景。迁 `build_background_prompt`——App 描述 + 人像取景/姿态
    + 场景 + 构图各项，末尾自动追加保脸硬约束 `_KEEP_PORTRAIT`。
  - `clean_bg`：干净展示背景（无人像）。迁 `render_showcase_bg` 的 hint 逻辑——取
    `params.prompt_hint`，缺省给通用干净渐变句。无保命约束（本就不含人物）。
  - `clash_bg`：撞色渐变背景（无人像）。配色从 `core.bg_prompt` 的撞色池（`clash_*`）
    随机取一条高饱和双色片段——与 App 主题**解耦**（不读 theme），只驱动色相基调；渐变走
    上→下垂直方向（每条竖切片一致）。装饰**复用工具流背景逻辑**（`core.prompt_builder`
    的 `_build_rule_2_space` 空间感 + `_build_rule_3_decorations` 星芒/光尘/bokeh/空心轮廓
    母题），并把分布覆盖成「顶部横带更密、往下渐稀」以适配竖切 4 片。随机源锚 `ctx.seed`
    （同 seed 同色同装饰、跨 run 不同）；`params.bg_prompt_id` 显式指定则锁定配色（装饰仍随
    seed 变）。
  - `decorate`：步骤3 补装饰/画 slogan。迁 `_build_step3_prompt`——slogan 文案 +
    排布指令，末尾自动追加「只加不改」硬约束 `_KEEP_UNCHANGED`。
  - `foreground`：前景（绿幕底）出图。前景内容描述（params.content）+ 末尾自动追加
    「前景以外纯绿 + 照抄截图」硬约束 `_KEEP_GREENSCREEN`，配 overlay_foreground 用。
  - `decor_layer`：**只画装饰的绿幕层**（不写字）。配 overlay_foreground 用——AI 只出
    装饰、抠绿后 PIL 叠回，背景像素级保留。替代 `decorate_only`+`ai_image` 那条
    「整张重画 + 靠 prompt 求它别改背景」的老路。
  - `title_decor_layer`：**标题 + 装饰同层的绿幕层**。首图标题交给出图模型写（要艺术感），
    与装饰一次出、同一层抠绿叠回，故背景同样一动不动。配 overlay_foreground 用。
  - `theme_photo`：主题照片 prompt（迁自 gen_theme_photos._PHOTO_PROMPT）。app_desc + vibe +
    可选 `params.instruction`（可含 `{photo_subject}` 等派生占位符）。供 gen_theme_photos
    主题模式吃；不给 instruction 时产出与内部老 prompt 等价、零回归。

分工：**项目输入**（app_desc / slogan）一律从 `ctx.shared` 读；**模板私有风格字段**
（人像取景、场景、构图、排布指令、prompt_hint 等）从 `params` 读。保命约束由命名模板
自动追加，模板作者无需（也不该）自己写。产出 str。
"""
from __future__ import annotations

import random
from typing import Any

# —— 保命硬约束（迁自 pipeline.py，逐字不改）——

# 步骤3 图生图末尾统一追加的「只加不改」硬约束。
_KEEP_UNCHANGED = (
    "严格保持画面中已有的手机、屏幕内容、背景完全不变，"
    "只在原本空白的区域添加上述元素，不要移动、缩放、重绘或遮挡手机与屏幕。"
)

# decorate_only 末尾追加的加强版「只加点缀、连文字都不动」硬约束——比 _KEEP_UNCHANGED
# 多保护「已画好的标题文字」。后三张展示图的标题已由 gen_title 本地画好，此步只补氛围
# 点缀，绝不能再写字或改动任何已有文字（否则会与本地标题重叠/冲突）。
_KEEP_UNCHANGED_WITH_TEXT = (
    "严格保持画面中已有的手机、屏幕内容、背景与所有已有文字（含标题）完全不变，"
    "不要书写、添加、重绘、遮挡或改动任何文字，只在原本空白的区域添加上述装饰元素，"
    "也不要移动、缩放、重绘或遮挡手机与屏幕。"
)

# 背景图生图末尾统一追加的「保脸」硬约束（B档：保身份、放场景）。
_KEEP_PORTRAIT = (
    "人物须与参考人像为同一个人，保持面部特征、五官与身份一致；"
    "可依据App主题调整其表情、妆造、发型细节、姿态、着装与所处环境，"
    "但不要改变这张脸本身，也不要生成任何文字或UI。"
)

# clean_bg 的缺省 hint（迁自 render_showcase_bg）。
_CLEAN_BG_DEFAULT_HINT = (
    "以App截图提取的主题色做一张干净的竖版渐变背景，柔和同系色自然过渡，"
    "顶部与底部留白干净，高级简约，不含任何人物、文字、UI控件与水印"
)

# clash_bg 的垂直渐变硬约束（wide-canvas 私有）：撞色池 fragment 只描述「色相怎么撞」、
# 不含方向；本模板出的底图最后要切成 4 张竖版上架图，故渐变走**上→下垂直**方向——每一竖
# 切片都拿到同一条上下渐变，天然一致；同时钉死连续无缝、不得出现竖向分割线（免得看起来
# 像几张图拼的）。措辞在 clean_bg 原横向表述基础上改成垂直方向。
_CLASH_BG_BAND = (
    "把上面这套撞色渲染成一张**横向宽幅全景**的背景（很宽、很矮的横构图，宽约为高的两倍）："
    "两种色相沿**垂直方向**由上到下自然过渡、通篇连成一整片，任意一条竖直切面上的上下渐变都一致，"
    "整幅画面必须是连续不断的一整块渐变，绝对不要分成几块/几栏/几幅拼在一起，"
    "不要出现任何竖向分割线、边框、画框、拼接缝、并排的方块或面板。"
)

# clash_bg 的装饰分布覆盖（wide-canvas 私有）：工具流 rule_3 自带的分布语可能是「上方四角
# 更密」，但本底图要竖切 4 片——只有最左/最右片才有「角」，会导致中间两片装饰偏少。故用这句
# 显式覆盖成「顶部一整条横带最密、往下均匀渐稀」，四条竖切缝两侧密度一致，切片后每片都均匀。
_CLASH_BG_DIST_OVERRIDE = (
    "分布规则以此为准（覆盖上文任何关于装饰分布的描述）：所有装饰在画面**顶部一整条横带**"
    "最密集，然后沿整幅宽度均匀地往下逐渐变稀，左右方向上密度处处一致、不要只堆在两侧角落，"
    "这样无论从哪里竖切一刀，切出来的每一竖条顶部都有装饰、且疏密相当。"
)

# clash_bg 末尾的排除句：装饰保持极淡通透，仍是供后续叠内容的纯净底图。
_CLASH_BG_EXCLUDE = (
    "所有装饰都要极淡、通透、若隐若现，不抢戏、不喧宾夺主，整幅仍要高级耐看、有呼吸感。"
    "画面不含任何人物、手机、卡片、手部、文字、UI控件与水印——这是一张纯净底图，"
    "后续会在其上叠加内容。"
)


def handle_build_prompt(ctx, inputs: Any, params: dict) -> str:
    """按 params.template 分派到内置命名模板，返回拼好的 prompt 字符串。

    `inputs` 为本 step 解析后的黑板产物：命名模板若需要主题事实（如 decorate 的四张
    对齐），可从 inputs 里取 `analyze_theme` 产出的主题 dict。inputs 缺省 / 无主题 dict
    时各模板退回原有行为（老 meetup 等无主题模板不受影响）。
    """
    template = params.get("template")
    builder = _TEMPLATES.get(template)
    if builder is None:
        raise ValueError(
            f"build_prompt 未知 template={template!r}（可用：{sorted(_TEMPLATES)}）"
        )
    return builder(ctx, inputs, params)


# —— 主题字段名（与 analyze_theme 产出的 dict 对齐）——
_THEME_KEYS = (
    "primary_color", "accent_color", "title_text_color",
    "font_style", "icon_motif", "vibe_words",
)

# 标题字号统一口径（方案 A）：给一个确定的相对字高锚点 + 明确「四张一致、不随留白缩放」。
# 各张背景/留白不同，出图模型会「按留白撑字」导致字号跨帧漂移；这里钉死绝对锚点治漂移。
# 作为主题约束的一部分随 theme 一起注入，四张 decorate 天然吃同一份 → 字号一致。
_TITLE_SIZE_SPEC = (
    "标题字高统一约为画布高度的 6%（副标题约为主标题的 60%），四张图必须使用完全一致的字号，"
    "不要因为某张留白更多或更少而把标题放大或缩小"
)

# 首图（hero）标题字号：hero 是单张独立出图、标题为画面焦点，故比其余展示图放得更大。
_HERO_TITLE_SIZE_SPEC = (
    "标题字高约为画布高度的 12%（副标题约为主标题的 60%），作为画面的视觉焦点要足够大、醒目大气，"
    "但仍完整清晰、不被裁切、不压到卡片主体上"
)


def _hero_title_size_spec(title_size_frac=None) -> str:
    """hero/装饰标题的字高约束句。

    缺省（None）回落固定的 `_HERO_TITLE_SIZE_SPEC`(12%)——保护单张 hero 模板（card-fan）不回归。
    给了 `title_size_frac`（如 0.07）则按它拼字高句：宽画布把多个标题切进单格时，整幅高的
    12% 会撑爆单格，需按单格观感调小（措辞仍走 hero 的「醒目大气」口径，只替换百分比数值）。
    """
    if title_size_frac is None:
        return _HERO_TITLE_SIZE_SPEC
    pct = round(float(title_size_frac) * 100)
    return (
        f"标题字高约为画布高度的 {pct}%（副标题约为主标题的 60%），作为该格的视觉焦点要醒目大气，"
        "但仍完整清晰、不被裁切、不压到主体上"
    )


def _find_theme(inputs: Any) -> dict | None:
    """从 inputs 里挑出 analyze_theme 产出的主题 dict（按主题字段特征识别）。

    inputs 形态跟随模板（单值 / 列表 / 缺省）。凡是含主题关键字段的 dict 即视为主题；
    找不到返回 None，让命名模板退回无主题行为。
    """
    items = inputs if isinstance(inputs, list) else [inputs]
    for it in items:
        if isinstance(it, dict) and any(k in it for k in _THEME_KEYS):
            return it
    return None


def _format_theme_constraint(theme: dict, size_spec: str = _TITLE_SIZE_SPEC) -> str:
    """把主题 dict 格式化成一段确定的中文约束句（四张 decorate 吃到同一份具体值）。

    只用真实存在的字段拼句，空字段跳过；色值/字体/母题都落成具体文字，替代原先各
    instruction 里「取自 App 主题色」的口头描述，保证跨帧一致。

    `size_spec`：标题字号约束句，缺省用四张一致口径的 `_TITLE_SIZE_SPEC`；单张独立出图
    的场景（如 card-fan hero）可传入自己的字号句覆盖，把标题放得更大。
    """
    primary = str(theme.get("primary_color") or "").strip()
    accent = str(theme.get("accent_color") or "").strip()
    title = str(theme.get("title_text_color") or "").strip()
    font = str(theme.get("font_style") or "").strip()
    motif = str(theme.get("icon_motif") or "").strip()
    vibe = theme.get("vibe_words")
    vibe_words = [str(w).strip() for w in vibe if str(w).strip()] if isinstance(vibe, list) else []

    parts: list[str] = []
    if font:
        parts.append(f"标题使用「{font}」风格字体")
    parts.append(size_spec)
    if title:
        parts.append(f"标题文字主体色为 {title}")
    if accent:
        parts.append(f"关键词用强调色 {accent} 突出")
    if primary:
        parts.append(f"整体装饰与点缀取主题主色 {primary}")
    if motif:
        parts.append(f"在标题旁或左上角画一个「{motif}」母题的小图标，颜色取自上述主题色")
    if vibe_words:
        parts.append(f"整体氛围贴合：{'、'.join(vibe_words)}")

    if not parts:
        return ""
    return "严格遵循以下统一视觉主题（四张图共用同一份，务必一致）：" + "；".join(parts) + "。"


def _format_decor_constraint(theme: dict) -> str:
    """装饰专用主题约束：只取「装饰维度」字段（主色/强调/母题/氛围），**不含**标题
    字色/字体/字号锚点——decorate_only 不写字、不碰文字，故与标题相关的约束一律不注入，
    避免诱导出图模型去画标题。空字段跳过；找不到任何可用字段返回空串。
    """
    primary = str(theme.get("primary_color") or "").strip()
    accent = str(theme.get("accent_color") or "").strip()
    motif = str(theme.get("icon_motif") or "").strip()
    vibe = theme.get("vibe_words")
    vibe_words = [str(w).strip() for w in vibe if str(w).strip()] if isinstance(vibe, list) else []

    parts: list[str] = []
    if primary:
        parts.append(f"装饰与点缀取主题主色 {primary}")
    if accent:
        parts.append(f"点缀可用强调色 {accent} 提亮")
    if motif:
        parts.append(f"母题小图标采用「{motif}」造型")
    if vibe_words:
        parts.append(f"整体氛围贴合：{'、'.join(vibe_words)}")

    if not parts:
        return ""
    return "装饰配色与气质统一遵循主题（四张共用同一份）：" + "；".join(parts) + "。"


def _portrait_bg(ctx, inputs: Any, params: dict) -> str:
    """人像背景图生图 prompt：App 描述 + 人像/场景/构图，末尾追加保脸约束。

    迁 `build_background_prompt`：按固定顺序拼命名短句，空字段跳过，中文逗号连接。
    App 描述取自 shared.app_desc；人像取景/姿态/场景/构图各项为模板私有，从 params 读。
    """
    app_desc = str(ctx.shared.app_desc or "").strip()
    parts: list[str] = []
    if app_desc:
        parts.append(f"这是一张为如下App制作的竖版上架背景图：{app_desc}")
    # 顺序：人像取景/姿态 → 场景 → 构图各项（重打光/渐变/留白/风格/排除）
    for key in ("framing", "pose", "scene", "relight", "gradient",
                "whitespace", "style", "exclude"):
        s = str(params.get(key) or "").strip()
        if s:
            parts.append(s)
    parts.append(_KEEP_PORTRAIT)
    return _fill_theme_placeholders("，".join(parts), _find_theme(inputs))


def _clean_bg(ctx, inputs: Any, params: dict) -> str:
    """干净展示背景 prompt：取 params.prompt_hint，缺省给通用干净渐变句。

    hint 里可写派生占位符（如 `{background_style}`）；若给了 analyze_theme 主题 dict
    （inputs），本函数按主题就地填成具体值——派生字段有值填入、空则移除占位符，颜色三字段
    空则留字面量（见 `_fill_theme_placeholders`）。无占位符的旧 hint 是恒等操作、零回归。
    """
    hint = str(params.get("prompt_hint", "")).strip() or _CLEAN_BG_DEFAULT_HINT
    theme = _find_theme(inputs)
    prompt = _fill_theme_placeholders(hint, theme)
    # clean_bg 过去只吃模板提示词；宽画布背景需要明确了解产品语义时，模板可按需开启。
    # 不默认注入，避免改变既有模板的实际出图 prompt。
    if params.get("include_app_desc"):
        app_desc = str(ctx.shared.app_desc or "").strip()
        if app_desc:
            prompt = f"为以下 App 制作背景图：{app_desc}。{prompt}"
    return prompt


# clash_bg 随机选色只在撞色档里挑（clash_* 前缀），不掺 mono/soft/lux 低饱和档，
# 否则又会回到「平淡」。
_CLASH_ID_PREFIX = "clash_"


def _clash_bg(ctx, inputs: Any, params: dict) -> str:
    """撞色渐变背景 prompt：撞色片段 + 上→下垂直渐变约束 + 复用工具流空间感/装饰 + 分布覆盖。

    配色与 App 主题**解耦**——从 `core.bg_prompt` 的撞色档（`clash_*`）取 fragment，
    只驱动色相基调，不读 theme/inputs。选色规则：
      - `params.bg_prompt_id` 显式指定 → 锁定该**配色**，不随机（取不到则由 get_bg_fragment
        回退池子默认）；注意装饰仍随 ctx.seed 变化，只锁色不锁装饰。
      - 缺省 → 用 `ctx.seed` 派生的 rng 从所有 `clash_*` id 里随机挑，同 seed 同色。
    装饰**复用工具流背景逻辑**：`core.prompt_builder._build_rule_2_space`（半透明几何层次/
    光束/雾等空间感）+ `_build_rule_3_decorations`（星芒/光尘/bokeh/空心轮廓等母题），用同一
    条 seeded rng 驱动 → 同 seed 同装饰（snapshot 可复现）、跨 run 不同。工具流 rule_3 自带
    的分布语（可能「上方四角更密」）不适配竖切 4 片，故末尾用 `_CLASH_BG_DIST_OVERRIDE`
    显式覆盖成「顶部横带更密、往下均匀渐稀」。方向与无缝性由 `_CLASH_BG_BAND` 钉死（上→下
    垂直渐变），末尾 `_CLASH_BG_EXCLUDE` 收尾。各段换行拼接。
    """
    from core.bg_prompt import get_bg_fragment, list_bg_prompts
    from core.prompt_builder import _build_rule_2_space, _build_rule_3_decorations

    # 单条 seeded rng 贯穿「选色 → 空间感 → 装饰」，全程确定：同 seed 逐字一致、跨 seed 不同。
    rng = random.Random(f"{ctx.seed}|clash_bg")

    explicit_id = str(params.get("bg_prompt_id", "")).strip()
    if explicit_id:
        fragment = get_bg_fragment(explicit_id)
    else:
        clash_ids = [
            p["id"] for p in list_bg_prompts()
            if str(p.get("id", "")).startswith(_CLASH_ID_PREFIX)
        ]
        fragment = get_bg_fragment(rng.choice(clash_ids)) if clash_ids else get_bg_fragment(None)

    space = _build_rule_2_space(rng)          # 复用工具流：空间感（几何层次/光束/雾）
    decorations = _build_rule_3_decorations(rng)  # 复用工具流：装饰母题（星芒/光尘/bokeh/轮廓）

    parts = [
        fragment,
        _CLASH_BG_BAND,
        space,
        decorations,
        _CLASH_BG_DIST_OVERRIDE,
        _CLASH_BG_EXCLUDE,
    ]
    hint = str(params.get("prompt_hint", "")).strip()
    if hint:
        parts.append(hint)
    return "\n".join(parts)


def _decorate(ctx, inputs: Any, params: dict) -> str:
    """步骤3 补装饰/画字 prompt：slogan 文案 + 主题约束 + 排布指令，末尾追加「只加不改」约束。

    迁 `_build_step3_prompt`：文案优先取 params.text，其次按 params.slogan_index 取
    shared.slogans[N]，最后回落 shared.slogan。
    若 inputs 里带 `analyze_theme` 主题 dict，则把主色/强调色/标题字色/字体/母题/氛围
    格式化成一段**确定的统一约束**拼进来（四张 decorate 吃同一份值 → 一致）；无主题时
    退回原「slogan + instruction + 保命约束」行为（老模板不回归）。instruction 仍作
    模板私有排布微调保留。各段换行拼接。
    """
    text = str(params.get("text") or "").strip()
    if text:
        slogan = text
    else:
        index = params.get("slogan_index")
        slogans = getattr(ctx.shared, "slogans", ()) or ()
        if isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(slogans):
            slogan = str(slogans[index] or "").strip()
        else:
            slogan = str(ctx.shared.slogan or "").strip()
    instruction = str(params.get("instruction", "")).strip()
    theme = _find_theme(inputs)
    parts: list[str] = []
    if slogan:
        parts.append(f"在画面留白处写上这句标题文案：「{slogan}」。")
    if theme is not None:
        theme_line = _format_theme_constraint(theme)
        if theme_line:
            parts.append(theme_line)
    if instruction:
        parts.append(instruction)
    parts.append(_KEEP_UNCHANGED)
    return "\n".join(parts)


def _decorate_only(ctx, inputs: Any, params: dict) -> str:
    """只加点缀、不写标题的装饰 prompt：给后三张展示图（标题已由 gen_title 本地画好）
    补一层氛围点缀。

    与 `decorate` 的关键区别：
      - **不含** slogan「写标题文案」那句——标题已在图上，不能再写；
      - 主题约束走 `_format_decor_constraint`（只装饰维度，不注入标题字色/字体/字号）；
      - 末尾追加加强版 `_KEEP_UNCHANGED_WITH_TEXT`，连已有文字都保护。
    instruction 仍作模板私有排布微调保留（缺省给一句克制的点缀指令）。各段换行拼接。
    """
    instruction = str(params.get("instruction", "")).strip() or _DECOR_DEFAULT_INSTRUCTION
    theme = _find_theme(inputs)
    parts: list[str] = [instruction]
    if theme is not None:
        decor_line = _format_decor_constraint(theme)
        if decor_line:
            parts.append(decor_line)
    parts.append(_KEEP_UNCHANGED_WITH_TEXT)
    return "\n".join(parts)


# decorate_only 缺省排布指令：克制点缀、不喧宾夺主，绝不写字。
_DECOR_DEFAULT_INSTRUCTION = (
    "在手机四周与画面留白处点缀少量与主题相关的小装饰（光点、飘浮小图形、母题小图标），"
    "疏密克制、不喧宾夺主，配色与气质与背景自然呼应，像从氛围里自然生长出来而非硬贴。"
)


# foreground 末尾统一追加的「纯绿幕 + 照抄截图」硬约束（仿 ai_client._KEEP_PHONE_MOCKUP
# 的成因）：gpt-image 的 /images/edits 输出不保留透明通道，故让前景以外全是纯绿，下游
# `_chroma_key_green` 连通域抠绿转透明，再 PIL 合成到真底图。截图内容强约束照抄不重绘。
_KEEP_GREENSCREEN = (
    "只绘制上述前景主体，前景以外的整个背景必须是纯正的绿色（RGB 约 0,255,0）的纯色背景，"
    "不要有任何阴影、渐变、花纹、其它物体或装饰，背景只保留纯绿。"
    "凡把App截图放入卡片/画面的地方，必须照抄该截图的界面内容、不要重绘或改写其中的文字与图标，"
    "可对截图做整体的缩放、旋转与透视以贴合卡片，但不改变其像素内容本身。"
    "不要生成任何标题文案或多余文字。"
)

_KEEP_SEMANTIC_FOREGROUND = (
    "只绘制上述独立前景情景图或视觉卡，画布其余区域必须是纯正绿色（RGB 约 0,255,0）纯色底，"
    "不得出现阴影、渐变、花纹或任何背景。参考截图只用于理解功能，绝不复制、裁剪、重绘或嵌入其像素。"
    "不要生成手机、设备边框、App UI、状态栏、截图、可读文字、字母、数字或 logo。"
)


_COLOR_KEYS = ("primary_color", "accent_color", "title_text_color")


def _fill_theme_placeholders(content: str, theme: dict | None) -> str:
    """把 content 里的 {字段名} 占位符按 theme 填成具体值。

    两条规则：
      - 颜色三字段（{primary_color}/{accent_color}/{title_text_color}）：空则保留字面量
        （便于一眼看出主题没给这个色，行为与旧版一致）。
      - 其它任意字段（派生字段如 {background_style} 等）：有值填入；空/缺失则移除该占位符
        （避免一大段生图 prompt 里蹦出 {xxx} 字面量）。
    用显式 replace 而非 str.format——content 是大段中文、可能含裸 `{`/`}`，format 会炸。
    """
    if not content or not isinstance(theme, dict):
        return content
    # 颜色三字段：非空才填，空则留字面量（旧行为）
    for key in _COLOR_KEYS:
        val = str(theme.get(key) or "").strip()
        if val:
            content = content.replace("{" + key + "}", val)
    # 其余字段（派生字段等）：有值填、空则移除占位符
    for key, raw in theme.items():
        if key in _COLOR_KEYS or key == "_fallback":
            continue
        val = str(raw).strip() if isinstance(raw, str) else ""
        content = content.replace("{" + key + "}", val)
    return content


def _foreground(ctx, inputs: Any, params: dict) -> str:
    """前景（绿幕底）出图 prompt：模板私有的前景内容描述 + 末尾追加绿幕硬约束。

    配 `overlay_foreground` handler 用：AI 出「纯绿幕背景的前景」，抠绿后叠到真底图。
    前景该画什么由 `params.content` 给（如「4 张截图捏底角扇形展开」「一只手捏卡片」）；
    content 里可写 `{accent_color}`/`{primary_color}`/`{title_text_color}` 占位符，本函数按
    主题 dict 就地填成具体色值——这样「衣袖/贴纸用强调色」这类指令自带确定 hex，不必依赖
    「上面提到的强调色」这种前向引用（色值原先只在其后的装饰约束里首次出现，模型读到指令时
    尚无色值可依）。若给了 `analyze_theme` 主题 dict（inputs），默认再追加装饰维度约束对齐
    配色（不含标题字色/字体，前景不写字）。

    `params.skip_decor_constraint`（bool，默认 False）：置 True 则**不**追加那条装饰配色约束。
    用于「本层只出主体（卡片/手），装饰另有专门的 decor_layer 步画」的前景——那条装饰约束
    与紧随其后的 `_KEEP_GREENSCREEN`「背景只保留纯绿、不要任何装饰」自相矛盾，会诱导模型
    在主体层里撒点缀，故这类前景应关掉。占位符仍照常填色（衣袖/贴纸的确定 hex 不受影响）。

    末尾自动追加 `_KEEP_GREENSCREEN`（纯绿 + 照抄截图）。
    """
    content = str(params.get("content", "")).strip()
    skip_decor = bool(params.get("skip_decor_constraint", False))
    theme = _find_theme(inputs)
    content = _fill_theme_placeholders(content, theme)
    parts: list[str] = []
    if content:
        parts.append(content)
    if theme is not None and not skip_decor:
        decor_line = _format_decor_constraint(theme)
        if decor_line:
            parts.append(decor_line)
    parts.append(_KEEP_GREENSCREEN)
    return "\n".join(parts)


def _semantic_foreground(ctx, inputs: Any, params: dict) -> str:
    """前景情景图绿幕层：允许卡片/物件，但禁止复制 UI 或重画设备。"""
    content = str(params.get("content", "")).strip()
    theme = _find_theme(inputs)
    content = _fill_theme_placeholders(content, theme)
    parts = [content] if content else []
    if theme is not None:
        decor_line = _format_decor_constraint(theme)
        if decor_line:
            parts.append(decor_line)
    parts.append(_KEEP_SEMANTIC_FOREGROUND)
    return "\n".join(parts)


# 装饰绿幕层（decor_layer / title_decor_layer）末尾统一追加的硬约束。
#
# 与 _KEEP_GREENSCREEN 的区别：那条给「前景主体（卡片/手）」用，含「照抄截图」一段；
# 这一层只画装饰（与标题），故反过来必须强调**不要重画主体**——参考图给的成图是用来判断
# 「哪里是空的」，模型若把手机/卡片也照画一遍，抠绿叠回后就会出现两套主体。
#
# 参考图即底图本身：overlay_foreground 在模板没给额外 refs 时把 base 当参考图喂 AI
# （见 overlay_foreground.py 的 `refs or [base]`），故模型看得到主体的确切位置，
# 不必靠文字猜留白在哪；但输出必须是绿幕层，合成仍由 PIL 做，背景像素级保留。
_KEEP_DECOR_GREENSCREEN = (
    "给你的参考图是**已经排好版的成图**，它只用来让你看清主体（手机、卡片、手、已有文字）"
    "占据了画面的哪些位置、哪些区域是空的——绝对不要照抄或重绘这张参考图的内容。"
    "你要输出的是一张**独立的装饰层**：整张画布是纯正的绿色（RGB 约 0,255,0）纯色底，"
    "只在其上绘制上述装饰元素（以及被明确要求写的文字），"
    "绿色底上不要有任何阴影、渐变、花纹或多余物体。"
    "不要画手机、手、卡片、App 界面截图或任何主体画面——它们已经在底图上了，重复画会造成重影。"
    "装饰与文字只放在参考图中空白的区域，不要压在主体上；"
    "元素之间彼此分离、留出绿色空隙，元素本身不要用绿色（避免抠图时被一起抠掉）。"
)

# 参考图当「标题版式示意图」时的绿幕约束（配 gen_layer 的「按示意图宽高图生图」链路）。
# 与 _KEEP_DECOR_GREENSCREEN 的语义**相反**：那条说「参考图是成图、别照抄别重画主体」，
# 这条说「参考图是版式示意图、照它的构图骨架重画标题」——因为两条链路喂给 AI 的参考图
# 本就不是一回事（overlay_foreground 把成图底图当 ref；gen_layer 把标题示意图当 ref），
# 故 ref 的「角色」不同、约束也必须分档（见 _REF_ROLE_GREENSCREEN）。
# 保命部分（标题以外纯绿 0,255,0、元素不用绿色）与 _KEEP_DECOR_GREENSCREEN 一致，仍写死在
# 此不外泄给 JSON——模板作者只需用 ref_role 选档，不必（也不该）自己抄这段绿幕话。
_KEEP_TITLE_SCHEMA_GREENSCREEN = (
    "给你的参考图是一张【标题版式示意图】：它示范了这个标题该怎么排布——各行文字的相对"
    "大小、位置，以及母题图标/虚线/装饰的摆法。请照这张示意图的**版式与构图骨架**来重新"
    "绘制标题：可按主题替换具体文案与配色，但保持它示范的行数、层级与相对位置关系。"
    "标题组要充满整张画布、只在四周留少量纯绿边距。"
    "画布上标题以外的所有区域必须是纯正的绿色（RGB 约 0,255,0）纯色底，不要有任何阴影、"
    "渐变、花纹或多余物体；文字与图标本身不要用绿色（避免抠图时被一起抠掉）。"
    "不要画手机、卡片、App 界面截图或任何标题以外的主体。"
)

# 参考图的「角色」→ 对应尾部绿幕约束。命名档而非裸布尔：语义自解释，且以后要加第三种
# 参照物（如「实拍照参考」）只需在此加一档、不必再叠布尔。默认档 "composed" = 现有行为。
_REF_ROLE_GREENSCREEN = {
    "composed": _KEEP_DECOR_GREENSCREEN,        # ref 是已排好版的成图（配 overlay_foreground）
    "schema": _KEEP_TITLE_SCHEMA_GREENSCREEN,   # ref 是标题版式示意图（配 gen_layer）
}

# 装饰绿幕层的排布指令缺省：只在参考图的留白处点缀，别压主体。
_DECOR_LAYER_DEFAULT_INSTRUCTION = (
    "在参考图中主体四周的留白处点缀少量与主题相关的小装饰（光点、飘浮小图形、母题小图标），"
    "疏密克制、不喧宾夺主，配色与气质与画面自然呼应。"
)


def _decor_layer(ctx, inputs: Any, params: dict) -> str:
    """只画装饰的绿幕层 prompt：排布指令 + 装饰维度主题约束 + 绿幕硬约束。不写任何文字。

    配 `overlay_foreground` 用（AI 出绿幕装饰层 → 抠绿 → PIL 叠回底图，背景像素级保留）。
    与 `decorate_only` 的关键区别：那条是给 `ai_image` 图生图用的，靠「保持背景不变」的
    口头约束求模型别改底图——实测四张里往往只有个别命中；这条根本不把底图交给 AI，
    背景不可能被改。主题约束同样只取装饰维度（不注入标题字色/字体，本层不写字）。

    instruction 里可写派生占位符（如 `{decoration_style}`/`{frame_style}`/`{photo_subject}`）；
    theme（inputs）用于就地填成具体品类描述——有值填入、空则移除占位符（AI 挂时不留字面量）。
    无占位符的旧 instruction 是恒等操作、零回归。
    """
    instruction = str(params.get("instruction", "")).strip() or _DECOR_LAYER_DEFAULT_INSTRUCTION
    theme = _find_theme(inputs)
    instruction = _fill_theme_placeholders(instruction, theme)
    parts: list[str] = [instruction, "这一层不要书写任何文字、标题或字母。"]
    if theme is not None and not bool(params.get("skip_theme_color_constraint", False)):
        decor_line = _format_decor_constraint(theme)
        if decor_line:
            parts.append(decor_line)
    parts.append(_KEEP_DECOR_GREENSCREEN)
    return "\n".join(parts)


def _title_decor_layer(ctx, inputs: Any, params: dict) -> str:
    """标题 + 装饰同层的绿幕层 prompt：slogan 文案 + 完整主题约束 + 绿幕硬约束。

    首图（hero）用：标题要艺术感，交给出图模型写而不走本地 PIL；它与装饰在**同一张**
    绿幕层上一次出完，抠绿后整层叠回底图——故标题、装饰都由 AI 画，而背景仍然一动不动。
    主题约束走 `_format_theme_constraint`（含标题字色/字体/字号锚点，四张一致口径）。

    `ref_role`（可选，默认 "composed"）：声明喂给 AI 的参考图扮演什么角色，决定尾部拼哪段
    绿幕约束（见 `_REF_ROLE_GREENSCREEN`）：
      - "composed"：ref 是【已排好版的成图】。配 overlay_foreground——底图 base 当 ref，
        约束是「别照抄/别重画主体，只在留白加装饰+标题」。card-fan hero_title 走这条。默认档。
      - "schema"：ref 是【标题版式示意图】（透明窄条）。配 gen_layer 的「按示意图宽高图生图」
        链路——出图画布=示意图宽高，约束是「照示意图版式重画标题、填满画布、其余纯绿」。
        arched-window 的 title0/title2 走这条。
    未知档当场点名报错。缺省不传时逐字保持 composed 行为（护既有模板不回归）。
    """
    # 文案优先级与 gen_title 对齐：显式 text > slogans[slogan_index] > 全局 slogan。
    # 显式给空 text 仍表示不写预设文案，供确实需要 AI 自拟文案的旧模板保留该能力。
    if "text" in params:
        text = str(params.get("text") or "").strip()
    else:
        index = params.get("slogan_index")
        slogans = getattr(ctx.shared, "slogans", ()) or ()
        if isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(slogans):
            text = str(slogans[index] or "").strip()
        else:
            text = str(ctx.shared.slogan or "").strip()
    instruction = str(params.get("instruction", "")).strip()
    title_location = str(params.get("title_location") or "顶部的留白区域").strip()
    # 字高：给了 params.title_size_frac 就按它拼字高句（宽画布单格标题 12% 偏大、需调小），
    # 否则用 hero 缺省的 _HERO_TITLE_SIZE_SPEC(12%)，保护 card-fan 单张 hero 不回归。
    size_spec = _hero_title_size_spec(params.get("title_size_frac"))
    theme = _find_theme(inputs)
    instruction = _fill_theme_placeholders(instruction, theme)
    parts: list[str] = []
    if text:
        parts.append(
            f"在参考图{title_location}写上这句标题文案：「{text}」，"
            "文字要完整清晰、不被裁切，也不要压到主体上。"
        )
    if instruction:
        parts.append(instruction)
    if theme is not None:
        theme_line = _format_theme_constraint(theme, size_spec=size_spec)
        if theme_line:
            parts.append(theme_line)
    role = str(params.get("ref_role", "composed"))
    if role not in _REF_ROLE_GREENSCREEN:
        raise ValueError(
            f"title_decor_layer 未知 ref_role={role!r}（可用：{sorted(_REF_ROLE_GREENSCREEN)}）"
        )
    parts.append(_REF_ROLE_GREENSCREEN[role])
    return "\n".join(parts)


# theme_photo 的缺省骨架（措辞迁自 gen_theme_photos._PHOTO_PROMPT，逐字保持一致，
# 保证「不给 instruction 时」产出与 gen_theme_photos 内部老 prompt 完全等价、零回归）。
_THEME_PHOTO_BASE = (
    "生成一张与这款 App 主题相符的真实感生活照片，用作宣传拼贴背景的一格素材。"
    "App 描述：{app_desc}。{vibe}"
    "要求：真实摄影质感、自然光线、居中主体、构图干净；"
    "画面中不得出现任何文字、水印、UI 界面、logo 或手机；单张独立成图，不要拼贴或分格。"
)


def _theme_photo(ctx, inputs: Any, params: dict) -> str:
    """主题照片 prompt：app_desc + vibe + 可选 params.instruction（可含 {photo_subject} 等
    派生占位符）。theme dict（inputs）用于填占位符。供 gen_theme_photos 主题模式吃。

    不给 instruction 时产物等价于 gen_theme_photos 内部 `_PHOTO_PROMPT`（措辞一致、零回归）。
    """
    app_desc = str(ctx.shared.app_desc or "").strip()
    theme = _find_theme(inputs)
    vibe = ""
    if isinstance(theme, dict):
        words = theme.get("vibe_words")
        if isinstance(words, (list, tuple)) and words:
            vibe = "整体氛围关键词：" + "、".join(str(w) for w in words) + "。"
    base = _THEME_PHOTO_BASE.format(app_desc=app_desc, vibe=vibe)
    parts = [base]
    instruction = str(params.get("instruction", "")).strip()
    if instruction:
        parts.append(instruction)
    content = "\n".join(parts)
    return _fill_theme_placeholders(content, theme)


_TEMPLATES = {
    "portrait_bg": _portrait_bg,
    "clean_bg": _clean_bg,
    "clash_bg": _clash_bg,
    "decorate": _decorate,
    "decorate_only": _decorate_only,
    "foreground": _foreground,
    "semantic_foreground": _semantic_foreground,
    "decor_layer": _decor_layer,
    "title_decor_layer": _title_decor_layer,
    "theme_photo": _theme_photo,
}
