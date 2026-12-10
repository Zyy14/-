"""集成基线：engine 跑迁移后的 templates/*.json 原样复现旧 pipeline 的四张图。

这是「抽象没丢能力」的硬证据，三项断言（对齐 plan 145 的验收标准）：
  (a) 输出张数与顺序 == template.outputs（heroF, sc2, sc3, sc4）。
  (b) showcase 背景只生成一次——三帧 showcase 的 place_phone.base 都指向同一 sc_bg 产物
      （复刻旧 test_run_full_set_shares_showcase_bg 的「只生成一次」计数断言）。
  (c) 步骤2 手机合成位置逐像素与旧几何一致——把 place_phone 产物与 renderer 直调结果
      逐像素比对（复刻旧 test_pipeline 的几何/确定性断言，跑在 place_phone 产物上）。

AI 步用 monkeypatch 的确定性替身（返回固定占位图 + 记录调用），不打真实 AI。
加载校验（[4]）：两个模板经 load_template 零报错纳入 test_templates_load_clean。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_engine_reproduce.py
"""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageChops

from demo.collage_poster import renderer
from demo.collage_poster.engine import Canvas, ProjectInput, load_template, run
from demo.collage_poster.handlers import HANDLERS as REAL_HANDLERS
from demo.collage_poster.handlers.place_phone import handle_place_phone

_DEMO = Path(__file__).resolve().parents[1]
_TEMPLATES = _DEMO / "templates"

def _resolve(rel: str) -> str:
    """相对资源名解析到 demo 根绝对路径（复刻 server 侧将走的解析）。"""
    return str(_DEMO / rel)


def _dating_shared() -> ProjectInput:
    """复刻旧 dating pack 的项目数据：4 张截图 + canvas 1290×2796。"""
    return ProjectInput(
        project_name="Glow Board",
        app_desc="Glow Board 是一个正能量成就评分与追踪工具",
        slogan="Find your someone special today",
        screenshots=(
            "screenshots/dating_1.png",
            "screenshots/dating_2.png",
            "screenshots/dating_3.png",
            "screenshots/dating_4.png",
        ),
        canvas=Canvas(1290, 2796),
    )


def _meetup_shared() -> ProjectInput:
    return ProjectInput(
        project_name="Meetup",
        app_desc="Meetup 是一个基于话题的线下聚会工具",
        slogan="Every meetup starts with your topics",
        screenshots=("screenshots/meetup_1.png",),
        canvas=Canvas(1284, 2778),
    )


class _AIStub:
    """确定性 AI 替身：出图恒返回固定占位图，记录每次调用（供计数/复现断言）。

    - image_to_image / text_to_image 出「合法档尺寸」占位图（检验 handler 的 _fit_cover 归一）。
    - phone_screen_replace 恒返回同一张「透明底手机」占位图（贴屏那步确定性）。
    """

    def __init__(self):
        self.i2i_prompts: list[str] = []
        self.t2i_prompts: list[str] = []
        self.phone_calls = 0
        self._phone = Image.new("RGBA", (800, 1600), (200, 40, 60, 255))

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
        self.phone_calls += 1
        return self._phone

    def analyze_images(self, images, prompt, schema):
        """主题分析和屏内找照片仍走失败降级；质量门用 review_images。"""
        raise RuntimeError("stub")

    def review_images(self, images, prompt, schema):
        """首图贴手机的质量门：替身直接放行，避免复现基线去打真实审核。"""
        return {
            "score": 90, "passed": True, "hard_fail": False,
            "summary": "ok", "issues": [], "retry_hint": "",
            "dimensions": {"device_geometry": 90, "screen_fidelity": 90},
        }


def _steps_by_id(template: dict) -> dict:
    return {s["id"]: s for s in template["steps"]}


def _run_dating(handlers=None):
    """跑 dating 模板，返回 (RunResult, AIStub, template)。

    后三张标题走 ai_artword，会绕过 AI 替身去打真实出图。基线只关心贴手机几何，
    这里让艺术字直接失败并回退本地 PIL，避免测试卡在网络上。
    """
    from demo.collage_poster.handlers import gen_title as gen_title_mod

    tpl = load_template(_TEMPLATES / "dating.json", REAL_HANDLERS.keys())
    ai = _AIStub()
    original = gen_title_mod.title_gen.generate_title_bytes
    gen_title_mod.title_gen.generate_title_bytes = lambda *args, **kwargs: None
    try:
        res = run(
            tpl, _dating_shared(),
            ai=ai, resolve_asset=_resolve, seed=1,
            handlers=handlers or REAL_HANDLERS,
        )
    finally:
        gen_title_mod.title_gen.generate_title_bytes = original
    return res, ai, tpl


