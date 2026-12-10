"""pixelart-cards 模板的结构 + 全链路契约基线（AI 全部走确定性替身，不打真实 AI）。

这条模板的后三张展示图沿用 dating 的编排（resolve_layout → place_phone → gen_title →
decorate_only → ai_image → bottom_mask），但**三张共用同一张截图 shot1**（该项目目前只有
一张截图），靠三套不同 layout + 两种标题引擎拉开差异。故本文件盯三件事：

  (a) 模板经 load_template 零报错，outputs 恰为 heroF/sc1F/sc2F/sc3F 四张。
  (b) 四张交付图都是画布尺寸 —— 证明后三张的 handler 契约（geom 透传、bottom_mask 叠层）
      真接得上，而不是只在 JSON 层面通过校验。
  (c) 后三张 layout 各不相同、且都不是 hero 那条链 —— 共用同一张截图时，「三张不撞」的
      唯一保障就在这里，写成断言以免日后改模板悄悄改回同一个 layout。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_template_pixelart_cards.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from demo.collage_poster.engine import Canvas, ProjectInput, load_template, run
from demo.collage_poster.handlers import HANDLERS as REAL_HANDLERS

_DEMO = Path(__file__).resolve().parents[1]
_TEMPLATE = _DEMO / "templates" / "pixelart-cards.json"


def _resolve(rel: str) -> str:
    return str(_DEMO / rel)


def _shared() -> ProjectInput:
    """复刻模板 sample_project：单张截图 + canvas 1290×2796。"""
    return ProjectInput(
        project_name="Beadly",
        app_desc="Beadly 是一款拼豆/像素画创作工具",
        slogan="Pixel by Pixel, Piece by Piece",
        screenshots=("screenshots/pixelart_1.png",),
        canvas=Canvas(1290, 2796),
    )


class _AIStub:
    """确定性 AI 替身：出图恒返回占位图；抠绿前景返回「三块互不相连的方块」。

    foreground_on_greenscreen 必须返回可被 split_sprites 切成 3 块的透明底图 ——
    gen_cards 拿不到连通域就抛错，替身若返回整块不透明图会假绿。
    """

    def __init__(self):
        self.i2i_prompts: list[str] = []
        self.t2i_prompts: list[str] = []
        self.fg_calls = 0

    def canvas_to_size(self, w, h):
        return "1456x3152"

    def text_to_image(self, prompt, canvas_wh, backend=None, temperature=None, **_kw):
        self.t2i_prompts.append(prompt)
        return Image.new("RGBA", (1456, 3152), (30, 40, 50, 255))

    def image_to_image(self, refs, prompt, size=None, backend=None, temperature=None, **_kw):
        self.i2i_prompts.append(prompt)
        return Image.new("RGBA", (1456, 3152), (60, 70, 80, 255))

    def phone_screen_replace(self, mockup, screenshot, prompt_extra="",
                             backend=None, temperature=None, **_kw):
        return Image.new("RGBA", (800, 1600), (200, 40, 60, 255))

    def foreground_on_greenscreen(self, refs, prompt, size=None, backend=None,
                                  temperature=None, **_kw):
        """三块互不相连的不透明方块（透明底），供 split_sprites 切出 3 张卡。"""
        self.fg_calls += 1
        im = Image.new("RGBA", (1456, 3152), (0, 0, 0, 0))
        block = Image.new("RGBA", (300, 380), (240, 240, 245, 255))
        for x, y in ((100, 600), (560, 600), (1020, 600)):
            im.paste(block, (x, y))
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
        assert out.size == (1290, 2796)


def test_showcase_shares_hero_background():
    """后三张与 hero 共用同一张 bg 产物——背景只生成一次，不重复烧额度。"""
    res, _ai, tpl = _run()
    steps = _steps_by_id(tpl)
    for sid in ("phone", "sc1p", "sc2p", "sc3p"):
        assert steps[sid]["inputs"][0] == "bg"


# ---- (c) 三张展示图靠 layout 拉开差异（共用同一张截图时的唯一保障）----

def test_showcase_layouts_all_distinct():
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    steps = _steps_by_id(tpl)
    layout_ids = [steps[sid]["params"]["layout_id"] for sid in ("sc1g", "sc2g", "sc3g")]
    assert len(set(layout_ids)) == 3, f"后三张 layout 撞了：{layout_ids}"


def test_showcase_titles_are_local_not_ai_written():
    """后三张标题由 gen_title 本地画，配套 decorate_only（绝不让 AI 再写字）。"""
    tpl = load_template(_TEMPLATE, REAL_HANDLERS.keys())
    steps = _steps_by_id(tpl)
    for tid, pid in (("sc1t", "sc1_decor_prompt"),
                     ("sc2t", "sc2_decor_prompt"),
                     ("sc3t", "sc3_decor_prompt")):
        assert steps[tid]["type"] == "gen_title"
        assert steps[pid]["params"]["template"] == "decorate_only"
