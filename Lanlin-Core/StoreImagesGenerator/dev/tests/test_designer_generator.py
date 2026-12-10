# tests/test_designer_generator.py
"""设计台 generate_store_image 单测（192 迁移）：不再自己发 httpx 请求 / 重试，
底层生成改走 core.ai_providers.fallback.generate_image_with_fallback，凭据轮换 /
重试 / moderation 短路都已在 provider 层（180/182）覆盖。这里只 mock 该统一入口，
验证 ref_images 拼装、target_wh、prefer，以及 AIClientError → RuntimeError 的映射。"""
from __future__ import annotations

import io

import pytest
from PIL import Image

import core.designer.generator as gen
from core.ai_providers.errors import AIClientError, AIGenerationError, ModerationBlocked


def _ref_image():
    return Image.new("RGBA", (32, 32), (200, 150, 150, 255))


def _png_bytes(size=(8, 8), color=(10, 20, 30, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_generate_store_image_calls_fallback_with_target_wh_and_prefer_openai(monkeypatch):
    captured = {}

    def fake_fallback(prompt, target_wh, *, ref_images=None, prefer=None, **_k):
        captured["prompt"] = prompt
        captured["target_wh"] = target_wh
        captured["ref_images"] = ref_images
        captured["prefer"] = prefer
        return [_png_bytes()]

    monkeypatch.setattr("core.ai_providers.fallback.generate_image_with_fallback", fake_fallback)

    img = gen.generate_store_image(reference_image=_ref_image(), prompt="PROMPT")

    assert isinstance(img, Image.Image)
    assert captured["prompt"] == "PROMPT"
    assert captured["target_wh"] == (1290, 2796)
    assert captured["prefer"] == "openai"
    assert len(captured["ref_images"]) == 1
    assert captured["ref_images"][0] is not None


def test_generate_store_image_includes_optional_refs_in_order(monkeypatch):
    captured = {}

    def fake_fallback(prompt, target_wh, *, ref_images=None, prefer=None, **_k):
        captured["ref_images"] = ref_images
        return [_png_bytes()]

    monkeypatch.setattr("core.ai_providers.fallback.generate_image_with_fallback", fake_fallback)

    ref = _ref_image()
    shot = Image.new("RGBA", (10, 10), (1, 1, 1, 255))
    model = Image.new("RGBA", (10, 10), (2, 2, 2, 255))
    bg = Image.new("RGBA", (10, 10), (3, 3, 3, 255))

    gen.generate_store_image(
        reference_image=ref, prompt="PROMPT",
        screenshot=shot, model_image=model, bg_image=bg,
    )

    assert captured["ref_images"] == [ref, shot, model, bg]


def test_generate_store_image_wraps_ai_client_error_as_runtime_error(monkeypatch):
    def _boom(*a, **k):
        raise AIGenerationError("未配置任何中转站凭据")

    monkeypatch.setattr("core.ai_providers.fallback.generate_image_with_fallback", _boom)

    with pytest.raises(RuntimeError, match="未配置任何中转站凭据"):
        gen.generate_store_image(reference_image=_ref_image(), prompt="PROMPT")


def test_generate_store_image_wraps_moderation_blocked_as_runtime_error(monkeypatch):
    def _boom(*a, **k):
        raise ModerationBlocked("内容审核未通过")

    monkeypatch.setattr("core.ai_providers.fallback.generate_image_with_fallback", _boom)

    with pytest.raises(RuntimeError):
        gen.generate_store_image(reference_image=_ref_image(), prompt="PROMPT")


def test_generate_store_image_does_not_swallow_other_exceptions(monkeypatch):
    def _boom(*a, **k):
        raise ValueError("不是 AIClientError，不应被吞掉/改写")

    monkeypatch.setattr("core.ai_providers.fallback.generate_image_with_fallback", _boom)

    with pytest.raises(ValueError):
        gen.generate_store_image(reference_image=_ref_image(), prompt="PROMPT")


def test_ai_client_error_is_base_of_moderation_and_generation_errors():
    # 确认 generator.py 里 `except AIClientError` 的 catch 面确实覆盖两种子异常。
    assert issubclass(AIGenerationError, AIClientError)
    assert issubclass(ModerationBlocked, AIClientError)


def test_build_generation_prompt_forbids_keeping_reference_screen_ui():
    """has_screenshot 时必须明确要求替换参考图设备屏内 UI，不能只说「用截图当主视觉」。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        has_screenshot=True,
        screenshot_provided=True,
    )
    lower = prompt.lower()
    assert "screenshot.png" in lower
    assert "replace" in lower
    assert "reference" in lower


def test_build_generation_prompt_keeps_layout_but_does_not_copy_reference_background():
    """参考图只提供设备/人物的摆位。背景必须重画，不能把参考图的场景像素留住。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        bg_prompt="olive trail gradient with a compass icon",
    )
    lower = prompt.lower()
    assert "olive trail gradient with a compass icon" in lower
    assert "do not copy reference.png's background" in lower
    assert "pixel-for-pixel" not in lower


def test_build_generation_prompt_model_replacement_does_not_require_exact_pose_match():
    """模特替换：换人即可，不要求百分百复刻姿势/位置/尺寸。"""
    prompt = gen.build_generation_prompt(page_prompt="Left: model portrait.", has_model=True)
    lower = prompt.lower()
    assert "model.png" in lower
    assert "replace" in lower
    assert "not force an exact" in lower or "not a strict pose" in lower or "natural pose" in lower


def test_build_generation_prompt_includes_product_document_as_system_step():
    """产品文档是系统步骤：整图文案末尾带上原文，整图 Prompt 有字时也带。"""
    doc = (
        "Pawloy 是宠物护理工作台。\nKeywords\ndog,cat\n"
        "【协议链接】\nhttps://example.com/privacy"
    )
    plain = gen.build_generation_prompt(
        page_prompt="Create a 1290x2796 pink background and draw the headline TRACK EVERY DAY.",
        bg_prompt="warm cream pet-care background with paw motifs",
        product_doc=doc,
        slogan="Your Pet's Day",
        title_mode="separate",
        has_screenshot=False,
        screenshot_provided=True,
    )
    edited = gen.build_generation_prompt(
        page_prompt="unused",
        bg_prompt="unused background",
        ai_prompt="Keep the phone. Change the brand colors.",
        product_doc=doc,
        title_mode="separate",
    )
    assert "warm cream pet-care background" in plain
    assert "TRACK EVERY DAY" not in plain
    assert "Your Pet's Day" not in plain
    for prompt in (plain, edited):
        assert "Pawloy" in prompt
        assert "https://example.com/privacy" in prompt
        assert "## Product document" in prompt
        assert prompt.index("https://example.com/privacy") < prompt.lower().index(
            "do not generate any chinese characters"
        )
    assert "Keep the phone. Change the brand colors." in edited
    assert "unused background" not in edited


def test_build_generation_prompt_forbids_chinese_after_the_product_document():
    """产品文档常是中文，禁令必须写在它后面，否则模型会把中文画进图。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        product_doc="这是一个中文产品说明",
        has_screenshot=True,
        screenshot_provided=True,
    )
    lower = prompt.lower()
    assert "do not generate any chinese characters" in lower
    face_rule = "do not copy the faces, bodies, or clothing of the people in the reference image"
    assert face_rule in lower
    assert prompt.index("这是一个中文产品说明") < lower.index(face_rule)
    assert lower.rstrip().endswith(
        "do not place a torso, a full outfit, or a held object inside it."
    )


def test_build_generation_prompt_forbids_chinese_without_a_product_document():
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        has_screenshot=True,
        screenshot_provided=True,
    )
    assert "do not generate any chinese characters" in prompt.lower()


def test_build_generation_prompt_skips_empty_product_document():
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        product_doc="  ",
        has_screenshot=True,
    )
    assert "## Product document" not in prompt


def test_build_generation_prompt_includes_slogan_only_when_title_is_integrated():
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        slogan="Step by Paw",
        title_mode="ai_integrated",
        has_screenshot=True,
    )
    assert "Step by Paw" in prompt


def test_build_generation_prompt_layout_lock_can_drop_extra_reference_phones():
    """前景结构写明只留一台时，不得再要求按参考图保留全部手机框。"""
    lock = (
        "Exactly one smartphone: the large primary device. "
        "Omit the partially visible second phone cropped on the left of reference.png."
    )
    prompt = gen.build_generation_prompt(
        page_prompt=lock,
        bg_prompt="food journal gradient",
        layout_lock=lock,
        has_screenshot=True,
        screenshot_provided=True,
    )
    assert "Foreground structure to keep" in prompt
    assert "Omit the partially visible second phone" in prompt
    assert "Keep device frames and people in the same regions as reference.png." not in prompt
    assert "Keep the device frame, tilt, position and size as in reference.png." not in prompt
    assert "do not draw them" in prompt.lower() or "do not copy extra phones" in prompt.lower()

    plain = gen.build_generation_prompt(
        page_prompt=lock,
        bg_prompt="food journal gradient",
        has_screenshot=True,
        screenshot_provided=True,
    )
    assert "Keep device frames and people in the same regions as reference.png." in plain
    assert "Omit the partially visible second phone" not in plain


def test_build_generation_prompt_layout_lock_keeps_foreground_and_omits_it_by_default():
    """lock 打开时，前景结构原样进入出图 Prompt，并声明配色跟背景走、摆位覆盖参考图。"""
    locked = gen.build_generation_prompt(
        page_prompt="ONE STICKER ABOVE AND ONE BELOW",
        bg_prompt="gift purple gradient",
        layout_lock="ONE STICKER ABOVE AND ONE BELOW",
        has_screenshot=True,
        screenshot_provided=True,
    )
    assert "Foreground structure to keep" in locked
    assert "ONE STICKER ABOVE AND ONE BELOW" in locked
    assert "not background decorations to replace" in locked
    assert "do not add a phone bezel" in locked
    assert "gift purple gradient" in locked

    plain = gen.build_generation_prompt(
        page_prompt="ONE STICKER ABOVE AND ONE BELOW",
        bg_prompt="gift purple gradient",
    )
    assert "ONE STICKER ABOVE AND ONE BELOW" not in plain
    assert "Foreground structure to keep" not in plain


def test_build_generation_prompt_ai_prompt_states_what_stays_and_what_changes():
    """整图有 ai_prompt 时，出图文案用它确认不变项和变化项，不再送背景 Prompt。"""
    prompt = gen.build_generation_prompt(
        page_prompt="page layout that must stay out",
        bg_prompt="cream paper background only",
        ai_prompt="Keep the phone centered and the title area at the top. Change the background theme, title copy, outfit, decorations, and brand colors.",
        has_screenshot=True,
        screenshot_provided=True,
        layout_lock="page layout that must stay out",
    )
    assert "What stays and what changes" in prompt
    assert "Keep the phone centered and the title area at the top." in prompt
    assert "Change the background theme, title copy, outfit, decorations, and brand colors." in prompt
    assert "cream paper background only" not in prompt
    assert "page layout that must stay out" not in prompt


def test_build_generation_prompt_uses_materialized_bg_prompt_as_background_section():
    """bg_prompt（已被 materialize_background_prompt 具体化）要出现在背景方向段落里。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Layout skeleton text", bg_prompt="dumbbell, heart rate icon, green gradient",
    )
    lower = prompt.lower()
    assert "dumbbell, heart rate icon, green gradient" in prompt
    assert "background" in lower
    assert "shared background" not in lower
    assert "different color mood" not in lower


