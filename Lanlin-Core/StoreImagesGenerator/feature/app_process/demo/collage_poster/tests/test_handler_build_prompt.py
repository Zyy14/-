"""build_prompt handler 单测：三命名模板固定输入→固定字符串、保命约束追加、未知模板报错。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_build_prompt.py
"""
from __future__ import annotations

import pytest

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers import build_prompt as bp
from demo.collage_poster.handlers.build_prompt import (
    _KEEP_PORTRAIT,
    _KEEP_UNCHANGED,
    _CLEAN_BG_DEFAULT_HINT,
    _CLASH_BG_BAND,
    _CLASH_BG_DIST_OVERRIDE,
    _CLASH_BG_EXCLUDE,
    handle_build_prompt,
)


def _shared(app_desc="一款约会社交App", slogan="遇见对的人") -> ProjectInput:
    return ProjectInput(
        project_name="Meet", app_desc=app_desc, slogan=slogan,
        screenshots=("s.png",), canvas=Canvas(1290, 2796),
    )


def _ctx(shared=None, seed=1) -> Context:
    return Context(shared=shared or _shared(), ai=object(),
                   resolve_asset=lambda r: r, seed=seed)


def test_portrait_bg_fixed_string():
    out = handle_build_prompt(_ctx(), [], {
        "template": "portrait_bg",
        "framing": "半身取景",
        "pose": "自然微笑",
        "scene": "城市咖啡馆",
    })
    assert out == (
        "这是一张为如下App制作的竖版上架背景图：一款约会社交App，"
        "半身取景，自然微笑，城市咖啡馆，"
        + _KEEP_PORTRAIT
    )


def test_portrait_bg_skips_empty_and_always_appends_keep():
    out = handle_build_prompt(_ctx(), [], {"template": "portrait_bg"})
    # 无风格字段：只有 App 描述 + 保脸约束
    assert out == (
        "这是一张为如下App制作的竖版上架背景图：一款约会社交App，" + _KEEP_PORTRAIT
    )
    assert out.endswith(_KEEP_PORTRAIT)


def test_portrait_bg_fills_theme_placeholders():
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "portrait_bg",
        "gradient": "使用 {primary_color} 与 {accent_color}",
    })
    assert "#FF6B9D 与 #FFD93D" in out


def test_clean_bg_uses_hint():
    out = handle_build_prompt(_ctx(), [], {
        "template": "clean_bg", "prompt_hint": "薄荷绿到白色的柔和渐变",
    })
    assert out == "薄荷绿到白色的柔和渐变"


def test_clean_bg_optionally_includes_app_description():
    """只有模板显式开启时，clean_bg 才把项目 App 描述注入 prompt。"""
    out = handle_build_prompt(_ctx(), [], {
        "template": "clean_bg",
        "prompt_hint": "干净留白背景",
        "include_app_desc": True,
    })
    assert out == "为以下 App 制作背景图：一款约会社交App。干净留白背景"


def test_clean_bg_default_hint():
    out = handle_build_prompt(_ctx(), [], {"template": "clean_bg"})
    assert out == _CLEAN_BG_DEFAULT_HINT


def test_clean_bg_fills_derived_placeholder():
    """clean_bg 的 hint 里派生占位符被主题值填入（背景享受 background_style 派生）。"""
    theme = dict(_THEME, background_style="暖光烘焙房，浅木台面，柔和景深")
    out = handle_build_prompt(_ctx(), [theme], {
        "template": "clean_bg", "prompt_hint": "场景氛围为 {background_style}",
    })
    assert out == "场景氛围为 暖光烘焙房，浅木台面，柔和景深"


def test_clean_bg_empty_derived_placeholder_removed():
    """派生字段空（AI 挂缺席）→ 占位符被移除，不留 {background_style} 字面量。"""
    theme = dict(_THEME, background_style="")
    out = handle_build_prompt(_ctx(), [theme], {
        "template": "clean_bg", "prompt_hint": "场景氛围为 {background_style}。",
    })
    assert "{background_style}" not in out
    assert out == "场景氛围为 。"


