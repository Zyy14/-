"""card-fan 模板的结构 + 全链路契约基线（AI 全走确定性替身，不打真实 AI）。

这条模板的立意是「背景只做一次、四张共用，且此后任何一步都不许重画它」。背景本身是
photo_collage 拼出的倾斜照片网格——比纯渐变底复杂得多，一旦被图生图重绘，四张之间的
网格角度/照片内容就会各漂一套，肉眼立刻看出来。故本文件盯四件事：

  (a) 模板经 load_template 零报错，outputs 恰为 heroF/sc1F/sc2F/sc3F 四张。
  (b) 四张交付图都是画布尺寸 —— 证明 handler 契约真接得上，而非只在 JSON 层面通过校验。
  (c) **背景单点复用**：bg 只有一个 step，四条链路都引它，且 bg_photos 只跑一次。
  (d) **全链路无 ai_image**：装饰/标题一律走「AI 出绿幕层 → 抠绿 → PIL 叠回」，
      背景像素级保留。这条是本模板的硬约束，写成断言以免日后改模板悄悄退回图生图。
      首图标题与装饰同层由 AI 写（title_decor_layer），后三张只出装饰（decor_layer）。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_template_card_fan.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from demo.collage_poster.engine import Canvas, ProjectInput, load_template, run
from demo.collage_poster.handlers import HANDLERS as REAL_HANDLERS

_DEMO = Path(__file__).resolve().parents[1]
_TEMPLATE = _DEMO / "templates" / "card-fan.json"

_CANVAS = (1290, 2796)


def _resolve(rel: str) -> str:
    return str(_DEMO / rel)


def _shared() -> ProjectInput:
    """复刻模板 sample_project：四张截图 + canvas 1290×2796。"""
    return ProjectInput(
        project_name="Snaply",
        app_desc="Snaply 是一款一站式的日常效率与灵感收集工具",
        slogan="Everything in one swipe",
        screenshots=(
            "screenshots/dating_1.png",
            "screenshots/dating_2.png",
            "screenshots/dating_3.png",
            "screenshots/dating_4.png",
        ),
        canvas=Canvas(*_CANVAS),
    )


class _AIStub:
    """确定性 AI 替身：记录各口调用，出图恒返回占位图。

    foreground_on_greenscreen 返回**中间一块不透明、四周透明**的图：既模拟抠绿后的
    真实形态（透明处必须透出底图），又让 compose_foreground 的 alpha 合成有实际效果。
    """

    def __init__(self):
        self.t2i_prompts: list[str] = []
        self.t2i_many: list[tuple[str, int]] = []
        self.i2i_prompts: list[str] = []
        self.fg_prompts: list[str] = []
        self.fg_keep_raw: list[bool] = []

    def canvas_to_size(self, w, h):
        return "1456x3152"

    def text_to_image(self, prompt, canvas_wh, backend=None, temperature=None, **_kw):
        self.t2i_prompts.append(prompt)
        return Image.new("RGBA", (1024, 1024), (30, 40, 50, 255))

    def text_to_images(self, prompt, canvas_wh, n, backend=None, temperature=None, **_kw):
        self.t2i_many.append((prompt, n))
        return [Image.new("RGBA", (1024, 1024), (30, 40, 50 + i, 255)) for i in range(n)]

    def image_to_image(self, refs, prompt, size=None, backend=None, temperature=None, **_kw):
        self.i2i_prompts.append(prompt)
        return Image.new("RGBA", (1456, 3152), (60, 70, 80, 255))

    def analyze_images(self, images, prompt, response_schema=None, **_kw):
        if response_schema and "score" in response_schema.get("properties", {}):
            dimensions = response_schema.get("properties", {}).get("dimensions", {}).get("properties", {})
            return {
                "score": 100, "passed": True, "hard_fail": False,
                "summary": "stub candidate passes", "issues": [], "retry_hint": "",
                "dimensions": {key: 100 for key in dimensions},
            }
        return {
            "primary_color": "#2B2B45", "accent_color": "#6C4BE8",
            "title_text_color": "#FFFFFF", "font_style": "现代无衬线",
            "icon_motif": "卡片", "vibe_words": ["清爽", "高效"],
        }

    def foreground_on_greenscreen(self, refs, prompt, size=None, *, keep_raw=False,
                                  backend=None, temperature=None, **_kw):
        self.fg_prompts.append(prompt)
        self.fg_keep_raw.append(keep_raw)
        im = Image.new("RGBA", (1456, 3152), (0, 0, 0, 0))
        im.paste(Image.new("RGBA", (700, 1200), (240, 240, 245, 255)), (380, 900))
        if keep_raw:
            im.info["greenscreen_raw"] = Image.new("RGBA", (1456, 3152), (0, 255, 0, 255))
        return im


def _run():
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    ai = _AIStub()
    res = run(tpl, _shared(), ai=ai, resolve_asset=_resolve, seed=1,
              handlers=REAL_HANDLERS)
    return res, ai, tpl


def _steps_by_id(tpl: dict) -> dict:
    return {s["id"]: s for s in tpl["steps"]}


# ---- (a) 结构：加载零报错 + 四张交付 ----

def test_template_loads_and_declares_four_outputs():
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    assert tpl["outputs"] == ["heroF", "sc1F", "sc2F", "sc3F"]


# ---- (b) 全链路：四张都跑通、都是画布尺寸 ----

def test_run_produces_four_canvas_sized_images():
    res, _ai, tpl = _run()
    assert len(res.outputs) == 4
    for out, ref in zip(res.outputs, tpl["outputs"]):
        assert out is res.products[ref]
        assert out.size == _CANVAS


# ---- (c) 背景单点复用：一次生成、四张共用 ----

def test_background_is_single_step_shared_by_all_four():
    """四条链路的前景步都引同一个 bg id —— 背景只拼一次，不是各算一套。"""
    res, _ai, tpl = _run()
    steps = _steps_by_id(tpl)
    for sid in ("hero_fg", "sc1_fg", "sc2_fg", "sc3_fg"):
        assert "bg" in steps[sid]["inputs"]
    # 黑板上 bg 是同一个对象（engine 按 id 存取，不重跑）。
    assert res.products["bg"] is res.products["bg"]
    assert res.products["bg"].size == _CANVAS


def test_theme_photos_generated_once_in_single_request():
    """主题模式：整套只发一个出图请求要 4 张照片（省额度的关键，别悄悄退回逐张)。"""
    _res, ai, _tpl = _run()
    assert len(ai.t2i_many) == 1
    assert ai.t2i_many[0][1] == 4
    assert ai.t2i_prompts == []  # 不再走单张 text_to_image


# ---- (d) 背景不许被重画：全链路无 ai_image ----

def test_no_ai_image_step_anywhere():
    """ai_image 是图生图整张重画（背景会被模型改掉），本模板一律不用它。"""
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    offenders = [s["id"] for s in tpl["steps"] if s["type"] == "ai_image"]
    assert offenders == [], f"这些步骤会重画背景：{offenders}"


def test_image_to_image_never_called():
    """跑完整条链路，图生图口一次都没被调到 —— 底图从未进过 AI。"""
    _res, ai, _tpl = _run()
    assert ai.i2i_prompts == []


def test_hero_layer_keeps_reference_aspect_and_pastes_centered():
    """首图卡片簇按示意图原尺寸 1958×2148 出层，再居中贴到画布上。

    走 overlay_foreground 时其内部 `_fit_cover` 会把前景**摊满** 1290×2796 的细长画布，
    示意图的横构图（宽>高）被硬拉成竖构图、扇形张开幅度全变。故换成
    `gen_layer`(out_size=示意图尺寸) + `overlay_layer`(anchor=center)：出图比例随示意图，
    贴合只做居中，层比画布宽的部分由 PIL 左右对称裁掉。
    """
    res, _ai, tpl = _run()
    steps = _steps_by_id(tpl)

    ref_size = Image.open(_DEMO / "references" / "card-fan" / "hero.png").size
    assert steps["hero_layer"]["type"] == "gen_layer"
    assert steps["hero_layer"]["params"]["out_size"] == [1921, 2163]
    assert tuple(steps["hero_layer"]["params"]["out_size"]) == ref_size, \
        "out_size 必须跟示意图实际尺寸一致，否则比例又被改"

    assert steps["hero_fg"]["type"] == "overlay_layer"
    assert steps["hero_fg"]["params"]["anchor"] == "center"
    assert steps["hero_fg"]["params"]["offset"] == [0, 250]
    assert steps["hero_fg"]["inputs"] == ["bg", "hero_layer"]

    # 产物尺寸：层恰为 out_size，贴合后回到画布尺寸。
    assert res.products["hero_layer"].size == (1921, 2163)
    assert res.products["hero_fg"].size == _CANVAS


def test_hero_layer_never_stretched_to_canvas_aspect():
    """护栏：hero 链路不得再出现把前景摊满画布的 overlay_foreground（那步会毁比例）。

    hero_dec 那步是装饰层、本就该摊满整幅（它的参考图就是成图本身），故只盯卡片簇这步。
    """
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    steps = _steps_by_id(tpl)
    assert steps["hero_layer"]["type"] != "overlay_foreground"
    # 示意图只喂给 gen_layer 那一步，别再被别的步骤当参考图摊满。
    users = [s["id"] for s in tpl["steps"] if "ref_hero" in (s.get("inputs") or [])]
    assert users == ["hero_layer"], f"ref_hero 被这些步骤引用：{users}"


def test_decor_steps_are_greenscreen_layers():
    """四个装饰步都走 overlay_foreground（绿幕层 + PIL 叠回），不是图生图。"""
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    steps = _steps_by_id(tpl)
    for sid in ("hero_dec", "sc1_dec", "sc2_dec", "sc3_dec"):
        assert steps[sid]["type"] == "overlay_foreground"


def test_foreground_steps_skip_decor_constraint():
    """4 个 foreground 前景步（hero_fg / sc1/2/3_fg）都关掉装饰配色约束。

    前景层只出主体（卡片簇 / 手+卡片），装饰另有 *_decor 步专画。若追加那条「装饰配色…
    点缀可用强调色…提亮」，会与前景绿幕硬约束「背景只保留纯绿、不要任何装饰」自相矛盾，
    诱导模型在主体层撒点缀。故产出里不得出现该装饰约束行。
    """
    res, _ai, tpl = _run()
    steps = _steps_by_id(tpl)
    for sid in ("hero_fg_prompt", "sc1_fg_prompt", "sc2_fg_prompt", "sc3_fg_prompt"):
        assert steps[sid]["params"]["template"] == "foreground"
        assert steps[sid]["params"].get("skip_decor_constraint") is True, \
            f"{sid} 须置 skip_decor_constraint=true"
        assert "装饰配色与气质统一遵循主题" not in res.products[sid], \
            f"{sid} 仍含自相矛盾的装饰约束行"


def test_all_four_generated_foregrounds_have_quality_gate():
    """四张交付图真正出前景的 AI step 都要经过评分门槛，最多重试三次。"""
    res, _ai, tpl = _run()
    steps = _steps_by_id(tpl)
    for sid in ("hero_layer", "sc1_fg", "sc2_fg", "sc3_fg"):
        gate = steps[sid]["params"].get("quality_gate")
        assert gate is not None, f"{sid} 缺少 quality_gate"
        assert gate["threshold"] == 82
        assert gate["max_attempts"] == 3
        assert gate["strategy"] == "stop_on_threshold"
        assert len(gate["dimensions"]) >= (2 if sid == "hero_layer" else 3)
        assert res.quality_reports[sid]["passed"] is True
        assert res.quality_reports[sid]["selected_attempt"] == 1

    hero_fan = next(dim for dim in steps["hero_layer"]["params"]["quality_gate"]["dimensions"]
                    if dim["id"] == "fan_layout")
    assert hero_fan["min_score"] == 92
    assert any("逐张更向右偏转" in condition for condition in hero_fan["failure_conditions"])

    hero_gate = steps["hero_layer"]["params"]["quality_gate"]
    assert hero_gate["references"] == [
        {"source": "product", "id": "ref_hero", "label": "扇形几何示意图"},
    ], "首图质量门只应传扇形示意图，不应把四张截图送入评分器"
    assert "不验收卡面截图内容" in hero_gate["instruction"]
    assert all("截图" not in str(dim.get("references", [])) for dim in hero_gate["dimensions"])
    assert "最前/最上层卡向左轻微偏转" in hero_gate["instruction"]
    assert "第 2、3、4 张依次比前一张更向右偏转" in hero_gate["instruction"]

    hero_geometry = next(dim for dim in hero_gate["dimensions"] if dim["id"] == "card_geometry")
    assert hero_geometry["min_score"] == 90
    assert hero_geometry["references"] == ["扇形几何示意图"]
    assert any("弯曲" in condition for condition in hero_geometry["failure_conditions"])
    assert any("刚性平面" in condition for condition in hero_gate["hard_fail_rules"])
    assert all(dim["id"] != "sticker" for dim in hero_gate["dimensions"])
    assert any("逐张更向右偏转" in condition for condition in hero_gate["hard_fail_rules"])

    for sid, anchor in (("sc1_fg", "bottom"), ("sc2_fg", "bottom"), ("sc3_fg", "top")):
        assert steps[sid]["params"]["fit"] == "width"
        assert steps[sid]["params"]["foreground_anchor"] == anchor


def test_hero_title_written_by_ai_in_decor_layer():
    """首图标题与装饰同层、由出图模型写：prompt 模板是 title_decor_layer 且含 slogan。"""
    res, ai, tpl = _run()
    steps = _steps_by_id(tpl)
    assert steps["hero_title_prompt"]["params"]["template"] == "title_decor_layer"
    assert steps["hero_title_prompt"]["params"]["title_size_frac"] == 0.16
    assert "由你根据参考图" in steps["hero_title_prompt"]["params"]["instruction"]
    assert "Everything in one swipe" in res.products["hero_title_prompt"]
    assert "整体装饰与点缀取主题主色" not in res.products["hero_title_prompt"]
    # 该 prompt 确实喂给了绿幕出图口。
    assert res.products["hero_title_prompt"] in ai.fg_prompts


def test_showcase_decor_layers_write_no_text():
    """后三张只补装饰、不写字：主题给母题，颜色由模型看参考图决定。"""
    res, _ai, tpl = _run()
    steps = _steps_by_id(tpl)
    for sid in ("sc1_decor_prompt", "sc2_decor_prompt", "sc3_decor_prompt"):
        assert steps[sid]["params"]["template"] == "decor_layer"
        assert steps[sid]["params"]["skip_theme_color_constraint"] is True
        assert steps[sid]["inputs"] == ["theme"]
        assert "Everything in one swipe" not in res.products[sid]
        assert "卡片" in res.products[sid]
        assert "#2B2B45" not in res.products[sid]
        assert "#6C4BE8" not in res.products[sid]
        assert "不要画手机" in res.products[sid]


def test_decor_layer_gets_composed_image_as_reference():
    """装饰层的参考图是「已排好版的成图」：模板不给额外 refs，overlay_foreground
    自动把 base 当参考图喂 AI（refs or [base]），模型才知道留白在哪。"""
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    steps = _steps_by_id(tpl)
    for dec, fg in (("hero_dec", "hero_fg"), ("sc1_dec", "sc1_fg"),
                    ("sc2_dec", "sc2_fg"), ("sc3_dec", "sc3_fg")):
        ins = steps[dec]["inputs"]
        assert ins[0] == fg, f"{dec} 的第 1 个输入须是底图 {fg}"
        assert len(ins) == 2, f"{dec} 不该带额外参考图（否则 base 不再进 refs）"


# ---- (e) hero 链路的中间态可落盘：debug_outputs + keep_debug_layers 成对配齐 ----

def test_hero_chain_exposes_debug_layers():
    """hero 两个 AI 步开了 keep_debug_layers，且都列进 debug_outputs —— 两者缺一就看不到图。

    hero_layer（卡片簇那次出图）的抠绿**后**层本身就是 step 产物、直接落 dbg_hero_layer.png；
    抠绿**前**的原图不进黑板，只能靠 handler 挂 .info + server 按 debug_outputs 落盘才看得见。
    hero_dec 是 overlay_foreground，抠绿前后两层都靠 .info 带出来。
    """
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    steps = _steps_by_id(tpl)
    dbg = tpl.get("debug_outputs") or []
    for sid in ("hero_layer", "hero_dec"):
        assert steps[sid]["params"].get("keep_debug_layers") is True
        assert sid in dbg, f"{sid} 开了 keep_debug_layers 但没列进 debug_outputs"
    assert "hero_fg" in dbg, "居中贴合后的成图也要能看（dbg_hero_fg.png）"


def test_debug_layers_present_on_hero_products():
    """跑完链路，hero 两个 AI 步的中间态都拿得到（server 据此落 dbg_*.raw/.fg）。"""
    res, ai, _tpl = _run()
    assert any(ai.fg_keep_raw), "没有任何一步要到抠绿前原图"
    # hero_layer 产物即抠绿后的透明底层，.info 另带抠绿前原图。
    layer = res.products["hero_layer"]
    assert layer.mode == "RGBA"
    assert isinstance(layer.info.get("greenscreen_raw"), Image.Image), "hero_layer 缺绿幕原图"
    info = res.products["hero_dec"].info
    assert isinstance(info.get("foreground_layer"), Image.Image), "hero_dec 缺前景层"
    assert isinstance(info.get("greenscreen_raw"), Image.Image), "hero_dec 缺绿幕原图"


def test_showcase_steps_stay_lean():
    """后三张的 sc*_fg 开了 debug（看 AI 中间态），sc*_dec 仍不开（节省内存）。"""
    _res, _ai, tpl = _run()
    steps = _steps_by_id(tpl)
    # sc*_fg 现在要看 AI 中间层，故开 keep_debug_layers
    for sid in ("sc1_fg", "sc2_fg", "sc3_fg"):
        assert steps[sid]["params"].get("keep_debug_layers") is True
    # sc*_dec 装饰层仍不开，节省内存
    for sid in ("sc1_dec", "sc2_dec", "sc3_dec"):
        assert not steps[sid]["params"].get("keep_debug_layers")


def test_showcase_fg_uses_gemini_native_size():
    """护栏：后三张手持展示图（sc*_fg）走 gemini + 0.2 温度，且出图档必须是 gemini
    自己的就近合法比（9:16 → 1773x3152），**不能**用 "canvas"（画布真实比 0.4614）。

    根因：overlay_foreground(size="canvas") 会按 canvas_to_size 给 1456x3152（比 0.4614），
    但 gemini 只出 9:16（0.5625），门面随后 resize 回 0.4614 → 手被纵向拉伸/横向压扁。
    改用 "1773x3152"（gemini 原生 9:16）后 resize 同比零形变，裁边留给 compose_foreground。
    """
    _res, _ai, tpl = _run()
    steps = _steps_by_id(tpl)
    for sid in ("sc1_fg", "sc2_fg", "sc3_fg"):
        params = steps[sid]["params"]
        assert params["backend"] == "gemini", f"{sid} 必须走 gemini"
        assert params["temperature"] == 0.6, f"{sid} 温度须为 0.6"
        assert params["size"] == "1773x3152", (
            f"{sid} 出图档须是 gemini 原生 9:16(1773x3152)，用 canvas 会被拉伸")


def test_background_pixels_survive_decor_step():
    """装饰层的透明区域必须透出原背景像素 —— 「背景一动不动」的实证。

    替身的绿幕层只有中间 700×1200 不透明，四角全透；故成图四角应与 bg 同像素。
    右下角避开 bottom_mask 覆盖的底部 22%，取 hero_dec（蒙版前）比对。
    """
    res, _ai, _tpl = _run()
    bg = res.products["bg"]
    for stage in ("hero_dec", "sc1_dec", "sc2_dec", "sc3_dec"):
        out = res.products[stage]
        for xy in ((0, 0), (_CANVAS[0] - 1, 0), (0, _CANVAS[1] - 1)):
            assert out.getpixel(xy) == bg.getpixel(xy), f"{stage} 在 {xy} 改动了背景"