def test_materialize_background_prompt_returns_skeleton_when_no_product_doc():
    """product_doc 为空/空白直接短路返回原始骨架，不调 AI。"""
    out = gen.materialize_background_prompt("BG_SKELETON", "  ")
    assert out == "BG_SKELETON"


def test_materialize_background_prompt_calls_fallback_and_returns_bg_prompt(monkeypatch):
    captured = {}

    def fake_analyze(images, prompt, schema, *, prefer=None, **_k):
        captured["images"] = images
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["prefer"] = prefer
        return {"bg_prompt": "REWRITTEN_BG"}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    out = gen.materialize_background_prompt("BG_SKELETON", "一个健身 App")

    assert out == "REWRITTEN_BG"
    assert captured["images"] is None
    assert captured["prefer"] == "gemini"
    assert captured["schema"] == gen._BACKGROUND_MATERIALIZE_SCHEMA
    assert "BG_SKELETON" in captured["prompt"]


def test_materialize_background_prompt_injects_theme_colors_into_instruction(monkeypatch):
    captured = {}

    def fake_analyze(images, prompt, schema, *, prefer=None, **_k):
        captured["prompt"] = prompt
        return {"bg_prompt": "REWRITTEN_BG"}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    gen.materialize_background_prompt(
        "BG_SKELETON", "一个健身 App",
        theme_colors={"primary_color": "#112233", "accent_color": "#445566"},
    )

    assert "#112233" in captured["prompt"]
    assert "#445566" in captured["prompt"]