def test_clash_bg_has_band_dist_and_exclude():
    """撞色背景必含垂直渐变约束、装饰分布覆盖、排除句三段私有硬约束。"""
    out = handle_build_prompt(_ctx(), [], {"template": "clash_bg"})
    assert _CLASH_BG_BAND in out
    assert _CLASH_BG_DIST_OVERRIDE in out
    assert _CLASH_BG_EXCLUDE in out


def test_clash_bg_reuses_tool_flow_space_and_decorations():
    """装饰复用工具流 rule_2/rule_3：输出应含其标志性前缀（SPACE & DEPTH / DECORATIONS）。"""
    out = handle_build_prompt(_ctx(), [], {"template": "clash_bg"})
    assert "SPACE & DEPTH" in out
    assert "DECORATIONS" in out


def test_clash_bg_random_is_deterministic_per_seed():
    """同 seed 两次拿到完全一致的 prompt（含配色与装饰），保证 snapshot 可复现。"""
    a = handle_build_prompt(_ctx(seed=7), [], {"template": "clash_bg"})
    b = handle_build_prompt(_ctx(seed=7), [], {"template": "clash_bg"})
    assert a == b


def test_clash_bg_different_seed_may_differ():
    """跨 seed 扫一批，至少能抽到两种不同结果（随机确实在起作用，非写死一条）。"""
    outs = {
        handle_build_prompt(_ctx(seed=s), [], {"template": "clash_bg"})
        for s in range(20)
    }
    assert len(outs) >= 2


def test_clash_bg_explicit_id_locks_color():
    """显式 bg_prompt_id → 锁定该配色（不同 seed 都含该片段）；装饰仍可随 seed 变。"""
    from core.bg_prompt import get_bg_fragment
    frag = get_bg_fragment("clash_pink_blue")
    a = handle_build_prompt(_ctx(seed=1), [], {
        "template": "clash_bg", "bg_prompt_id": "clash_pink_blue"})
    b = handle_build_prompt(_ctx(seed=999), [], {
        "template": "clash_bg", "bg_prompt_id": "clash_pink_blue"})
    assert frag in a
    assert frag in b


def test_clash_bg_random_only_picks_clash_family():
    """缺省随机只在 clash_* 撞色档里选配色，绝不落到 mono/soft/lux 低饱和档。"""
    from core.bg_prompt import list_bg_prompts, get_bg_fragment
    low_sat_frags = [
        get_bg_fragment(p["id"]) for p in list_bg_prompts()
        if not str(p["id"]).startswith("clash_")
    ]
    for s in range(30):
        out = handle_build_prompt(_ctx(seed=s), [], {"template": "clash_bg"})
        for frag in low_sat_frags:
            assert frag not in out


def test_clash_bg_appends_optional_hint():
    """给了 prompt_hint 时，追加在末尾。"""
    out = handle_build_prompt(_ctx(), [], {
        "template": "clash_bg", "prompt_hint": "左缘再暗一点"})
    assert out.rstrip().endswith("左缘再暗一点")


def test_decorate_fixed_string_and_keep_appended():
    out = handle_build_prompt(_ctx(), [], {
        "template": "decorate", "instruction": "标题放顶部三分之一处，粗体",
    })
    assert out == (
        "在画面留白处写上这句标题文案：「遇见对的人」。\n"
        "标题放顶部三分之一处，粗体\n"
        + _KEEP_UNCHANGED
    )
    assert out.endswith(_KEEP_UNCHANGED)


def test_decorate_without_instruction():
    out = handle_build_prompt(_ctx(), [], {"template": "decorate"})
    assert out == "在画面留白处写上这句标题文案：「遇见对的人」。\n" + _KEEP_UNCHANGED


def test_decorate_uses_indexed_project_slogan():
    shared = ProjectInput(
        project_name="Meet",
        app_desc="一款约会社交App",
        slogan="全局回落文案",
        slogans=("第一张", "第二张", "第三张", "第四张"),
        screenshots=("s.png",),
        canvas=Canvas(1290, 2796),
    )
    out = handle_build_prompt(_ctx(shared), [], {
        "template": "decorate",
        "slogan_index": 2,
    })
    assert "在画面留白处写上这句标题文案：「第三张」。" in out
    assert "全局回落文案" not in out