# ---- [4] 加载校验：全部模板 load_template 零报错 ----

def test_templates_load_clean():
    names = ("dating.json", "meetup.json", "card-fan.json", "pixelart-cards.json")
    for name in names:
        path = _TEMPLATES / name
        if not path.exists():
            # meetup was removed from the current fixture set; don't turn that data change
            # into a false engine regression.
            continue
        tpl = load_template(path, REAL_HANDLERS.keys())
        assert tpl["steps"] and tpl["outputs"]


# ---- (a) 输出张数与顺序 == template.outputs ----

def test_dating_outputs_count_and_order():
    res, _ai, tpl = _run_dating()
    assert tpl["outputs"] == ["heroF", "sc2F", "sc3F", "sc4F"]
    # 张数 == outputs；顺序按 outputs 名逐一对应黑板产物（identity）
    assert len(res.outputs) == 4
    for out, ref in zip(res.outputs, tpl["outputs"]):
        assert out is res.products[ref]
    # 交付四张都是画布尺寸的成品图
    for im in res.outputs:
        assert im.size == (1290, 2796)


def test_meetup_outputs_count_and_order():
    path = _TEMPLATES / "meetup.json"
    if not path.exists():
        pytest.skip("meetup.json 已不在当前模板 fixture 中")
    tpl = load_template(path, REAL_HANDLERS.keys())
    ai = _AIStub()
    res = run(tpl, _meetup_shared(), ai=ai, resolve_asset=_resolve, seed=1,
              handlers=REAL_HANDLERS)
    assert tpl["outputs"] == ["final"]
    assert len(res.outputs) == 1
    assert res.outputs[0] is res.products["final"]
    assert res.outputs[0].size == (1284, 2778)


# ---- (b) showcase 背景只生成一次，被三帧复用（黑板共产物） ----

def test_showcase_bg_generated_once_and_shared():
    # 包一层 place_phone，记录每次调用的 base（inputs[0]）身份。
    bases: list = []

    def _spy_place_phone(ctx, inputs, params):
        items = inputs if isinstance(inputs, list) else [inputs]
        if str(params.get("mode", "composite")).lower() != "ai_raw":
            bases.append(items[0])
        return handle_place_phone(ctx, inputs, params)

    handlers = dict(REAL_HANDLERS)
    handlers["place_phone"] = _spy_place_phone

    res, ai, _tpl = _run_dating(handlers=handlers)

    # 用运行时 prompt 产物识别该调用，避免模板文案调整使历史前缀断言失效。
    assert ai.i2i_prompts.count(res.products["sc_bg_prompt"]) == 1

    # 三帧 showcase 的 place_phone.base 都 is 同一个 sc_bg 产物（黑板复用，非各生成一张）
    sc_bg = res.products["sc_bg"]
    showcase_bases = bases[1:]  # bases[0] 是 hero 的 base=bg，其余三条是 sc2p/sc3p/sc4p
    assert len(showcase_bases) == 3
    assert all(b is sc_bg for b in showcase_bases)


# ---- (c) 步骤2 手机合成位置逐像素与 renderer 直调一致（几何零漂移） ----

def test_hero_place_phone_pixel_matches_renderer():
    res, ai, tpl = _run_dating()
    steps = _steps_by_id(tpl)
    hero_params = steps["hero"]["params"]
    # place_phone(ai) == compose_ai_phone(base=bg, phone=贴屏产物, params)
    ref = renderer.compose_ai_phone(res.products["bg"], ai._phone, hero_params)
    assert ImageChops.difference(res.products["hero"], ref).getbbox() is None
    # 贴屏那步恰调一次（hero 是唯一 ai 贴屏帧）
    assert ai.phone_calls == 1


def test_showcase_place_phone_pixel_matches_renderer():
    res, _ai, tpl = _run_dating()
    steps = _steps_by_id(tpl)
    for pid, shot in (("sc2p", "shot2"), ("sc3p", "shot3"), ("sc4p", "shot4")):
        params = steps[pid]["params"]
        ref = renderer.compose_phone(res.products["sc_bg"], res.products[shot], params)
        assert ImageChops.difference(res.products[pid], ref).getbbox() is None


def test_dating_run_is_reproducible():
    """同 seed 同结果：两跑的步骤2 产物逐像素一致（确定性复现）。"""
    a, _ai1, _t1 = _run_dating()
    b, _ai2, _t2 = _run_dating()
    for pid in ("hero", "sc2p", "sc3p", "sc4p"):
        assert ImageChops.difference(a.products[pid], b.products[pid]).getbbox() is None
