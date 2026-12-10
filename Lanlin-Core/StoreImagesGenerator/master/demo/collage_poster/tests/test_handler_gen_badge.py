"""gen_badge handler 单测：全 monkeypatch ctx.ai，不打真实 AI。

覆盖：inputs 拆分（Image→refs、dict→theme、app 截图并入 refs）；LLM 文案路径
（analyze_images 收到公式库关键词 + app_desc、schema 三字段齐全，main/sub 拼进出图 prompt）；
文案覆盖捷径（两 text 都给 → 跳过 LLM）；降级（抛异常/返回非 dict → 中性文案、仍出、标降级）；
出图档与尺寸（缺省按 out_size 取合法档、给 size 透传、产物尺寸恰为 out_size）；theme 注入
（accent_color 进 prompt / 不给走中性默认）；out_size 校验；keep_debug_layers；backend 透传。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_badge.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.gen_badge import handle_gen_badge


class _AIStub:
    """记录调用的 AI 替身：analyze_images 恒返回一份合法徽章文案；出图恒返回绿幕抠图产物。"""

    def __init__(self, out_size=(2576, 3152), analyze_ret=None, analyze_exc=None):
        self.out_size = out_size
        self.analyze_ret = analyze_ret if analyze_ret is not None else {
            "badge_type": "ranking", "main": "No.1", "sub": "Baking Journal",
        }
        self.analyze_exc = analyze_exc
        self.calls = []          # 全部调用流水
        self.analyze_calls = []  # (images, prompt, schema)
        self.fg_calls = []       # (n_refs, prompt, size)
        self.backends = []       # 每次出图收到的 backend（None=未指定）

    def canvas_to_size(self, w, h):
        self.calls.append(("canvas_to_size", w, h))
        return "2576x3152"

    def analyze_images(self, images, prompt, response_schema):
        self.calls.append(("analyze_images",))
        self.analyze_calls.append((list(images), prompt, response_schema))
        if self.analyze_exc is not None:
            raise self.analyze_exc
        return self.analyze_ret

    def _fg(self):
        return Image.new("RGBA", self.out_size, (0, 0, 0, 0))

    def foreground_on_greenscreen(self, refs, prompt, size=None, backend=None):
        self.calls.append(("foreground_on_greenscreen",))
        self.fg_calls.append((len(refs), prompt, size))
        self.backends.append(backend)
        return self._fg()


class _AIStubKeepRaw(_AIStub):
    """支持 keep_raw 的替身：模拟真实 ai_client 把抠绿前原图挂在 .info 上。"""

    def foreground_on_greenscreen(self, refs, prompt, size=None, *, keep_raw=False, backend=None):
        self.calls.append(("foreground_on_greenscreen",))
        self.fg_calls.append((len(refs), prompt, size, keep_raw))
        self.backends.append(backend)
        fg = self._fg()
        if keep_raw:
            fg.info["greenscreen_raw"] = Image.new("RGBA", self.out_size, (0, 255, 0, 255))
        return fg


def _ctx(ai, project_name="Snaply", canvas=Canvas(1290, 2796)) -> Context:
    shared = ProjectInput(
        project_name=project_name, app_desc="a baking journal app", slogan="slo",
        screenshots=("s.png",), canvas=canvas,
    )
    return Context(shared=shared, ai=ai, resolve_asset=lambda r: r, seed=1)


def _img(size=(100, 200), color=(7, 7, 7, 255)):
    return Image.new("RGBA", size, color)


# —— inputs 拆分 ——

def test_all_images_go_to_refs():
    """所有 Image → refs，依序喂 AI（出图收到全部参考图）。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img(), _img()], {"out_size": [800, 400]})
    assert ai.fg_calls[0][0] == 2  # 两张 Image 都进 refs
    # analyze 也收到同样的图列表
    assert len(ai.analyze_calls[0][0]) == 2


def test_dict_goes_to_theme_not_refs():
    """dict → theme，不混进 refs。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img(), {"accent_color": "#FF0"}], {"out_size": [800, 400]})
    assert ai.fg_calls[0][0] == 1  # 只有一张 Image 进 refs，dict 不算


def test_app_screenshot_joins_refs():
    """App 截图（额外 Image）与麦穗素材一起并入 refs。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img((924, 414)), _img((300, 600))], {"out_size": [800, 400]})
    assert ai.fg_calls[0][0] == 2