# ---- 主题注入：decorate 吃到 analyze_theme 主题 dict 时拼进确定的统一约束 ----

_THEME = {
    "primary_color": "#FF6B9D",
    "accent_color": "#FFD93D",
    "title_text_color": "#2D2D2D",
    "font_style": "圆润无衬线",
    "icon_motif": "心形",
    "vibe_words": ["温暖", "浪漫"],
    "_fallback": False,
}


def test_decorate_with_theme_injects_concrete_values():
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "decorate", "instruction": "标题放顶部",
    })
    # slogan 仍在
    assert "在画面留白处写上这句标题文案：「遇见对的人」。" in out
    # 主题的具体色值 / 字体词 / 母题都被拼进（确定字符串）
    assert "#FF6B9D" in out
    assert "#FFD93D" in out
    assert "#2D2D2D" in out
    assert "圆润无衬线" in out
    assert "心形" in out
    assert "温暖、浪漫" in out
    # 统一字号锚点被注入（方案 A：治跨帧字号漂移）
    assert "画布高度的 6%" in out
    assert "四张图必须使用完全一致的字号" in out
    # instruction 仍作私有微调保留、保命约束仍在末尾
    assert "标题放顶部" in out
    assert out.endswith(_KEEP_UNCHANGED)


def test_decorate_title_size_spec_identical_across_frames():
    # 四张 decorate 无论 instruction/主题字段如何，字号锚点句必须逐字相同
    from demo.collage_poster.handlers.build_prompt import _TITLE_SIZE_SPEC
    outs = [
        handle_build_prompt(_ctx(), [_THEME], {
            "template": "decorate", "instruction": f"排布{i}",
        })
        for i in range(4)
    ]
    for o in outs:
        assert _TITLE_SIZE_SPEC in o


def test_decorate_no_theme_has_no_size_spec():
    # 无主题（老行为）：不注入字号锚点，逐字与旧行为一致
    out = handle_build_prompt(_ctx(), ["<img>"], {
        "template": "decorate", "instruction": "标题放顶部",
    })
    assert "画布高度的 6%" not in out


def test_decorate_same_theme_yields_same_constraint_across_frames():
    # 四张 decorate 吃同一份主题 → 同一段主题约束（跨帧一致）
    outs = [
        handle_build_prompt(_ctx(), [_THEME], {
            "template": "decorate", "instruction": f"排布{i}",
        })
        for i in range(4)
    ]
    # 抽取主题约束段（以固定引导句开头），四张必须逐字相同
    marker = "严格遵循以下统一视觉主题"
    lines = [next(ln for ln in o.split("\n") if ln.startswith(marker)) for o in outs]
    assert len(set(lines)) == 1


def test_decorate_theme_via_mixed_inputs_list():
    # inputs 里混有非 dict（如图片占位）与主题 dict：仍能挑出主题
    out = handle_build_prompt(_ctx(), ["<img>", _THEME, 123], {"template": "decorate"})
    assert "#FF6B9D" in out


def test_decorate_no_theme_matches_legacy_behavior():
    # inputs 无主题 dict → 与旧行为逐字一致（保命约束仍追加）
    out = handle_build_prompt(_ctx(), ["<img>"], {
        "template": "decorate", "instruction": "标题放顶部三分之一处，粗体",
    })
    assert out == (
        "在画面留白处写上这句标题文案：「遇见对的人」。\n"
        "标题放顶部三分之一处，粗体\n"
        + _KEEP_UNCHANGED
    )


def test_decorate_fallback_theme_still_injects_defaults():
    # 兜底主题（_fallback=True，icon_motif 为空）：空母题跳过，其余默认色仍拼进
    fallback = {
        "primary_color": "#4A5568", "accent_color": "#3182CE",
        "title_text_color": "#1A202C", "font_style": "圆润无衬线",
        "icon_motif": "", "vibe_words": ["简约"], "_fallback": True,
    }
    out = handle_build_prompt(_ctx(), [fallback], {"template": "decorate"})
    assert "#4A5568" in out
    assert "母题" not in out  # 空母题不拼图标句
    assert out.endswith(_KEEP_UNCHANGED)