def test_materialize_background_prompt_falls_back_on_ai_client_error(monkeypatch):
    def _boom(*a, **k):
        raise AIGenerationError("未配置任何中转站凭据")

    monkeypatch.setattr(gen, "analyze_with_fallback", _boom)

    out = gen.materialize_background_prompt("BG_SKELETON", "一个健身 App")
    assert out == "BG_SKELETON"


def test_materialize_background_prompt_falls_back_when_bg_prompt_empty(monkeypatch):
    monkeypatch.setattr(gen, "analyze_with_fallback", lambda *a, **k: {"bg_prompt": "   "})

    out = gen.materialize_background_prompt("BG_SKELETON", "一个健身 App")
    assert out == "BG_SKELETON"


def test_extract_theme_colors_returns_parsed_hex_colors(monkeypatch):
    captured = {}

    def fake_analyze(images, prompt, schema, *, prefer=None, **_k):
        captured["images"] = images
        captured["schema"] = schema
        captured["prefer"] = prefer
        return {"primary_color": "#112233", "accent_color": "#445566"}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    shot = _ref_image()
    out = gen.extract_theme_colors(shot)

    assert out == {"primary_color": "#112233", "accent_color": "#445566"}
    assert captured["images"] is shot
    assert captured["prefer"] == "gemini"
    assert captured["schema"] == gen._THEME_COLOR_SCHEMA


def test_extract_theme_colors_falls_back_to_empty_dict_on_ai_error(monkeypatch):
    def _boom(*a, **k):
        raise AIGenerationError("未配置任何中转站凭据")

    monkeypatch.setattr(gen, "analyze_with_fallback", _boom)

    assert gen.extract_theme_colors(_ref_image()) == {}


def test_extract_theme_colors_falls_back_to_empty_dict_when_fields_missing(monkeypatch):
    monkeypatch.setattr(gen, "analyze_with_fallback", lambda *a, **k: {})

    assert gen.extract_theme_colors(_ref_image()) == {}


def test_pick_random_title_style_returns_one_of_valid_style_ids(monkeypatch):
    from core import title_gen

    monkeypatch.setattr(title_gen, "valid_style_ids", lambda: ["a", "b", "c"])

    out = gen.pick_random_title_style()
    assert out in ("a", "b", "c")


def test_pick_random_title_style_returns_none_when_no_styles_available(monkeypatch):
    from core import title_gen

    monkeypatch.setattr(title_gen, "valid_style_ids", lambda: [])

    assert gen.pick_random_title_style() is None


# ---------- generate_slogan（AI 生成标题文案，slogan_mode="ai"）----------