def test_two_dicts_raise():
    """多个 dict 无法判定 theme → 报错。"""
    ai = _AIStub()
    with pytest.raises(ValueError, match="多个 dict"):
        handle_gen_badge(_ctx(ai), [{"a": 1}, {"b": 2}], {"out_size": [800, 400]})


def test_prompt_string_input_rejected():
    """gen_badge 不吃 prompt 字符串 → 报错（与 gen_layer 的关键区别）。"""
    ai = _AIStub()
    with pytest.raises(ValueError, match="Image.*theme|theme.*Image"):
        handle_gen_badge(_ctx(ai), [_img(), "some prompt"], {"out_size": [800, 400]})


# —— LLM 文案路径 ——

def test_llm_prompt_contains_formula_and_app_desc():
    """analyze_images 收到的 prompt 含公式库关键词与 app_desc；schema 三字段齐全。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400]})
    _imgs, prompt, schema = ai.analyze_calls[0]
    assert "No.1" in prompt and "Trusted by" in prompt  # 两大公式类型
    assert "a baking journal app" in prompt              # app_desc 注入
    assert "World's No.1" in prompt                       # 禁忌措辞在 prompt 里
    assert set(schema["required"]) == {"badge_type", "main", "sub"}


def test_llm_main_sub_flow_into_image_prompt():
    """LLM 返回的 main/sub 被拼进出图 prompt。"""
    ai = _AIStub(analyze_ret={"badge_type": "trust", "main": "Trusted by 60K+", "sub": "Bakers"})
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400]})
    fg_prompt = ai.fg_calls[0][1]
    assert "Trusted by 60K+" in fg_prompt
    assert "Bakers" in fg_prompt


def test_image_prompt_carries_greenscreen_constraint():
    """出图 prompt 末尾带纯绿幕硬约束（徽章以外铺纯绿），下游才能抠绿转透明。

    没有这条模型会把徽章画在白底上（白底 g-r≈0 抠不掉），产物就是「没抠图」的白块。
    """
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400]})
    fg_prompt = ai.fg_calls[0][1]
    assert "0,255,0" in fg_prompt, "须点名纯绿 RGB(0,255,0)"
    assert "纯绿" in fg_prompt
    assert "本身绝对不要使用绿色" in fg_prompt or "避免抠图时被一起抠掉" in fg_prompt


def test_category_hint_flows_into_llm_prompt():
    """category_hint 给了 → 进 analyze prompt；不给 → 不出现提示行。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400], "category_hint": "垂直兴趣类"})
    assert "垂直兴趣类" in ai.analyze_calls[0][1]

    ai2 = _AIStub()
    handle_gen_badge(_ctx(ai2), [_img()], {"out_size": [800, 400]})
    assert "方向提示" not in ai2.analyze_calls[0][1]


# —— 文案覆盖捷径 ——

def test_both_texts_skip_llm():
    """main_text/sub_text 两个都给 → 跳过 LLM、直接用覆盖值。"""
    ai = _AIStub()
    handle_gen_badge(
        _ctx(ai), [_img()],
        {"out_size": [800, 400], "main_text": "No.1", "sub_text": "Travel Diary"},
    )
    assert ai.analyze_calls == []  # 未调 LLM
    fg_prompt = ai.fg_calls[0][1]
    assert "No.1" in fg_prompt and "Travel Diary" in fg_prompt