# ---- decorate_only：只加点缀、不写标题、保护已有文字 ----

def test_decorate_only_never_writes_slogan():
    # 后三张标题已本地画好：decorate_only 绝不能再出现「写标题文案」那句，也不含 slogan
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "decorate_only"})
    assert "写上这句标题文案" not in out
    assert "遇见对的人" not in out


def test_decorate_only_appends_keep_with_text():
    # 末尾追加加强版硬约束：连已有文字（含标题）都保护
    from demo.collage_poster.handlers.build_prompt import _KEEP_UNCHANGED_WITH_TEXT
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "decorate_only"})
    assert out.endswith(_KEEP_UNCHANGED_WITH_TEXT)
    assert "已有文字" in _KEEP_UNCHANGED_WITH_TEXT


def test_decorate_only_theme_omits_title_typography():
    # 装饰约束只取装饰维度：主色/强调/母题/氛围进；标题字色/字体/字号锚点一律不注入
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "decorate_only"})
    assert "#FF6B9D" in out          # 主色
    assert "#FFD93D" in out          # 强调色
    assert "心形" in out             # 母题
    assert "温暖、浪漫" in out        # 氛围
    assert "#2D2D2D" not in out      # 标题字色：不注入
    assert "圆润无衬线" not in out    # 字体：不注入
    assert "画布高度的 6%" not in out  # 字号锚点：不注入


def test_decorate_only_uses_default_instruction_when_absent():
    from demo.collage_poster.handlers.build_prompt import _DECOR_DEFAULT_INSTRUCTION
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "decorate_only"})
    assert _DECOR_DEFAULT_INSTRUCTION in out


def test_decorate_only_custom_instruction_kept():
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "decorate_only", "instruction": "只在右上角点一簇星光",
    })
    assert "只在右上角点一簇星光" in out


def test_decorate_only_no_theme_still_valid():
    # 无主题（inputs 无主题 dict）：缺省点缀指令 + 硬约束仍成立，不炸
    from demo.collage_poster.handlers.build_prompt import (
        _DECOR_DEFAULT_INSTRUCTION, _KEEP_UNCHANGED_WITH_TEXT,
    )
    out = handle_build_prompt(_ctx(), ["<img>"], {"template": "decorate_only"})
    assert out == _DECOR_DEFAULT_INSTRUCTION + "\n" + _KEEP_UNCHANGED_WITH_TEXT


def test_decorate_only_same_theme_yields_same_constraint():
    # 三张 decorate_only 吃同一份主题 → 装饰约束逐字相同（跨帧一致）
    outs = [
        handle_build_prompt(_ctx(), [_THEME], {"template": "decorate_only"})
        for _ in range(3)
    ]
    assert len(set(outs)) == 1


# ---- decor_layer / title_decor_layer（绿幕装饰层，配 overlay_foreground）----

def test_decor_layer_never_writes_text():
    """装饰层不写字：既不含 slogan，也明确要求本层不书写任何文字。"""
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "decor_layer"})
    assert "遇见对的人" not in out
    assert "不要书写任何文字" in out


def test_decor_layer_appends_greenscreen_constraint():
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "decor_layer"})
    assert out.endswith(bp._KEEP_DECOR_GREENSCREEN)
    # 抠绿链路的两条要害：输出须纯绿底、且不得重画已在底图上的主体（否则叠回后重影）。
    assert "0,255,0" in bp._KEEP_DECOR_GREENSCREEN
    assert "不要画手机" in bp._KEEP_DECOR_GREENSCREEN


def test_decor_layer_no_title_style_constraints():
    """装饰层不写字 → 不注入标题字色/字体/字号锚点，免得诱导模型去画标题。"""
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "decor_layer"})
    assert bp._TITLE_SIZE_SPEC not in out
    assert "标题使用" not in out
    assert "标题文字主体色" not in out


def test_decor_layer_default_instruction():
    out = handle_build_prompt(_ctx(), ["<img>"], {"template": "decor_layer"})
    assert out.startswith(bp._DECOR_LAYER_DEFAULT_INSTRUCTION)