def test_generate_slogan_returns_empty_when_no_product_doc():
    """没有产品信息，AI 编不出贴合的文案，直接短路返回空串，不调 AI。"""
    assert gen.generate_slogan("Center: device frame.", "  ") == ""


def test_generate_slogan_calls_fallback_and_returns_text(monkeypatch):
    captured = {}

    def fake_analyze(images, prompt, schema, *, prefer=None, **_k):
        captured["images"] = images
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["prefer"] = prefer
        return {"slogan": "Track every outfit"}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    out = gen.generate_slogan("Center: device frame.", "一个穿搭记录 App")

    assert out == "Track every outfit"
    assert captured["images"] is None
    assert captured["prefer"] == "gemini"
    assert captured["schema"] == gen._SLOGAN_SCHEMA
    assert "Center: device frame." in captured["prompt"]
    assert "一个穿搭记录 App" in captured["prompt"]
    assert "English" in captured["prompt"]


def test_generate_slogan_falls_back_to_empty_on_ai_error(monkeypatch):
    def _boom(*a, **k):
        raise AIGenerationError("未配置任何中转站凭据")

    monkeypatch.setattr(gen, "analyze_with_fallback", _boom)

    assert gen.generate_slogan("skeleton", "一个健身 App") == ""


def test_generate_slogan_falls_back_to_empty_when_text_missing(monkeypatch):
    monkeypatch.setattr(gen, "analyze_with_fallback", lambda *a, **k: {"slogan": "   "})

    assert gen.generate_slogan("skeleton", "一个健身 App") == ""


def test_generate_slogan_single_line_drops_subtitle_and_avoids_used_lines(monkeypatch):
    captured = {}

    def fake_analyze(_images, prompt, _schema, *, prefer=None, **_k):
        captured["prompt"] = prompt
        return {"slogan": "Fresh line", "subtitle": "Extra"}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    out = gen.generate_slogan("skeleton", "一个记录 App", avoid=["Track"], single_line=True)

    assert out == "Fresh line"
    assert "Track" in captured["prompt"]
    assert "empty string" in captured["prompt"]


def test_generate_slogan_keeps_subtitle_when_single_line_is_not_requested(monkeypatch):
    monkeypatch.setattr(
        gen, "analyze_with_fallback",
        lambda *_a, **_k: {"slogan": "Fresh line", "subtitle": "Extra"},
    )

    assert gen.generate_slogan("skeleton", "一个记录 App") == "Fresh line\nExtra"


def test_generate_slogan_retries_once_then_drops_chinese(monkeypatch):
    """第一次返回中文会再要一次英文；第二次仍含中文则不用这句标题。"""
    prompts = []

    def fake_analyze(_images, prompt, _schema, *, prefer=None, **_k):
        prompts.append(prompt)
        if len(prompts) == 1:
            return {"slogan": "轻松记录每日穿搭"}
        return {"slogan": "仍然是中文"}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    assert gen.generate_slogan("skeleton", "一个穿搭 App") == ""
    assert len(prompts) == 2
    assert "English only" in prompts[1]


# ---------- generate_title_copy（AI 直出：按参考图层级写一组文案）----------

def test_generate_title_copy_returns_empty_when_no_product_doc(monkeypatch):
    """没有产品信息时不看参考图、不调 AI。"""
    def _boom(*_a, **_k):
        raise AssertionError("不应调用 AI")

    monkeypatch.setattr(gen, "analyze_with_fallback", _boom)

    assert gen.generate_title_copy(_ref_image(), "  ") == []


def test_generate_title_copy_reads_reference_and_keeps_known_blocks(monkeypatch):
    """看参考图，保留眉题、名称和至多两块主标题，丢掉屏内按钮和多余块。"""
    captured = {}

    def fake_analyze(images, prompt, schema, *, prefer=None, **_k):
        captured["images"] = images
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["prefer"] = prefer
        return {"blocks": [
            {"role": "cta", "text": "Download"},
            {"role": "eyebrow", "text": "Daily care"},
            {"role": "name", "text": "Pawloy"},
            {"role": "headline", "text": "Never\nMiss\na Paw"},
            {"role": "headline", "text": "One more line"},
            {"role": "headline", "text": "Third should drop"},
            {"role": "eyebrow", "text": "Second eyebrow drops"},
        ]}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    ref = _ref_image()
    out = gen.generate_title_copy(ref, "Pawloy 是宠物护理 App")

    assert captured["images"] is ref
    assert captured["prefer"] == "gemini"
    assert captured["schema"] == gen._TITLE_COPY_SCHEMA
    assert "Pawloy 是宠物护理 App" in captured["prompt"]
    assert out == [
        {"role": "eyebrow", "text": "Daily care"},
        {"role": "name", "text": "Pawloy"},
        {"role": "headline", "text": "Never\nMiss\na Paw"},
        {"role": "headline", "text": "One more line"},
    ]


def test_generate_title_copy_returns_empty_without_headline(monkeypatch):
    monkeypatch.setattr(
        gen, "analyze_with_fallback",
        lambda *_a, **_k: {"blocks": [{"role": "eyebrow", "text": "Only a kicker"}]},
    )

    assert gen.generate_title_copy(_ref_image(), "一个 App") == []