def test_only_one_text_still_calls_llm():
    """只给一个 text（另一缺）→ 不走捷径，仍调 LLM。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400], "main_text": "No.1"})
    assert len(ai.analyze_calls) == 1


# —— 降级 ——

def test_fallback_on_llm_exception():
    """analyze_images 抛异常 → 中性文案（main=No.1、sub=app 名），徽章仍出。"""
    ai = _AIStub(analyze_exc=RuntimeError("boom"))
    out = handle_gen_badge(_ctx(ai, project_name="Snaply"), [_img()], {"out_size": [800, 400]})
    assert out.size == (800, 400)
    fg_prompt = ai.fg_calls[0][1]
    assert "No.1" in fg_prompt and "Snaply" in fg_prompt


def test_fallback_on_non_dict():
    """analyze_images 返回非 dict → 中性文案、仍出。"""
    ai = _AIStub(analyze_ret="not a dict")
    out = handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400]})
    assert out.size == (800, 400)
    assert "No.1" in ai.fg_calls[0][1]


def test_fallback_on_incomplete_dict():
    """返回 dict 但 main/sub 不全 → 降级中性文案。"""
    ai = _AIStub(analyze_ret={"badge_type": "ranking", "main": "", "sub": None})
    out = handle_gen_badge(_ctx(ai, project_name="Foo"), [_img()], {"out_size": [800, 400]})
    assert out.size == (800, 400)
    assert "Foo" in ai.fg_calls[0][1]


def test_fallback_sub_generic_when_no_name():
    """app 名为空 → sub 回落通用类目词（不空）。"""
    ai = _AIStub(analyze_exc=RuntimeError("boom"))
    shared = ProjectInput(
        project_name="X", app_desc="d", slogan="s", screenshots=("s.png",),
        canvas=Canvas(1290, 2796),
    )
    # project_name 非空受构造约束，这里直接测 _fallback_texts 的通用回落
    from demo.collage_poster.handlers.gen_badge import _fallback_texts

    class _Bare:
        class shared:
            project_name = "   "
    main, sub = _fallback_texts(_Bare)
    assert main == "No.1" and sub and sub.strip()


# —— 出图档与尺寸 ——

def test_default_size_uses_canvas_to_size():
    """缺省 size → 按 out_size 问 canvas_to_size 取合法档。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [2051, 2516]})
    assert ("canvas_to_size", 2051, 2516) in ai.calls
    assert ai.fg_calls[0][2] == "2576x3152"