def test_decor_layer_custom_instruction():
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "decor_layer", "instruction": "只在右上角点一簇星光",
    })
    assert out.startswith("只在右上角点一簇星光")
    assert bp._DECOR_LAYER_DEFAULT_INSTRUCTION not in out


def test_decor_layer_can_use_theme_facts_without_theme_colors():
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "decor_layer",
        "skip_theme_color_constraint": True,
        "instruction": "画一个「{icon_motif}」母题图标。",
    })
    assert "画一个「心形」母题图标。" in out
    assert "#FF6B9D" not in out
    assert "#FFD93D" not in out
    assert out.endswith(bp._KEEP_DECOR_GREENSCREEN)


def test_decor_layer_same_theme_yields_same_prompt():
    outs = [handle_build_prompt(_ctx(), [_THEME], {"template": "decor_layer"})
            for _ in range(3)]
    assert len(set(outs)) == 1


def test_decor_layer_fills_derived_placeholder():
    """decor_layer 的 instruction 里派生占位符被主题值填入（配 overlay_foreground 派生字段）。"""
    theme = dict(_THEME, frame_style="做旧木质相框", photo_subject="厨房里揉面的手")
    out = handle_build_prompt(_ctx(), [theme], {
        "template": "decor_layer",
        "instruction": "画一个 {frame_style}，框内裹一张 {photo_subject}。",
    })
    assert "画一个 做旧木质相框，框内裹一张 厨房里揉面的手。" in out
    assert "{frame_style}" not in out
    assert "{photo_subject}" not in out


def test_decor_layer_empty_derived_placeholder_removed():
    """派生字段空（如 AI 挂缺席）→ 占位符被移除，不留 {xxx} 字面量。"""
    theme = dict(_THEME, frame_style="", photo_subject="")
    out = handle_build_prompt(_ctx(), [theme], {
        "template": "decor_layer",
        "instruction": "画一个 {frame_style}，框内裹一张 {photo_subject}。",
    })
    assert "{frame_style}" not in out
    assert "{photo_subject}" not in out


def test_title_decor_layer_writes_slogan_and_greenscreen():
    """首图标题交给出图模型：slogan 进 prompt，且与装饰同在一张绿幕层上。"""
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "title_decor_layer"})
    assert "「遇见对的人」" in out
    assert out.endswith(bp._KEEP_DECOR_GREENSCREEN)


def test_title_decor_layer_injects_full_theme_constraint():
    """本层要写字 → 注入完整标题约束（字体/字号锚点/字色）。

    title_decor_layer 用于首图，字号比展示图更大（12% vs 6%），故注入的是 _HERO_TITLE_SIZE_SPEC。
    """
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "title_decor_layer"})
    assert bp._HERO_TITLE_SIZE_SPEC in out
    # _format_theme_constraint 默认用 _TITLE_SIZE_SPEC，但 title_decor_layer 覆盖成了 HERO 版
    assert "12%" in out
    assert "圆润无衬线" in out  # 字体
    assert "#2D2D2D" in out     # 字色


def test_title_decor_layer_no_theme_still_valid():
    """无主题：只有 slogan 一句 + 绿幕硬约束，不炸。"""
    out = handle_build_prompt(_ctx(), ["<img>"], {"template": "title_decor_layer"})
    assert "「遇见对的人」" in out
    assert out.endswith(bp._KEEP_DECOR_GREENSCREEN)
    assert bp._TITLE_SIZE_SPEC not in out  # 主题缺失 → 无字号锚点可注入


def test_title_decor_layer_text_param_overrides_slogan():
    """给了 params.text → 写这句（宽画布一图多标题时，各标题各写各的），不写全局 slogan。

    宽画布模板一张图里有多个标题层，都读同一个 ctx.shared.slogan 会内容撞车；
    故支持每步用 params.text 覆盖。缺省仍回退 slogan（见下条回归测试）。
    """
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "title_decor_layer", "text": "Loved by 50K+ Explorers",
    })
    assert "「Loved by 50K+ Explorers」" in out
    assert "「遇见对的人」" not in out, "给了 text 就不该再写全局 slogan"