def test_generate_title_copy_retries_once_then_drops_chinese_headline(monkeypatch):
    """主标题两次都含中文，则整组不用。"""
    prompts = []

    def fake_analyze(_images, prompt, _schema, *, prefer=None, **_k):
        prompts.append(prompt)
        if len(prompts) == 1:
            return {"blocks": [{"role": "headline", "text": "轻松记录"}]}
        return {"blocks": [{"role": "headline", "text": "仍然是中文"}]}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    assert gen.generate_title_copy(_ref_image(), "一个穿搭 App") == []
    assert len(prompts) == 2
    assert "English only" in prompts[1]


def test_generate_title_copy_drops_cjk_name_keeps_english_headline(monkeypatch):
    """重写后名称仍是中文就丢掉名称，英文主标题留下。"""
    prompts = []

    def fake_analyze(_images, prompt, _schema, *, prefer=None, **_k):
        prompts.append(prompt)
        return {"blocks": [
            {"role": "name", "text": "爪迹"},
            {"role": "headline", "text": "Never miss a paw"},
        ]}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    assert gen.generate_title_copy(_ref_image(), "一个宠物 App") == [
        {"role": "headline", "text": "Never miss a paw"},
    ]
    assert len(prompts) == 2


def test_generate_title_copy_falls_back_to_empty_on_ai_error(monkeypatch):
    def _boom(*_a, **_k):
        raise AIGenerationError("未配置任何中转站凭据")

    monkeypatch.setattr(gen, "analyze_with_fallback", _boom)

    assert gen.generate_title_copy(_ref_image(), "一个健身 App") == []


def test_format_title_copy_labels_blocks_in_chinese():
    text = gen.format_title_copy([
        {"role": "eyebrow", "text": "Daily care"},
        {"role": "name", "text": "Pawloy"},
        {"role": "headline", "text": "Never\nMiss\na Paw"},
        {"role": "headline", "text": "Keep the rhythm"},
    ])
    assert text == (
        "眉题「Daily care」；名称「Pawloy」；"
        "主标题「Never / Miss / a Paw」；次标题「Keep the rhythm」"
    )


def test_build_generation_prompt_ai_integrated_renders_title_blocks():
    """AI 直出把整组文案交给出图模型，并要求换掉参考图上的原文。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        title_mode="ai_integrated",
        title_blocks=[
            {"role": "eyebrow", "text": "Daily care"},
            {"role": "name", "text": "Pawloy"},
            {"role": "headline", "text": "Never\nMiss\na Paw"},
        ],
        has_screenshot=False,
        screenshot_provided=False,
    )
    assert "Eyebrow: Daily care" in prompt
    assert "Name: Pawloy" in prompt
    assert "Headline:\nNever\nMiss\na Paw" in prompt
    lower = prompt.lower()
    assert "do not keep any original words" in lower
    assert "do not include any text" not in lower


def test_build_generation_prompt_manual_slogan_replaces_reference_words():
    """手填一句时，直出仍用这一句当主标题，并要求去掉参考图上其余原文。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        slogan="Step by Paw",
        title_mode="ai_integrated",
    )
    assert "Step by Paw" in prompt
    assert "do not keep any original words" in prompt.lower()
    assert "write a new title" not in prompt.lower()
    assert "composited later" not in prompt.lower()


def test_build_generation_prompt_ai_integrated_without_copy_writes_new_title():
    """AI 直出没有文案时，仍要求在原标题位置按产品文档写新标题，不要禁掉标题。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        title_mode="ai_integrated",
        product_doc="一个计时 App",
    )
    lower = prompt.lower()
    assert "composited later" not in lower
    assert "do not include any text" not in lower
    assert "write a new title for my app where the title sits in reference.png" in lower
    assert "use the product document for the wording" in lower
    assert "do not keep any original words from reference.png" in lower
    assert "一个计时 App" in prompt


def test_build_generation_prompt_separate_ignores_title_blocks():
    """单独合成不把标题文案画进底图。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Center: device frame.",
        title_mode="separate",
        title_blocks=[{"role": "headline", "text": "Secret Headline"}],
        slogan="Also secret",
    )
    assert "Secret Headline" not in prompt
    assert "Also secret" not in prompt
    assert "do not include any text" in prompt.lower()


# ---------- generate_title_image（reference_image → 仿照参考图生成，跳过本地风格库）----------

def test_generate_title_image_splits_style_main_words_into_subtitle(monkeypatch):
    from core import title_gen

    captured = {}

    def fake_bytes(*, title, sub="", **_k):
        captured["title"] = title
        captured["sub"] = sub
        return _png_bytes()

    monkeypatch.setattr(title_gen, "generate_title_bytes", fake_bytes)

    gen.generate_title_image("Save every green place", style_id="chat_bubble_gradient")

    assert captured["title"] == "Save every"
    assert captured["sub"] == "green place"


def test_generate_title_image_leaves_subtitle_empty_when_words_fit_the_headline(monkeypatch):
    from core import title_gen

    captured = {}

    def fake_bytes(*, title, sub="", **_k):
        captured["title"] = title
        captured["sub"] = sub
        return _png_bytes()

    monkeypatch.setattr(title_gen, "generate_title_bytes", fake_bytes)

    gen.generate_title_image("Hello there", style_id="chat_bubble_gradient")

    assert captured["title"] == "Hello there"
    assert captured["sub"] == ""


