"""AI 艺术字标题生成单测：不调真 AI（fake client），验证主色反推、prompt 拼接、
抠图 + 归一到固定宽高、以及各条失败路径返回 None。"""

from __future__ import annotations

import io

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
    assert "no subtitle" in p.lower()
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


# ---------- fake client ----------

class _FakeInline:
    def __init__(self, data):
        self.data = data


class _FakePart:
    def __init__(self, data):
        self.inline_data = _FakeInline(data)


class _FakeContent:
    def __init__(self, data):
        self.parts = [_FakePart(data)]


class _FakeCandidate:
    def __init__(self, data):
        self.content = _FakeContent(data)


class _FakeResp:
    def __init__(self, data):
        self.candidates = [_FakeCandidate(data)]


class _FakeModels:
    def __init__(self, data):
        self._data = data
        self.calls: list[dict] = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return _FakeResp(self._data)


class _FakeClient:
    def __init__(self, data):
        self.models = _FakeModels(data)


# ---------- generate_title_bytes ----------

def test_generate_title_bytes_returns_fixed_size_transparent_png():
    client = _FakeClient(_green_artword_png_bytes())
    out_size = (256, 128)
    out = title_gen.generate_title_bytes(
        "Find Your Match",
        sub="swipe now",
        main_color=(20, 30, 200),
        client=client,
        model_id="fake",
        out_size=out_size,
    )
    assert out is not None
    with Image.open(io.BytesIO(out)) as im:
        im = im.convert("RGBA")
        assert im.size == out_size            # 归一到固定宽高
        alpha_min, alpha_max = im.getextrema()[3]
        assert alpha_min == 0                 # 有透明像素（绿底已抠掉）
        assert alpha_max == 255               # 也有实心字块保留


def test_generate_title_bytes_passes_ref_image_when_available():
    client = _FakeClient(_green_artword_png_bytes())
    title_gen.generate_title_bytes(
        "Hello", client=client, model_id="fake", style_id=title_gen._DEFAULT_STYLE,
    )
    contents = client.models.calls[0]["contents"]
    assert len(contents) == 2                      # [prompt, ref_img]
    assert isinstance(contents[0], str)
    assert isinstance(contents[1], Image.Image)


def test_generate_title_bytes_prompt_only_without_ref_image(monkeypatch):
    # 参考图缺失/损坏（_load_ref_image → None）时走 prompt-only：contents 只含 prompt。
    monkeypatch.setattr(title_gen, "_load_ref_image", lambda _sid: None)
    client = _FakeClient(_green_artword_png_bytes())
    title_gen.generate_title_bytes(
        "Hello", client=client, model_id="fake", style_id=title_gen._DEFAULT_STYLE,
    )
    contents = client.models.calls[0]["contents"]
    assert len(contents) == 1 and isinstance(contents[0], str)


def test_generate_title_bytes_none_without_client(monkeypatch):
    # client=None 且拿不到默认 client → None（不抛异常，上游回退 PIL）。
    def _boom():
        raise RuntimeError("no credentials")

    monkeypatch.setattr(title_gen.config, "get_client", _boom)
    assert title_gen.generate_title_bytes("Hello", max_retries=0) is None


def test_generate_title_bytes_none_when_no_image_returned():
    class _EmptyResp:
        candidates = []

    class _EmptyModels:
        def generate_content(self, **kwargs):
            return _EmptyResp()

    class _EmptyClient:
        models = _EmptyModels()

    out = title_gen.generate_title_bytes(
        "Hello", client=_EmptyClient(), model_id="fake", max_retries=0,
    )
    assert out is None


def test_generate_title_bytes_none_when_cutout_empty():
    # 纯绿底（无字）→ 抠图后全透明 → None。
    client = _FakeClient(_pure_green_png_bytes())
    out = title_gen.generate_title_bytes(
        "Hello", client=client, model_id="fake", max_retries=0,
    )
    assert out is None


def test_generate_title_bytes_none_on_exception():
    class _RaisingModels:
        def generate_content(self, **kwargs):
            raise RuntimeError("boom")

    class _RaisingClient:
        models = _RaisingModels()

    out = title_gen.generate_title_bytes(
        "Hello", client=_RaisingClient(), model_id="fake", max_retries=0,
    )
    assert out is None


# ---------- orchestrator Step C 分叉（plan 143）----------
# 只验证分叉决策与 meta 落盘，不触真实生图/合成：mock 掉 _finalize_composite /
# corner 生成 / _extract_image / get_client，并拦截 save_meta 捕获快照。
# 关键回退路径：headline_mode="ai_artword" 且 generate_title_bytes 返回 None
# → 回退 PIL add_headline（图恒有标题、不抛异常、meta 记 "pil"）。

from unittest import mock                # noqa: E402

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

    # 背景生图那步走 MagicMock（返回值由下面的 _extract_image 桩接管）。
    fake_client = mock.MagicMock()
    monkeypatch.setattr(orch.config, "get_client", lambda: fake_client)
    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    monkeypatch.setattr(
        orch.config, "resolve_person_generation", lambda mid: "ALLOW_ADULT"
    )
    # 背景字节用真实 PNG：既能被主色采样，也能被艺术字贴回路径打开。
    bg = _png_bytes((90, 60, 200, 255), size=(60, 120))
    monkeypatch.setattr(orch, "_extract_image", lambda r: bg)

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