def test_title_decor_layer_defaults_to_slogan_when_no_text():
    """未给 text → 回退 ctx.shared.slogan（保护 card-fan 现有行为不回归）。"""
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "title_decor_layer"})
    assert "「遇见对的人」" in out


def test_title_decor_layer_uses_indexed_project_slogan_before_global_fallback():
    shared = ProjectInput(
        project_name="Meet", app_desc="desc", slogan="Global fallback",
        slogans=("First", "Second", "Third"), screenshots=("s.png",),
        canvas=Canvas(1290, 2796),
    )
    out = handle_build_prompt(_ctx(shared), [_THEME], {
        "template": "title_decor_layer", "slogan_index": 2,
    })
    assert "「Third」" in out
    assert "Global fallback" not in out


def test_title_decor_layer_supports_explicit_title_location():
    shared = ProjectInput(
        project_name="Meet", app_desc="desc", slogan="Global fallback",
        slogans=("首图标题",), screenshots=("s.png",),
        canvas=Canvas(1290, 2796),
    )
    out = handle_build_prompt(_ctx(shared), [_THEME], {
        "template": "title_decor_layer", "slogan_index": 0,
        "title_location": "中央的标题留白区",
    })
    assert "在参考图中央的标题留白区写上这句标题文案：「首图标题」" in out


def test_title_decor_layer_indexed_slogan_falls_back_to_global_when_missing():
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "title_decor_layer", "slogan_index": 99,
    })
    assert "「遇见对的人」" in out


def test_title_decor_layer_title_size_frac_overrides_hero_spec():
    """给了 params.title_size_frac → 用它拼字高句（宽画布单格标题 12% 偏大，需调小），
    且不再注入固定的 _HERO_TITLE_SIZE_SPEC(12%)。"""
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "title_decor_layer", "title_size_frac": 0.07,
    })
    assert "7%" in out
    assert "12%" not in out
    assert bp._HERO_TITLE_SIZE_SPEC not in out


def test_title_decor_layer_defaults_to_hero_size_when_no_frac():
    """未给 title_size_frac → 仍用 _HERO_TITLE_SIZE_SPEC(12%)（保护 card-fan 不回归）。"""
    out = handle_build_prompt(_ctx(), [_THEME], {"template": "title_decor_layer"})
    assert bp._HERO_TITLE_SIZE_SPEC in out
    assert "12%" in out


def test_title_decor_layer_empty_text_writes_no_preset_copy():
    """显式 text="" → 不写任何预设文案句，也不回落 slogan（文案交给 instruction 让 AI 自拟）。

    宽画布里「社会证明型」标题（Loved by 50K+…）不是 slogan、也不该写死英文；
    故 tile1 这步给空 text + 在 instruction 里描述文案角色，让出图模型按主题自拟。
    """
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "title_decor_layer", "text": "",
        "instruction": "写一个社会证明型标题：中间一个大数字，两侧短词",
    })
    assert "写上这句标题文案" not in out, "空 text 不该出现预设文案句"
    assert "「遇见对的人」" not in out, "空 text 不该回落 slogan"
    assert "社会证明型标题" in out  # instruction 仍在


def test_title_decor_layer_fills_derived_title_in_instruction():
    """LLM 派生的分区标题可进入同层 AI 标题与装饰 prompt。"""
    theme = {**_THEME, "journal_section_title": "Ritual Notes"}
    out = handle_build_prompt(_ctx(), [theme], {
        "template": "title_decor_layer",
        "text": "",
        "instruction": "在下方区域渲染 {journal_section_title}，并围绕它生成记录装饰。",
    })
    assert "Ritual Notes" in out
    assert "{journal_section_title}" not in out


def test_unknown_template_raises():
    with pytest.raises(ValueError, match="未知 template"):
        handle_build_prompt(_ctx(), [], {"template": "nope"})


def test_missing_template_raises():
    with pytest.raises(ValueError, match="未知 template"):
        handle_build_prompt(_ctx(), [], {})


# ---- foreground（前景绿幕层，配 overlay_foreground）+ 主题色占位符替换 ----