def test_generate_title_image_uses_reference_image_when_provided(monkeypatch):
    from core import title_gen

    captured = {}

    def fake_bytes(*, title, ref_image_override=None, **_k):
        captured["title"] = title
        captured["ref_image_override"] = ref_image_override
        return _png_bytes()

    monkeypatch.setattr(title_gen, "generate_title_bytes", fake_bytes)

    ref = _ref_image()
    out = gen.generate_title_image("Hello", style_id="warm_brush_banner", reference_image=ref)

    assert out is not None
    assert captured["title"] == "Hello"
    assert captured["ref_image_override"] is ref


def test_generate_title_image_returns_none_when_mimic_generation_fails(monkeypatch):
    from core import title_gen

    monkeypatch.setattr(title_gen, "generate_title_bytes", lambda **_k: None)

    assert gen.generate_title_image("Hello", reference_image=_ref_image()) is None


def test_generate_title_image_returns_none_when_mimic_generation_raises(monkeypatch):
    from core import title_gen

    def _boom(**_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(title_gen, "generate_title_bytes", _boom)

    assert gen.generate_title_image("Hello", reference_image=_ref_image()) is None


def test_generate_title_image_without_reference_still_uses_library(monkeypatch):
    """回归：reference_image 为 None 时行为不变，走本地风格库 style_id 路径。"""
    from core import title_gen

    captured = {}

    def fake_bytes(*, title, style_id=None, **_k):
        captured["style_id"] = style_id
        return _png_bytes()

    monkeypatch.setattr(title_gen, "generate_title_bytes", fake_bytes)

    gen.generate_title_image("Hello", style_id="warm_brush_banner")

    assert captured["style_id"] == "warm_brush_banner"


def test_build_generation_prompt_restyles_woman_to_product_theme():
    prompt = gen.build_generation_prompt(
        page_prompt="Left: person.",
        has_model=True,
        model_theme="athletic wear, sporty and energetic",
    )
    lower = prompt.lower()
    assert "athletic wear" in lower
    assert "woman" in lower
    assert "face" in lower


def test_build_generation_prompt_outer_model_can_be_male():
    prompt = gen.build_generation_prompt(
        page_prompt="Left: person.",
        has_model=True,
        model_gender="male",
    )
    lower = prompt.lower()
    assert "this man" in lower
    assert "his face" in lower
    assert "copy a woman" in lower
    assert "do not feminize a man" in lower
    assert "masculine presentation overrides" in lower


def test_build_generation_prompt_keeps_full_body_proportions():
    """全身比例只约束主要人物。女模特不附男性气质约束。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Person inside an oval.",
        has_model=True,
        model_gender="female",
    )
    lower = prompt.lower()
    assert "natural adult body proportions" in lower
    assert "do not squash, shorten, or compress the height" in lower
    assert "squeeze the main person into a shape" in lower
    assert "squeeze the person into a shape" not in lower
    assert "do not apply this proportion rule to small portraits" in lower
    assert "do not feminize a man" not in lower


def test_build_generation_prompt_gives_small_images_new_faces():
    """附带模特只换主要人物。小图各自画新脸，保持原裁切，不套这套衣服和动作。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Main person on the left. Circular headshots along the right.",
        has_model=True,
        model_theme="linen apron, arranging berries",
    )
    lower = prompt.lower()
    assert "replace the main person" in lower
    assert "replace the person in reference.png" not in lower
    assert "use only that face" not in lower
    assert "do not force an exact match of the main person's pose, crop or size" in lower
    assert (
        "this outfit, these props, and this activity do not enter small portraits, "
        "circular headshots, thumbnails, or photo cards."
    ) in lower
    assert "the attached model face applies only to the page's main person" in lower
    assert "full-body proportion rules apply only to this main person" in lower
    assert "each get a newly drawn face" in lower
    assert "do not repeat the attached model face" in lower
    assert "a face-filling crop stays a face" in lower
    assert "the face occupies most of the frame, with only a narrow sliver of shoulders" in lower
    assert "do not place a torso, a full outfit, or a held object inside it" in lower


def test_build_generation_prompt_multi_model_outfit_stays_on_main_people():
    """多名模特也只替换主要人物，产品造型不进入小图。"""
    prompt = gen.build_generation_prompt(
        page_prompt="Two people stand beside the phone.",
        has_model=True,
        model_genders=["female", "male"],
        model_theme="linen apron",
    )
    lower = prompt.lower()
    assert "main person of the same gender" in lower
    assert "extra main people keep the look from reference.png" in lower
    assert (
        "this outfit, these props, and this activity do not enter small portraits"
    ) in lower


def test_build_generation_prompt_male_rule_names_only_the_men():
    prompt = gen.build_generation_prompt(
        page_prompt="Two people stand beside the phone.",
        has_model=True,
        model_genders=["female", "male"],
    )
    lower = prompt.lower()
    assert "each man among the attached models" in lower
    assert "women among the models are not affected" in lower