def test_explicit_size_passthrough():
    """给 params.size → 透传、不问 canvas_to_size。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400], "size": "1024x1024"})
    assert ai.fg_calls[0][2] == "1024x1024"
    assert not any(c[0] == "canvas_to_size" for c in ai.calls)


def test_output_size_is_exactly_out_size():
    """产物尺寸恰为 out_size（AI 出多大都缩到它）。"""
    ai = _AIStub(out_size=(2576, 3152))
    out = handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400]})
    assert out.size == (800, 400)


def test_alpha_contain_preserves_content_aspect_ratio():
    """alpha_contain 裁透明边后等比缩放，不把横向徽章压扁。"""
    class _WideBadgeAI(_AIStubKeepRaw):
        def _fg(self):
            out = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0))
            from PIL import ImageDraw
            ImageDraw.Draw(out).rectangle((100, 400, 900, 600), fill=(255, 0, 0, 255))
            return out

    out = handle_gen_badge(
        _ctx(_WideBadgeAI()), [_img()],
        {"out_size": [560, 330], "fit_mode": "alpha_contain", "keep_debug_layers": True},
    )
    bbox = out.getchannel("A").getbbox()
    assert out.size == (560, 330)
    assert bbox is not None
    width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
    assert 3.8 < width / height < 4.2
    assert "badge_original" in out.info


# —— theme 注入 ——

def test_theme_accent_color_in_image_prompt():
    """给 theme dict → accent_color 进出图 prompt。"""
    ai = _AIStub()
    handle_gen_badge(
        _ctx(ai), [_img(), {"accent_color": "#FF6B9D", "font_style": "优雅衬线"}],
        {"out_size": [800, 400]},
    )
    assert "#FF6B9D" in ai.fg_calls[0][1]


def test_no_theme_uses_neutral_default():
    """不给 theme → 出图 prompt 走中性默认（无 accent 色值、仍出）。"""
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400]})
    fg_prompt = ai.fg_calls[0][1]
    assert "#" not in fg_prompt  # 无具体色值
    assert "深色" in fg_prompt   # 中性默认措辞


# —— out_size 校验 ——

def test_missing_out_size_raises():
    ai = _AIStub()
    with pytest.raises(ValueError, match="out_size"):
        handle_gen_badge(_ctx(ai), [_img()], {})


def test_bad_shape_out_size_raises():
    ai = _AIStub()
    with pytest.raises(ValueError, match="out_size"):
        handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800]})


def test_non_positive_out_size_raises():
    ai = _AIStub()
    with pytest.raises(ValueError, match="正整数"):
        handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 0]})


# —— keep_debug_layers ——

def test_keep_debug_attaches_greenscreen_raw():
    """keep_debug_layers=True → 抠绿前 AI 原图挂到产物 .info。"""
    out = handle_gen_badge(
        _ctx(_AIStubKeepRaw()), [_img()],
        {"out_size": [800, 400], "keep_debug_layers": True},
    )
    raw = out.info.get("greenscreen_raw")
    assert isinstance(raw, Image.Image)
    assert raw.getpixel((0, 0)) == (0, 255, 0, 255)


def test_default_does_not_pass_keep_raw():
    """缺省不给 ai 传 keep_raw（替身不接受 keep_raw 也不报错）。"""
    ai = _AIStub()  # foreground_on_greenscreen 无 keep_raw 形参
    out = handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400]})
    assert out.size == (800, 400)
    assert "greenscreen_raw" not in out.info


# —— backend 透传 ——

def test_backend_passthrough():
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400], "backend": "gemini"})
    assert ai.backends == ["gemini"]


def test_backend_default_none_when_unset():
    ai = _AIStub()
    handle_gen_badge(_ctx(ai), [_img()], {"out_size": [800, 400]})
    assert ai.backends == [None]


# —— backdrop 暗色底板 ——

def _fg_with_hole(size):
    """替身出图：整层透明（模拟抠绿后全透明），用来观察底板是否补上不透明像素。"""
    return Image.new("RGBA", size, (0, 0, 0, 0))


def test_no_backdrop_by_default_stays_transparent():
    """缺省不给 backdrop → 抠绿后的透明像素保持透明（不垫底板）。"""
    ai = _AIStub(out_size=(200, 100))
    out = handle_gen_badge(_ctx(ai), [_img()], {"out_size": [200, 100]})
    assert out.size == (200, 100)
    # 中心像素仍全透明
    assert out.getpixel((100, 50))[3] == 0


def test_backdrop_true_adds_dark_semitransparent_panel():
    """backdrop=true → 抠绿后中心补上半透明暗色像素（默认 alpha=150）。"""
    ai = _AIStub(out_size=(200, 100))
    out = handle_gen_badge(_ctx(ai), [_img()], {"out_size": [200, 100], "backdrop": True})
    assert out.size == (200, 100)
    r, g, b, a = out.getpixel((100, 50))  # 中心（圆角不影响中心）
    assert a == 150, "默认底板 alpha=150"
    assert (r, g, b) == (20, 20, 24), "默认暗色 rgb(20,20,24)"


def test_backdrop_dict_overrides_color_and_alpha():
    """backdrop 给 dict → color/alpha 覆盖默认。"""
    ai = _AIStub(out_size=(200, 100))
    out = handle_gen_badge(
        _ctx(ai), [_img()],
        {"out_size": [200, 100], "backdrop": {"color": "#804020", "alpha": 200, "radius_frac": 0.0}},
    )
    r, g, b, a = out.getpixel((100, 50))
    assert (r, g, b) == (0x80, 0x40, 0x20)
    assert a == 200


def test_backdrop_rounded_corner_stays_transparent():
    """radius_frac>0 时四角落在圆角外，仍透明（证明是圆角矩形而非满幅矩形）。"""
    ai = _AIStub(out_size=(200, 200))
    out = handle_gen_badge(
        _ctx(ai), [_img()],
        {"out_size": [200, 200], "backdrop": {"radius_frac": 0.4}},
    )
    # 左上角 (0,0) 在大圆角之外 → 透明
    assert out.getpixel((0, 0))[3] == 0
    # 中心不透明
    assert out.getpixel((100, 100))[3] == 150


def test_backdrop_false_same_as_none():
    """backdrop=false 明确不加底板。"""
    ai = _AIStub(out_size=(200, 100))
    out = handle_gen_badge(_ctx(ai), [_img()], {"out_size": [200, 100], "backdrop": False})
    assert out.getpixel((100, 50))[3] == 0


def test_backdrop_bad_type_raises():
    ai = _AIStub(out_size=(200, 100))
    with pytest.raises(ValueError, match="backdrop"):
        handle_gen_badge(_ctx(ai), [_img()], {"out_size": [200, 100], "backdrop": "yes"})