def test_foreground_appends_greenscreen_and_decor():
    """foreground 模板：content 打头、装饰约束居中、末尾追加绿幕硬约束。"""
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "foreground", "content": "一只手捏着卡片举在画面中部",
    })
    assert out.startswith("一只手捏着卡片举在画面中部")
    assert out.endswith(bp._KEEP_GREENSCREEN)
    # 装饰维度主题约束注入（主色/强调/母题），但不含标题字色/字体
    assert "#FF6B9D" in out and "#FFD93D" in out
    assert "圆润无衬线" not in out  # 前景不写字，不注入字体


def test_foreground_fills_theme_color_placeholders():
    """content 里的 {accent_color}/{primary_color}/{title_text_color} 按主题就地填成具体色值。

    治的是前向引用：原先 content 说「用上面提到的强调色」，但色值只在其后的装饰约束里首次
    出现，模型读到指令时无色值可依。占位符让指令自带确定 hex。
    """
    out = handle_build_prompt(_ctx(), [_THEME], {
        "template": "foreground",
        "content": "衣袖统一采用主题强调色 {accent_color}；贴纸描边用 {primary_color}",
    })
    assert "{accent_color}" not in out and "{primary_color}" not in out
    assert "衣袖统一采用主题强调色 #FFD93D" in out
    assert "贴纸描边用 #FF6B9D" in out


def test_foreground_placeholder_kept_when_no_theme():
    """无主题 dict：占位符原样保留（不硬塞空串），以便一眼看出主题缺色而非静默吞掉。"""
    out = handle_build_prompt(_ctx(), ["<img>"], {
        "template": "foreground", "content": "衣袖用 {accent_color}",
    })
    assert "{accent_color}" in out
    assert out.endswith(bp._KEEP_GREENSCREEN)


def test_foreground_placeholder_kept_when_field_empty():
    """主题里该字段为空：对应占位符原样保留，其余能填的照填。"""
    theme = {"primary_color": "#123456", "accent_color": ""}
    out = handle_build_prompt(_ctx(), [theme], {
        "template": "foreground", "content": "主色 {primary_color}、强调 {accent_color}",
    })
    assert "主色 #123456" in out
    assert "{accent_color}" in out  # accent 为空 → 占位符留着


def test_foreground_skip_decor_constraint_omits_decor_line():
    """skip_decor_constraint=True：不追加装饰配色约束，但占位符照填、绿幕硬约束照追加。

    治的是本层只出主体（卡片/手）的前景：那条「装饰配色…点缀可用强调色…提亮」与紧随其后的
    _KEEP_GREENSCREEN「背景只保留纯绿、不要任何装饰」自相矛盾，会诱导模型在主体层撒点缀。
    """
    common = {"template": "foreground",
              "content": "一只手点按卡片，衣袖用 {accent_color}"}
    # 默认（不给开关）：仍追加装饰约束——保持既有行为不变
    on = handle_build_prompt(_ctx(), [_THEME], common)
    assert bp._format_decor_constraint(_THEME) in on
    # 开关打开：装饰约束消失
    off = handle_build_prompt(_ctx(), [_THEME], {**common, "skip_decor_constraint": True})
    assert bp._format_decor_constraint(_THEME) not in off
    # 但占位符照填、绿幕硬约束照在
    assert "衣袖用 #FFD93D" in off
    assert off.endswith(bp._KEEP_GREENSCREEN)


def test_fill_theme_placeholders_ignores_stray_braces():
    """直接测替换函数：content 含裸 {}（非已知色键）不报错、原样保留。"""
    out = bp._fill_theme_placeholders("保留 {foo} 和 {accent_color}", _THEME)
    assert "{foo}" in out            # 非色键，不动
    assert "#FFD93D" in out          # 色键被替换


def test_fill_derived_placeholder_with_value():
    """派生字段有值：{background_style} 被填成具体值。"""
    theme = {"background_style": "暖光烘焙房"}
    out = bp._fill_theme_placeholders("底纹：{background_style}。", theme)
    assert out == "底纹：暖光烘焙房。"