def test_resolve_model_theme_asks_model_instead_of_keyword_rules(monkeypatch):
    """产品文档里的 vacation / application 等词不能短路成固定宠物造型。"""
    seen = {}

    def fake_analyze(_image, instruction, _schema, prefer="gemini"):
        seen["instruction"] = instruction
        seen["prefer"] = prefer
        return {"theme": "light travel clothes, holding a small backpack"}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    text = gen.resolve_model_theme(
        "Trippo is a vacation packing app. Planning should not feel complicated."
    )

    assert text == "light travel clothes, holding a small backpack"
    assert "Trippo" in seen["instruction"]
    assert seen["prefer"] == "gemini"


def test_materialize_background_prompt_keeps_one_page_skeleton(monkeypatch):
    """每一页只把自己的背景骨架交给具体化，不把别的页拼进同一段。"""
    calls = []

    def fake_analyze(_image, instruction, _schema, prefer="gemini"):
        calls.append(instruction)
        return {"bg_prompt": "this page only"}

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)

    text = gen.materialize_background_prompt(
        "full-canvas blue reflective water",
        "背包旅行规划",
        {"primary_color": "#112233"},
    )

    assert text == "this page only"
    assert len(calls) == 1
    assert "full-canvas blue reflective water" in calls[0]
    assert "literal setting" in calls[0].lower()
    assert "ONE shared background" not in calls[0]


def test_pick_model_image_reads_female_pool_only(tmp_path, monkeypatch):
    import core.model_pool as mp

    female = tmp_path / "female_models"
    male = tmp_path / "male_models"
    female.mkdir()
    male.mkdir()
    Image.new("RGBA", (4, 4), (9, 9, 9, 255)).save(female / "woman.png")
    Image.new("RGBA", (4, 4), (1, 1, 1, 255)).save(male / "man.png")

    seen = []
    real_list = mp.list_pool

    def wrapped(gender=None):
        seen.append(gender)
        return real_list(gender)

    monkeypatch.setattr(mp, "gender_dir", lambda g: tmp_path / f"{g}_models")
    monkeypatch.setattr(mp, "list_pool", wrapped)

    path = gen.pick_model_image()

    assert seen == ["female"]
    assert path.endswith("woman.png")


def test_pick_model_image_can_read_male_pool(tmp_path, monkeypatch):
    import core.model_pool as mp

    female = tmp_path / "female_models"
    male = tmp_path / "male_models"
    female.mkdir()
    male.mkdir()
    Image.new("RGBA", (4, 4), (9, 9, 9, 255)).save(female / "woman.png")
    Image.new("RGBA", (4, 4), (1, 1, 1, 255)).save(male / "man.png")

    seen = []
    real_list = mp.list_pool

    def wrapped(gender=None):
        seen.append(gender)
        return real_list(gender)

    monkeypatch.setattr(mp, "gender_dir", lambda g: tmp_path / f"{g}_models")
    monkeypatch.setattr(mp, "list_pool", wrapped)

    path = gen.pick_model_image(gender="male")

    assert seen == ["male"]
    assert path.endswith("man.png")


def test_pick_model_image_skips_blacklist(tmp_path, monkeypatch):
    """设计台抽模特要避开黑名单；池里还有别人时不能抽中被拉黑的那张。"""
    import core.model_pool as mp

    female = tmp_path / "female_models"
    female.mkdir()
    blocked = female / "blocked.png"
    ok = female / "ok.png"
    Image.new("RGBA", (4, 4), (1, 1, 1, 255)).save(blocked)
    Image.new("RGBA", (4, 4), (2, 2, 2, 255)).save(ok)
    monkeypatch.setattr(mp, "gender_dir", lambda g: tmp_path / f"{g}_models")
    monkeypatch.setattr(
        "core.model_blacklist.blacklisted_refs", lambda: {str(blocked)},
    )

    assert gen.pick_model_image() == str(ok)


def test_pick_model_image_skips_already_used_until_pool_runs_out(tmp_path, monkeypatch):
    """同一套里已用过的女模特不再抽；池子只剩她时才允许重复。"""
    import core.model_pool as mp

    female = tmp_path / "female_models"
    female.mkdir()
    Image.new("RGBA", (4, 4), (9, 9, 9, 255)).save(female / "a.png")
    Image.new("RGBA", (4, 4), (8, 8, 8, 255)).save(female / "b.png")
    monkeypatch.setattr(mp, "gender_dir", lambda g: tmp_path / f"{g}_models")

    first = gen.pick_model_image()
    second = gen.pick_model_image(exclude=[first])
    third = gen.pick_model_image(exclude=[first, second])

    assert {first, second} == {
        str(female / "a.png"),
        str(female / "b.png"),
    }
    assert third in {first, second}


def test_replace_screenshot_model_skips_when_no_female_model():
    shot = Image.new("RGBA", (40, 80), (10, 20, 30, 255))

    out = gen.replace_screenshot_model(shot, None, "健身 App")

    assert out is shot


def test_replace_screenshot_model_keeps_screenshot_when_no_real_photo(monkeypatch):
    shot = Image.new("RGBA", (100, 200), (10, 20, 30, 255))
    model = Image.new("RGBA", (20, 20), (255, 255, 255, 255))
    calls = []

    def fake_analyze(_images, _prompt, _schema, *, prefer=None, **_k):
        calls.append("analyze")
        return {"found": False, "bbox_norm": [], "scene": ""}

    def fake_gen(*_a, **_k):
        calls.append("gen")
        return [_png_bytes()]

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)
    monkeypatch.setattr("core.ai_providers.fallback.generate_image_with_fallback", fake_gen)

    out = gen.replace_screenshot_model(shot, model, "健身 App")

    assert calls == ["analyze"]
    assert out.getpixel((10, 10)) == (10, 20, 30, 255)
    assert out.info["screen_photo_debug"]["status"] == "no_qualifying_photo"


