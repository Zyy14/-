"""AI 艺术字标题生成单测：不调真 AI（fake client），验证主色反推、prompt 拼接、
抠图 + 归一到固定宽高、以及各条失败路径返回 None。"""

from __future__ import annotations

import io
import json

import pytest
from PIL import Image

from core import text_palette, title_gen


# ---------- 测试素材 ----------

def _png_bytes(color, size=(60, 60)) -> bytes:
    """纯色 PNG 字节（RGBA）。"""
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _green_artword_png_bytes() -> bytes:
    """绿底 + 中央深色「字块」的假生图返回：抠图后应只剩字块。"""
    img = Image.new("RGBA", (120, 40), (0, 177, 64, 255))  # #00B140
    for y in range(12, 28):
        for x in range(20, 100):
            img.putpixel((x, y), (30, 30, 40, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _pure_green_png_bytes() -> bytes:
    """纯绿底无内容：抠图后全透明，属硬失败。"""
    return _png_bytes((0, 177, 64, 255), size=(40, 40))


# ---------- derive_main_color ----------

def test_derive_main_color_pushes_away_from_background():
    # 背景采样成功 → 主色从背景出发但与背景拉开对比。
    bg = (40, 60, 210)
    main = title_gen.derive_main_color(_png_bytes(bg + (255,)))
    assert main != tuple(bg)
    assert (
        text_palette.contrast_ratio(main, bg)
        >= title_gen.DEFAULT_MAIN_MIN_CONTRAST
    )


def test_derive_main_color_respects_min_ratio_argument():
    # 阈值可调：更高的 min_ratio 应推得更开（对比不低于所给阈值）。
    bg = (240, 240, 245)
    low = title_gen.derive_main_color(_png_bytes(bg + (255,)), min_ratio=3.0)
    high = title_gen.derive_main_color(_png_bytes(bg + (255,)), min_ratio=9.0)
    assert text_palette.contrast_ratio(low, bg) >= 3.0
    assert text_palette.contrast_ratio(high, bg) >= 9.0
    # 阈值更高 → 对比更强（不会反而更弱）。
    assert (
        text_palette.contrast_ratio(high, bg)
        >= text_palette.contrast_ratio(low, bg)
    )


def test_derive_main_color_saturates_when_ratio_unreachable():
    # 阈值超出该背景可达的最大对比时，退到黑/白极端而不是抛异常。
    bg = (120, 160, 90)
    main = title_gen.derive_main_color(_png_bytes(bg + (255,)), min_ratio=21.0)
    assert main in ((0, 0, 0), (255, 255, 255))


def test_derive_main_color_falls_back_to_screenshot():
    # 背景不可用（None）→ 用截图主色兜底，并同样与截图色拉开对比。
    shot = (230, 40, 120)
    main = title_gen.derive_main_color(None, screenshot_bytes=_png_bytes(shot + (255,)))
    assert main != title_gen._NEUTRAL_MAIN
    assert (
        text_palette.contrast_ratio(main, shot)
        >= title_gen.DEFAULT_MAIN_MIN_CONTRAST
    )


def test_derive_main_color_falls_back_to_screenshot_when_bg_undecodable():
    # 背景字节损坏（采样回落中性兜底，视为失败）→ 走截图。
    shot = (250, 200, 40)
    main = title_gen.derive_main_color(
        b"not-an-image", screenshot_bytes=_png_bytes(shot + (255,)),
    )
    assert (
        text_palette.contrast_ratio(main, shot)
        >= title_gen.DEFAULT_MAIN_MIN_CONTRAST
    )


def test_derive_main_color_neutral_when_all_fail():
    # 背景 + 截图都不可用 → 中性主色，且绝不抛异常。
    assert title_gen.derive_main_color(None) == title_gen._NEUTRAL_MAIN
    assert title_gen.derive_main_color(b"", screenshot_bytes=b"") == (
        title_gen._NEUTRAL_MAIN
    )
    assert title_gen.derive_main_color(b"xx", screenshot_bytes=b"yy") == (
        title_gen._NEUTRAL_MAIN
    )


# ---------- build_title_prompt ----------

def _force_no_ref(monkeypatch):
    """把所有风格的 ref_image 清空，强制 build_title_prompt 走无参考图的 base 分支。

    参考图主导分支（base_ref）刻意不注入反推配色，故要测 base 模板的配色注入必须
    显式构造「无参考图」场景，而不是依赖某个恰好没配图的风格（现在全配了图）。
    """
    orig = title_gen.load_style_library()
    stripped = {sid: {**v, "ref_image": ""} for sid, v in orig.items()}
    monkeypatch.setattr(title_gen, "load_style_library", lambda: stripped)


def test_build_title_prompt_fills_all_slots(monkeypatch):
    _force_no_ref(monkeypatch)
    p = title_gen.build_title_prompt(
        "Find Your Match",
        "swipe to start",
        main_color=(20, 30, 200),
        stroke=(255, 255, 255),
        sub_color=(240, 200, 50),
        shadow=(0, 0, 0),
        style_id="chat_bubble_gradient",
    )
    # 文案与配色都进了 prompt（无参考图 → base 模板，注入反推配色）。
    assert "Find Your Match" in p
    assert "swipe to start" in p
    assert "#141EC8" in p          # main_color
    assert "#FFFFFF" in p          # stroke
    assert "#F0C832" in p          # sub_color
    assert "#000000" in p          # shadow
    # 风格片段进了 prompt，且没有未替换的槽位残留。
    assert "bubble letters" in p
    for slot in ("{title}", "{sub}", "{main_color}", "{stroke}",
                 "{sub_color}", "{shadow}", "{style}"):
        assert slot not in p
    # 绿底 + 英文可读约束在。
    assert "green" in p.lower()
    assert "english" in p.lower()


def test_build_title_prompt_with_ref_omits_dynamic_colors():
    # 参考图主导分支：走 base_ref，不注入运行时反推配色（避免覆盖参考图固有配色）。
    p = title_gen.build_title_prompt(
        "Meet Caht", "Ai Buddy",
        main_color=(20, 30, 200), stroke=(255, 255, 255),
        sub_color=(240, 200, 50), shadow=(0, 0, 0),
        style_id="chat_bubble_gradient",   # 配了参考图
    )
    assert "Meet Caht" in p and "Ai Buddy" in p
    # 反推配色不得出现，也没有 Colors: 段。
    assert "#141EC8" not in p and "#F0C832" not in p
    assert "Colors:" not in p
    # 参考图主导 + 绿底抠图约束仍在，无残留槽位。
    assert "reference image" in p.lower()
    assert "green" in p.lower()
    for slot in ("{title}", "{sub}", "{style}", "{main_color}"):
        assert slot not in p


def test_build_title_prompt_style_override_changes_fragment():
    a = title_gen.build_title_prompt("Hello", style_id="chat_bubble_gradient")
    b = title_gen.build_title_prompt("Hello", style_id="warm_brush_banner")
    assert a != b
    assert "brush-stroke banner" in b.lower()


def test_build_title_prompt_invalid_style_falls_back_to_default():
    p = title_gen.build_title_prompt("Hello", style_id="no-such-style")
    fallback = title_gen.build_title_prompt("Hello", style_id=title_gen.style_default())
    assert p == fallback
    assert "{style}" not in p


def test_build_title_prompt_missing_sub_and_shadow_leave_no_empty_slots(monkeypatch):
    # no_sub / no_shadow 兜底填槽是 base 模板（无参考图）的行为。
    _force_no_ref(monkeypatch)
    p = title_gen.build_title_prompt("Hello", main_color=(10, 10, 10))
    assert "{sub}" not in p and "{shadow}" not in p
    assert "no subtitle line at all" not in p.lower()
    assert "do not add a second line" in p.lower()
    assert "no drop shadow" in p.lower()


def test_build_title_prompt_spells_out_words_letter_by_letter():
    # 逐字母拼写约束进 prompt（防图像模型把 Chat 画成 Caht）。
    p = title_gen.build_title_prompt("Chat", "Ai Buddy",
                                     style_id="comic_pop_bw")
    assert '"Chat" spelled C-h-a-t' in p
    assert '"Ai" spelled A-i' in p and '"Buddy" spelled B-u-d-d-y' in p
    assert "{spelling}" not in p


def test_build_title_prompt_no_spelling_slot_residue_when_empty(monkeypatch):
    # 空文案时拼写槽位被清空，不残留 {spelling} 占位符。
    _force_no_ref(monkeypatch)
    p = title_gen.build_title_prompt("", "", main_color=(10, 10, 10))
    assert "{spelling}" not in p


def test_build_title_prompt_sanitizes_text():
    # 换行/花括号被清掉（防注入 + 防破坏槽位替换），超长被截断。
    p = title_gen.build_title_prompt("Hi\n{title}\nThere")
    assert "{title}" not in p
    assert "Hi title There" in p
    long_p = title_gen.build_title_prompt("x" * 500)
    assert "x" * 500 not in long_p


def test_style_library_and_resolve():
    ids = title_gen.valid_style_ids()
    assert title_gen._DEFAULT_STYLE in ids
    assert title_gen.style_default() in ids
    assert title_gen.resolve_title_style("warm_brush_banner") == "warm_brush_banner"
    assert title_gen.resolve_title_style("bogus") == title_gen.style_default()
    assert title_gen.resolve_title_style(None) == title_gen.style_default()


def test_load_ref_image_present_and_absent():
    # 默认风格配了参考图 → 读到透明 PNG；不存在的风格 id → None（走 prompt-only）。
    ref = title_gen._load_ref_image(title_gen._DEFAULT_STYLE)
    assert ref is not None and ref.mode == "RGBA"
    assert title_gen._load_ref_image("no-such-style") is None


# ---------- generate_title_bytes ----------
# plan 188：底层生成改走 core.ai_providers.fallback.generate_image_with_fallback，
# 不再自己持有 google-genai client；以下测试相应改为 monkeypatch 该统一入口。

class _Calls(list):
    """记录调用参数的 list，额外挂一个可变 state 字典供测试调整返回值/异常。"""


@pytest.fixture
def stub_generate_with_fallback(monkeypatch):
    """把统一生图入口替换成可控桩：记录调用参数，返回 [data]（或抛指定异常）。"""
    calls = _Calls()
    state = {"data": _green_artword_png_bytes(), "exc": None}

    def _fake(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1,
              temperature=None, prefer="gemini"):
        calls.append({
            "prompt": prompt, "target_wh": target_wh, "ref_images": ref_images,
            "prefer": prefer,
        })
        if state["exc"] is not None:
            raise state["exc"]
        return [state["data"]]

    monkeypatch.setattr(title_gen, "generate_image_with_fallback", _fake)
    calls.state = state
    return calls


def test_generate_title_bytes_returns_fixed_size_transparent_png(stub_generate_with_fallback):
    out_size = (256, 128)
    out = title_gen.generate_title_bytes(
        "Find Your Match",
        sub="swipe now",
        main_color=(20, 30, 200),
        out_size=out_size,
    )
    assert out is not None
    with Image.open(io.BytesIO(out)) as im:
        im = im.convert("RGBA")
        assert im.size == out_size            # 归一到固定宽高
        alpha_min, alpha_max = im.getextrema()[3]
        assert alpha_min == 0                 # 有透明像素（绿底已抠掉）
        assert alpha_max == 255               # 也有实心字块保留
    assert stub_generate_with_fallback[0]["target_wh"] == out_size
    assert stub_generate_with_fallback[0]["prefer"] == "openai"


def test_generate_title_bytes_passes_ref_image_when_available(stub_generate_with_fallback):
    title_gen.generate_title_bytes("Hello", style_id=title_gen._DEFAULT_STYLE)
    ref_images = stub_generate_with_fallback[0]["ref_images"]
    assert ref_images is not None and len(ref_images) == 1
    assert isinstance(ref_images[0], Image.Image)


def test_generate_title_bytes_prompt_only_without_ref_image(monkeypatch, stub_generate_with_fallback):
    # 参考图缺失/损坏（_load_ref_image → None）时不带参考图。
    monkeypatch.setattr(title_gen, "_load_ref_image", lambda _sid: None)
    title_gen.generate_title_bytes("Hello", style_id=title_gen._DEFAULT_STYLE)
    assert stub_generate_with_fallback[0]["ref_images"] is None


def test_generate_title_bytes_none_when_provider_blocked(stub_generate_with_fallback):
    # 供应商内容安全拦截（ModerationBlocked 是 AIClientError 子类）→ None，不抛异常。
    from core.ai_providers.errors import ModerationBlocked

    stub_generate_with_fallback.state["exc"] = ModerationBlocked("命中安全策略")
    assert title_gen.generate_title_bytes("Hello", max_retries=0) is None


def test_generate_title_bytes_none_when_provider_exhausted(stub_generate_with_fallback):
    # 全部供应商/凭据耗尽（AIGenerationError）→ None，不抛异常，上游回退 PIL。
    from core.ai_providers.errors import AIGenerationError

    stub_generate_with_fallback.state["exc"] = AIGenerationError("全部供应商耗尽")
    assert title_gen.generate_title_bytes("Hello", max_retries=0) is None


def test_generate_title_bytes_none_when_cutout_empty(stub_generate_with_fallback):
    # 纯绿底（无字）→ 抠图后全透明 → None。
    stub_generate_with_fallback.state["data"] = _pure_green_png_bytes()
    out = title_gen.generate_title_bytes("Hello", max_retries=0)
    assert out is None


# ---------- ref_image_override（title_style_source="ai_mimic_reference"）----------
# 不查本地风格库，直接照调用方给的参考图仿；style_id 被忽略。

def test_build_title_prompt_with_style_note_uses_base_ref_and_ignores_style_id():
    p_no_style = title_gen.build_title_prompt("Hello", style_note="Match this look.")
    p_with_style_id = title_gen.build_title_prompt(
        "Hello", style_id="warm_brush_banner", style_note="Match this look.",
    )
    # style_note 分支完全绕开风格库查找，两者应产出一致结果（style_id 被忽略）。
    assert p_no_style == p_with_style_id
    assert "Hello" in p_no_style
    assert "Match this look." in p_no_style
    assert "reference image" in p_no_style.lower()
    assert "{style}" not in p_no_style


def test_build_title_prompt_style_note_defaults_when_falsy():
    p = title_gen.build_title_prompt("Hello", style_note="")
    assert title_gen._DEFAULT_MIMIC_NOTE in p


def test_generate_title_bytes_with_ref_image_override_skips_library(
    stub_generate_with_fallback, monkeypatch,
):
    # 库查找函数被 monkeypatch 成会抛异常的桩，证明 override 路径完全没调它们。
    def _must_not_call(*_a, **_k):
        raise AssertionError("ref_image_override 路径不应查本地风格库")

    monkeypatch.setattr(title_gen, "resolve_title_style", _must_not_call)
    monkeypatch.setattr(title_gen, "_load_ref_image", _must_not_call)

    ref = Image.new("RGBA", (40, 40), (10, 20, 30, 255))
    out = title_gen.generate_title_bytes("Hello", ref_image_override=ref)

    assert out is not None
    ref_images = stub_generate_with_fallback[0]["ref_images"]
    assert ref_images == [ref]


def test_generate_title_bytes_with_ref_image_override_uses_default_fill_frac(
    stub_generate_with_fallback,
):
    ref = Image.new("RGBA", (40, 40), (10, 20, 30, 255))
    out = title_gen.generate_title_bytes("Hello", ref_image_override=ref)
    assert out is not None
    with Image.open(io.BytesIO(out)) as im:
        assert im.mode == "RGBA"


# ---------- orchestrator Step C 分叉（plan 143）----------
# 只验证分叉决策与 meta 落盘，不触真实生图/合成：mock 掉 _finalize_composite /
# corner 生成 / _extract_image / generate_raw，并拦截 save_meta 捕获快照。
# 关键回退路径：headline_mode="ai_artword" 且 generate_title_bytes 返回 None
# → 回退 PIL add_headline（图恒有标题、不抛异常、meta 记 "pil"）。

import config                             # noqa: E402
import core.image_utils as image_utils   # noqa: E402
import core.layers_store as ls           # noqa: E402
import core.orchestrator as orch         # noqa: E402


def _make_png_file(path, size=(20, 40)) -> str:
    Image.new("RGB", size, (200, 200, 200)).save(path)
    return str(path)


def _orch_mocks(monkeypatch, metas, headline_calls, out_dir):
    """公共 mock：让 generate_single 跑到 Step C + 落 meta，且不触真实 AI/合成。"""
    # 产物与图层改落到 tmp_path，测试自清理、不污染真实 outputs/。
    # orchestrator 与 layers_store 都在调用时读 config.OUTPUT_DIR，故 patch 即生效。
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(config, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(orch, "_finalize_composite", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_ai_generate_corner_model", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_openai_generate_corner_model", lambda *a, **k: None)
    monkeypatch.setattr(orch, "build_headline_cache", lambda *a, **k: None)
    # 模特抠图缓存预热走真实 rembg → pooch 会联网下载 birefnet 模型（几百 MB）而挂起，
    # 与标题分叉无关，直接桩掉（generate_single 内是 from .image_utils import，打源模块）。
    monkeypatch.setattr(image_utils, "ensure_model_crop_preview", lambda *a, **k: None)

    def spy_headline(*a, **k):
        headline_calls.append((a, k))
        return None

    monkeypatch.setattr(orch.text_overlay, "add_headline", spy_headline)

    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    monkeypatch.setattr(
        orch.config, "resolve_person_generation", lambda mid: "ALLOW_ADULT"
    )
    # 背景字节用真实 PNG：既能被主色采样，也能被艺术字贴回路径打开。
    bg = _png_bytes((90, 60, 200, 255), size=(60, 120))
    monkeypatch.setattr(orch, "_generate_store_background", lambda prompt: bg)

    real_save = ls.save_meta

    def spy_save(pid, stem, meta):
        metas.append(dict(meta))
        return real_save(pid, stem, meta)

    monkeypatch.setattr(ls, "save_meta", spy_save)


def _orch_product(tmp_path):
    shot = _make_png_file(tmp_path / "shot.png")
    product = {
        "id": "t_title",
        "name": "Test App",
        "type": "App",
        "pages": [{"index": 1, "title": "Find Your Match", "screenshot": shot}],
    }
    return product, product["pages"][0]


def _gen_meta(metas):
    """取生成主循环落的那条 meta（含 headline_mode 键）。"""
    for m in metas:
        if "headline_mode" in m:
            return m
    return None


def _run_generate(tmp_path, monkeypatch, stamp, **kwargs):
    metas: list[dict] = []
    headline_calls: list = []
    out_dir = tmp_path / "outputs"
    out_dir.mkdir(exist_ok=True)
    _orch_mocks(monkeypatch, metas, headline_calls, out_dir)
    product, page = _orch_product(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off"},
            batch_stamp=stamp,
            **kwargs,
        )
    except Exception:  # noqa: BLE001 — 后段落盘/日志与本测试无关
        pass
    return _gen_meta(metas), headline_calls, out_dir


def test_step_c_ai_artword_hard_failure_falls_back_to_pil(tmp_path, monkeypatch):
    """关键回退：generate_title_bytes 返回 None → 走 PIL add_headline，meta 记 pil。"""
    monkeypatch.setattr(orch_title_gen(), "generate_title_bytes", lambda *a, **k: None)
    meta, headline_calls, _ = _run_generate(
        tmp_path, monkeypatch, "20260727_000000000001",
        headline_mode="ai_artword",
    )
    assert meta is not None
    # 回退后 meta 记的是「实际落地」的 pil，且不写 AI 专属键。
    assert meta["headline_mode"] == "pil"
    assert "headline_ai_layer" not in meta
    # PIL 标题被画了 → 图恒有标题。
    assert len(headline_calls) == 1
    assert headline_calls[0][0][1] == "Find Your Match"


def test_step_c_ai_artword_success_replaces_pil_and_writes_meta(tmp_path, monkeypatch):
    """AI 成功：跳过 PIL 标题，落盘 __headline_ai.png，meta 含四个新键。"""
    art = _artword_layer_bytes()
    monkeypatch.setattr(orch_title_gen(), "generate_title_bytes", lambda *a, **k: art)
    meta, headline_calls, out_dir = _run_generate(
        tmp_path, monkeypatch, "20260727_000000000002",
        headline_mode="ai_artword", title_style_id="warm_brush_banner",
    )
    assert meta is not None
    assert meta["headline_mode"] == "ai_artword"
    assert meta["title_style_id"] == "warm_brush_banner"
    assert len(meta["main_color"]) == 3
    assert meta["headline_ai_layer"].endswith("__headline_ai.png")
    # AI 成功 → 不再叠 PIL 标题。
    assert headline_calls == []
    # 图层真落盘了（meta 里记的是相对 outputs/ 的路径）。
    assert (out_dir / meta["headline_ai_layer"]).exists()


def test_step_c_default_mode_never_calls_ai(tmp_path, monkeypatch):
    """默认（不传 headline_mode）零漂移：不调 title_gen，只走 PIL add_headline。"""
    calls = {"n": 0}

    def spy(*a, **k):
        calls["n"] += 1
        return None

    monkeypatch.setattr(orch_title_gen(), "generate_title_bytes", spy)
    meta, headline_calls, _ = _run_generate(
        tmp_path, monkeypatch, "20260727_000000000003",
    )
    assert calls["n"] == 0
    assert meta is not None and meta["headline_mode"] == "pil"
    assert len(headline_calls) == 1


def test_step_c_invalid_mode_normalizes_to_pil(tmp_path, monkeypatch):
    """非法 headline_mode → 归一为 pil（不调 AI）。"""
    calls = {"n": 0}
    monkeypatch.setattr(
        orch_title_gen(), "generate_title_bytes",
        lambda *a, **k: calls.__setitem__("n", calls["n"] + 1),
    )
    meta, headline_calls, _ = _run_generate(
        tmp_path, monkeypatch, "20260727_000000000004",
        headline_mode="bogus_mode",
    )
    assert calls["n"] == 0
    assert meta is not None and meta["headline_mode"] == "pil"
    assert len(headline_calls) == 1


# ---------- _split_headline_text / paste_ai_headline_layer ----------

def test_split_headline_text_matches_emphasis_declaration():
    import dataclasses

    from core.text_style import get_text_style

    base = get_text_style(None)
    st1 = dataclasses.replace(base, emphasis_mode="first_word")
    assert orch._split_headline_text("Find Your Match", st1) == ("Find", "Your Match")

    st2 = dataclasses.replace(base, emphasis_mode="first_n", emphasis_n=2)
    assert orch._split_headline_text("Find Your Match", st2) == ("Find Your", "Match")

    st3 = dataclasses.replace(base, emphasis_mode="uniform")
    assert orch._split_headline_text("Find Your Match", st3) == ("Find Your Match", "")

    # 词数不足 n → 全部归强调段，副标题空。
    st4 = dataclasses.replace(base, emphasis_mode="first_n", emphasis_n=5)
    assert orch._split_headline_text("Hello", st4) == ("Hello", "")


def test_split_headline_text_n_override_wins_over_emphasis():
    import dataclasses

    from core.text_style import get_text_style

    # emphasis 声明前 1 词，但风格 main_words=2 覆盖 → 前 2 词为主标题。
    st = dataclasses.replace(get_text_style(None), emphasis_mode="first_word")
    assert orch._split_headline_text(
        "Find Your Match", st, n_override=2
    ) == ("Find Your", "Match")
    # n_override=0 → 整句主标题、无副标题（即便 emphasis 声明了强调）。
    assert orch._split_headline_text(
        "Find Your Match", st, n_override=0
    ) == ("Find Your Match", "")
    # n_override=None → 回落 emphasis 声明（first_word → 前 1 词）。
    assert orch._split_headline_text(
        "Find Your Match", st, n_override=None
    ) == ("Find", "Your Match")


def test_style_main_words_reads_library_and_coerces():
    # 库内三风格的声明词数。
    assert title_gen.style_main_words("chat_bubble_gradient") == 2
    assert title_gen.style_main_words("comic_pop_bw") == 1
    assert title_gen.style_main_words("warm_brush_banner") == 1
    # 未知风格 / None → None（不覆盖拆分）。
    assert title_gen.style_main_words("nope") is None
    assert title_gen.style_main_words(None) is None
    # 非法/负数值归一为 None。
    assert title_gen._coerce_main_words("abc") is None
    assert title_gen._coerce_main_words(-1) is None
    assert title_gen._coerce_main_words(3) == 3


def test_paste_ai_headline_layer_composites_and_reports(tmp_path):
    base = tmp_path / "base.png"
    Image.new("RGB", (120, 240), (10, 10, 10)).save(base)
    layer = tmp_path / "layer.png"
    Image.open(io.BytesIO(_artword_layer_bytes())).save(layer)

    assert orch.paste_ai_headline_layer(str(base), str(layer)) is True
    with Image.open(base) as im:
        # 贴上了不透明字块 → 底图不再是纯黑。
        assert im.convert("RGB").getextrema()[0][1] > 10

    # 图层缺失 → False（调用方回退 PIL）。
    assert orch.paste_ai_headline_layer(
        str(base), str(tmp_path / "nope.png")
    ) is False
    # 图层损坏 → False，不抛异常。
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not-a-png")
    assert orch.paste_ai_headline_layer(str(base), str(bad)) is False


def test_paste_ai_headline_layer_scales_oversized_layer_into_canvas(tmp_path):
    base = tmp_path / "base2.png"
    Image.new("RGB", (100, 200), (0, 0, 0)).save(base)
    big = tmp_path / "big.png"
    Image.new("RGBA", (400, 100), (255, 0, 0, 255)).save(big)
    # 超画布 → 等比缩入后仍贴成功（不抛、不裁形）。
    assert orch.paste_ai_headline_layer(str(base), str(big)) is True
    with Image.open(base) as im:
        assert im.size == (100, 200)


# ---------- 测试辅助 ----------

def orch_title_gen():
    """generate_single 内部 `from . import title_gen` 拿到的就是这个模块对象，
    故 monkeypatch 打在它上面即可拦截 Step C 的 AI 调用。"""
    return title_gen


def _artword_layer_bytes() -> bytes:
    """一张「透明底 + 中央不透明字块」的假艺术字图层字节。"""
    img = Image.new("RGBA", (128, 64), (0, 0, 0, 0))
    for y in range(20, 44):
        for x in range(24, 104):
            img.putpixel((x, y), (250, 240, 60, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------- 风格库增删改（隔离到 tmp，不碰真实 title_styles.json） ----------

def _seed_library(tmp_path, monkeypatch, styles, default=None):
    styles_path = tmp_path / "title_styles.json"
    refs_dir = tmp_path / "title_refs"
    refs_dir.mkdir()
    raw = {"default": default or styles[0]["id"], "styles": styles}
    styles_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    monkeypatch.setattr(title_gen, "_STYLES_PATH", styles_path)
    monkeypatch.setattr(title_gen, "_REFS_DIR", refs_dir)
    title_gen.load_style_library.cache_clear()
    return styles_path, refs_dir


def test_add_style_writes_json_and_ref_and_clears_cache(tmp_path, monkeypatch):
    styles_path, refs_dir = _seed_library(tmp_path, monkeypatch, [
        {"id": "keep_me", "label_cn": "保留", "prompt_fragment": "keep",
         "ref_image": "keep_me.png", "main_words": 1, "fill_frac": 0.8},
    ])
    assert "new_pop" not in title_gen.valid_style_ids()

    item = title_gen.add_style(
        label_cn="新波普",
        prompt_fragment="bold pop letters",
        image_bytes=_png_bytes((255, 0, 80, 255), size=(40, 20)),
        ext=".png",
        style_id="new_pop",
    )
    assert item["id"] == "new_pop"
    assert item["label_cn"] == "新波普"
    assert item["main_words"] == 1
    assert item["fill_frac"] == title_gen._CONTENT_FILL_FRAC
    assert (refs_dir / "new_pop.png").is_file()
    raw = json.loads(styles_path.read_text(encoding="utf-8"))
    assert any(s["id"] == "new_pop" for s in raw["styles"])
    assert "new_pop" in title_gen.valid_style_ids()


def test_add_style_rejects_duplicate_id(tmp_path, monkeypatch):
    _seed_library(tmp_path, monkeypatch, [
        {"id": "keep_me", "label_cn": "保留", "prompt_fragment": "keep",
         "ref_image": "keep_me.png"},
    ])
    with pytest.raises(ValueError, match="已存在"):
        title_gen.add_style(
            label_cn="重复", prompt_fragment="x",
            image_bytes=_png_bytes((1, 2, 3, 255)), ext=".png",
            style_id="keep_me",
        )


def test_update_and_set_default(tmp_path, monkeypatch):
    _seed_library(tmp_path, monkeypatch, [
        {"id": "a", "label_cn": "甲", "prompt_fragment": "aa", "ref_image": "a.png"},
        {"id": "b", "label_cn": "乙", "prompt_fragment": "bb", "ref_image": "b.png"},
    ], default="a")
    updated = title_gen.update_style("b", label_cn="乙改", prompt_fragment="bbb", main_words=2, fill_frac=0.7)
    assert updated["label_cn"] == "乙改"
    assert updated["main_words"] == 2
    assert title_gen.style_default() == "a"
    title_gen.set_default("b")
    assert title_gen.style_default() == "b"


def test_delete_refuses_default_and_last(tmp_path, monkeypatch):
    _seed_library(tmp_path, monkeypatch, [
        {"id": "a", "label_cn": "甲", "prompt_fragment": "aa", "ref_image": "a.png"},
        {"id": "b", "label_cn": "乙", "prompt_fragment": "bb", "ref_image": "b.png"},
    ], default="a")
    with pytest.raises(ValueError, match="默认"):
        title_gen.delete_style("a")
    title_gen.delete_style("b")
    assert "b" not in title_gen.valid_style_ids()
    with pytest.raises(ValueError, match="最后"):
        title_gen.delete_style("a")


def test_set_default_unknown_raises(tmp_path, monkeypatch):
    _seed_library(tmp_path, monkeypatch, [
        {"id": "a", "label_cn": "甲", "prompt_fragment": "aa", "ref_image": "a.png"},
    ])
    with pytest.raises(ValueError):
        title_gen.set_default("nope")