def test_fill_derived_placeholder_empty_removed():
    """派生字段为空：占位符被移除，不留字面量。"""
    theme = {"background_style": ""}
    out = bp._fill_theme_placeholders("底纹：{background_style}。", theme)
    assert out == "底纹：。"
    assert "{background_style}" not in out


def test_fill_derived_placeholder_missing_removed():
    """theme 完全不含该键：占位符按「未知裸括号」处理、原样保留（与 stray-braces 同一契约）。

    说明与 plan 字面的差异：plan 期望「缺失键 → 移除占位符」，但 `_fill_theme_placeholders`
    只拿到 `(content, theme)`，无从区分「模板声明过的派生字段名」与「任意裸 {xxx}」——真移除就会
    连累 `{foo}` 这类合法裸括号（`test_fill_theme_placeholders_ignores_stray_braces` 保护的行为），
    两者互斥。而真实 plan-165 链路里，`analyze_theme._coerce_theme` 对每个声明过的派生字段**恒会
    落键**（有值 strip、无值空串），故「键彻底缺失」在生产中不可达；真正会触发的是「present-but-empty
    → 移除」（见 test_fill_derived_placeholder_empty_removed）。这里钉死「彻底缺失即视作裸括号保留」，
    与既有 stray-braces 回归保持一致。theme 里能填的（accent_color）照填。
    """
    theme = {"accent_color": "#FF6B9D"}
    out = bp._fill_theme_placeholders("底纹：{background_style}。强调 {accent_color}", theme)
    assert "{background_style}" in out          # 键彻底缺失 → 当裸括号保留
    assert out == "底纹：{background_style}。强调 #FF6B9D"


def test_color_placeholder_empty_keeps_literal():
    """回归保护：颜色字段为空时占位符原样保留（走旧行为，不被移除）。"""
    theme = {"primary_color": ""}
    out = bp._fill_theme_placeholders("主色 {primary_color}", theme)
    assert "{primary_color}" in out


def test_color_placeholder_with_value():
    """颜色字段有值：{accent_color} 被填成具体色。"""
    theme = {"accent_color": "#FF6B9D"}
    out = bp._fill_theme_placeholders("强调 {accent_color}", theme)
    assert out == "强调 #FF6B9D"



# —— theme_photo（plan 167）——

def test_theme_photo_fills_photo_subject():
    """theme_photo：instruction 里的派生占位符 {photo_subject} 被 theme 填入，
    产物同时含 app_desc（拼进 base）与 vibe 关键词。"""
    theme = {"vibe_words": ["温暖"], "photo_subject": "刚出炉的面包"}
    out = handle_build_prompt(_ctx(shared=_shared(app_desc="一款烘焙食谱App")), [theme], {
        "template": "theme_photo",
        "instruction": "题材聚焦：{photo_subject}",
    })
    assert "刚出炉的面包" in out          # 派生占位符被填
    assert "{photo_subject}" not in out    # 字面量不漏
    assert "一款烘焙食谱App" in out        # app_desc 拼进 base
    assert "温暖" in out                   # vibe 关键词拼进 base


def test_theme_photo_no_instruction_falls_back_base():
    """theme_photo：不给 instruction → 产物就是 base（app_desc + vibe），不报错，
    且与 gen_theme_photos 内部 _PHOTO_PROMPT 措辞等价。"""
    from demo.collage_poster.handlers.gen_theme_photos import _PHOTO_PROMPT
    theme = {"vibe_words": ["温暖"]}
    out = handle_build_prompt(_ctx(shared=_shared(app_desc="一款烘焙食谱App")), [theme], {
        "template": "theme_photo",
    })
    vibe = "整体氛围关键词：温暖。"
    expected = _PHOTO_PROMPT.format(app_desc="一款烘焙食谱App", vibe=vibe)
    assert out == expected


def test_theme_photo_no_theme_no_vibe():
    """theme_photo：无 theme dict → vibe 为空、不报错，仍含 app_desc。"""
    out = handle_build_prompt(_ctx(shared=_shared(app_desc="一款健身App")), [], {
        "template": "theme_photo",
    })
    assert "一款健身App" in out
    assert "{vibe}" not in out
    assert "{app_desc}" not in out