def test_replace_screenshot_model_pastes_female_photo_inside_box_only(monkeypatch):
    shot = Image.new("RGBA", (100, 200), (10, 20, 30, 255))
    model = Image.new("RGBA", (20, 20), (1, 2, 3, 255))

    def fake_analyze(_images, prompt, _schema, *, prefer=None, **_k):
        assert "real-world photograph" in prompt
        return {"found": True, "bbox_norm": [0.2, 0.25, 0.5, 0.4], "scene": "a sunny park"}

    def fake_gen(prompt, target_wh, *, ref_images=None, **_k):
        assert "female" in prompt.lower()
        assert "athletic wear" in prompt
        assert "sunny park" not in prompt
        assert ref_images and ref_images[0] is model
        assert _k.get("model") == "gemini-3.1-flash-image"
        assert _k.get("prefer") == "gemini"
        assert _k.get("fit") == "cover"
        return [_png_bytes(size=target_wh, color=(220, 30, 40, 255))]

    monkeypatch.setattr(gen, "analyze_with_fallback", fake_analyze)
    monkeypatch.setattr("core.ai_providers.fallback.generate_image_with_fallback", fake_gen)

    out = gen.replace_screenshot_model(
        shot, model, "健身 App", "athletic wear, sporty and energetic",
    )

    assert out.getpixel((5, 5)) == (10, 20, 30, 255)
    assert out.getpixel((45, 90))[:3] == (220, 30, 40)
    assert out.info["screen_photo_debug"]["status"] == "replaced"


def test_maybe_replace_screenshot_model_records_model_only_when_replaced(tmp_path, monkeypatch):
    female = tmp_path / "woman.png"
    Image.new("RGBA", (8, 8), (9, 9, 9, 255)).save(female)
    used: list[str] = []

    monkeypatch.setattr(gen, "pick_model_image", lambda exclude=None: str(female))

    def fake_replace(screenshot, model_image, app_desc="", model_theme=""):
        out = screenshot.copy()
        out.info["screen_photo_debug"] = {"status": "no_qualifying_photo"}
        return out

    monkeypatch.setattr(gen, "replace_screenshot_model", fake_replace)
    shot = Image.new("RGBA", (8, 8), (1, 2, 3, 255))

    gen.maybe_replace_screenshot_model(shot, used, "健身")

    assert used == []

    def fake_replaced(screenshot, model_image, app_desc="", model_theme=""):
        out = screenshot.copy()
        out.info["screen_photo_debug"] = {"status": "replaced"}
        return out

    monkeypatch.setattr(gen, "replace_screenshot_model", fake_replaced)
    gen.maybe_replace_screenshot_model(shot, used, "健身")

    assert used == [str(female)]


def test_build_generation_prompt_matches_multiple_models_by_gender():
    prompt = gen.build_generation_prompt(
        page_prompt="Two people stand beside the phone.",
        has_model=True,
        model_genders=["female", "male"],
    )
    lower = prompt.lower()
    assert "model-1.png" in lower
    assert "model-2.png" in lower
    assert "woman" in lower
    assert "man" in lower
    assert "same gender" in lower
    assert "do not add" in lower


def test_build_generation_prompt_one_model_keeps_model_png_name():
    prompt = gen.build_generation_prompt(page_prompt="Left: model portrait.", has_model=True)
    assert "model.png" in prompt.lower()
    assert "model-1.png" not in prompt.lower()


def test_build_generation_prompt_numbers_multiple_screenshots_left_to_right():
    prompt = gen.build_generation_prompt(
        page_prompt="Two phones side by side.",
        has_screenshot=True,
        screenshot_provided=True,
        screenshot_count=2,
    )
    lower = prompt.lower()
    assert "screenshot-1.png" in lower
    assert "screenshot-2.png" in lower
    assert "left to right" in lower
    assert "do not use extra screenshots" in lower
    assert "keep the remaining devices" in lower


def test_build_generation_prompt_one_screenshot_keeps_screenshot_png_name():
    prompt = gen.build_generation_prompt(
        page_prompt="One phone.",
        has_screenshot=True,
        screenshot_provided=True,
        screenshot_count=1,
    )
    lower = prompt.lower()
    assert "screenshot.png" in lower
    assert "screenshot-1.png" not in lower


def test_generate_title_image_passes_out_size(monkeypatch):
    seen = {}

    def fake_bytes(**kwargs):
        seen["out_size"] = kwargs.get("out_size")
        from PIL import Image
        import io
        buf = io.BytesIO()
        Image.new("RGBA", kwargs.get("out_size") or (8, 8), (1, 2, 3, 255)).save(buf, format="PNG")
        return buf.getvalue()

    monkeypatch.setattr("core.title_gen.generate_title_bytes", fake_bytes)
    image = gen.generate_title_image("Track\nDaily", style_id="clean", out_size=(645, 272))
    assert seen["out_size"] == (645, 272)
    assert image.size == (645, 272)


