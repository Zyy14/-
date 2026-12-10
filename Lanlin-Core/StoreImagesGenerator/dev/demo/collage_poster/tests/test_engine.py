"""engine 执行器单测：喂假 handler 表，只测执行循环的确定性行为。

覆盖：inputs 解析（单 id / id 列表 / 缺 id 报错）、outputs 有序收集、schema 校验
（未注册 type / 前向引用 / outputs 点名不存在 / 重复 id）、seed 传递与派生可复现、
ProjectInput/Canvas 构造校验（缺字段 / 非正 w/h）。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py
"""
from __future__ import annotations

import json
import random
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from demo.collage_poster.engine import (
    Canvas,
    ProjectInput,
    run,
    load_template,
    validate_template,
)
from demo.collage_poster.engine.runner import resolve_inputs
from demo.collage_poster.engine.context import Context
from demo.collage_poster.handlers import HANDLERS as REAL_HANDLERS


# ---- 公共夹具 ----

def _shared() -> ProjectInput:
    return ProjectInput(
        project_name="Glow",
        app_desc="正能量成就追踪",
        slogan="Track every glow moment",
        screenshots=("screenshots/a.png", "screenshots/b.png"),
        canvas=Canvas(1290, 2796),
    )


def _ai_stub():
    return object()


def _resolve_stub(name):
    return f"/assets/{name}"


# 假 handler：把「project_name + 输入 + params + seed」拼成可比对的字符串。
def _h_source(ctx, inputs, params):
    return f"src:{ctx.shared.project_name}"


def _h_single(ctx, inputs, params):
    # 单 id → inputs 是单值（非列表）
    assert not isinstance(inputs, list)
    return f"single({inputs})"


def _h_join(ctx, inputs, params):
    # id 列表 → inputs 是值列表，按序
    assert isinstance(inputs, list)
    return "join(" + ",".join(inputs) + ")"


def _h_seeded(ctx, inputs, params):
    # 用 run-level seed 派生确定性值：同 seed 同结果
    rng = random.Random(ctx.seed)
    return rng.randint(0, 10**9)


KNOWN = {"source", "single", "join", "seeded"}
HANDLERS = {
    "source": _h_source,
    "single": _h_single,
    "join": _h_join,
    "seeded": _h_seeded,
}


# ---- (a) inputs 解析 ----

def test_resolve_inputs_single_id():
    ctx = Context(shared=_shared(), ai=_ai_stub(), resolve_asset=_resolve_stub, seed=1)
    ctx.put("a", "VA")
    step = {"id": "b", "type": "single", "inputs": "a"}
    assert resolve_inputs(step, ctx) == "VA"


def test_resolve_inputs_id_list():
    ctx = Context(shared=_shared(), ai=_ai_stub(), resolve_asset=_resolve_stub, seed=1)
    ctx.put("a", "VA")
    ctx.put("b", "VB")
    step = {"id": "c", "type": "join", "inputs": ["a", "b"]}
    assert resolve_inputs(step, ctx) == ["VA", "VB"]


def test_resolve_inputs_empty():
    ctx = Context(shared=_shared(), ai=_ai_stub(), resolve_asset=_resolve_stub, seed=1)
    step = {"id": "a", "type": "source"}
    assert resolve_inputs(step, ctx) == []


def test_resolve_inputs_missing_id_raises():
    ctx = Context(shared=_shared(), ai=_ai_stub(), resolve_asset=_resolve_stub, seed=1)
    step = {"id": "b", "type": "single", "inputs": "nope"}
    with pytest.raises(ValueError, match="nope"):
        resolve_inputs(step, ctx)


# ---- (b) 端到端跑 + outputs 有序收集 ----

def _template_ok():
    return {
        "steps": [
            {"id": "a", "type": "source"},
            {"id": "b", "type": "single", "inputs": "a"},
            {"id": "c", "type": "join", "inputs": ["a", "b"]},
        ],
        "outputs": ["c", "a"],
    }


def test_run_collects_outputs_in_order():
    res = run(
        _template_ok(), _shared(),
        ai=_ai_stub(), resolve_asset=_resolve_stub, seed=7, handlers=HANDLERS,
    )
    # outputs 顺序严格跟随 template["outputs"] = ["c", "a"]
    assert res.outputs == ["join(src:Glow,single(src:Glow))", "src:Glow"]
    assert res.products["b"] == "single(src:Glow)"


def test_run_unregistered_type_raises():
    tpl = {"steps": [{"id": "a", "type": "ghost"}], "outputs": ["a"]}
    with pytest.raises(ValueError, match="ghost"):
        run(tpl, _shared(), ai=_ai_stub(), resolve_asset=_resolve_stub,
            seed=1, handlers=HANDLERS)


def test_run_duplicate_product_id_raises():
    # handler 侧不会重复 put；此处直接测黑板 put 语义
    ctx = Context(shared=_shared(), ai=_ai_stub(), resolve_asset=_resolve_stub, seed=1)
    ctx.put("a", 1)
    with pytest.raises(ValueError, match="只增不改"):
        ctx.put("a", 2)


# ---- (c) seed 传递与派生可复现 ----

def test_seed_passthrough_and_reproducible():
    tpl = {"steps": [{"id": "s", "type": "seeded"}], "outputs": ["s"]}
    r1 = run(tpl, _shared(), ai=_ai_stub(), resolve_asset=_resolve_stub,
             seed=123, handlers=HANDLERS)
    r2 = run(tpl, _shared(), ai=_ai_stub(), resolve_asset=_resolve_stub,
             seed=123, handlers=HANDLERS)
    assert r1.seed == 123
    assert r1.outputs == r2.outputs  # 同 seed 同结果


def test_seed_derived_when_absent():
    tpl = {"steps": [{"id": "s", "type": "seeded"}], "outputs": ["s"]}
    res = run(tpl, _shared(), ai=_ai_stub(), resolve_asset=_resolve_stub,
              handlers=HANDLERS)
    assert isinstance(res.seed, int) and res.seed >= 0


# ---- (d) schema 校验 ----

def test_validate_ok():
    assert validate_template(_template_ok(), KNOWN) is not None


def test_validate_unknown_type():
    tpl = {"steps": [{"id": "a", "type": "ghost"}], "outputs": ["a"]}
    with pytest.raises(ValueError, match="未注册"):
        validate_template(tpl, KNOWN)


def test_validate_forward_reference():
    tpl = {
        "steps": [
            {"id": "a", "type": "single", "inputs": "b"},  # b 在其后 → 前向引用
            {"id": "b", "type": "source"},
        ],
        "outputs": ["b"],
    }
    with pytest.raises(ValueError, match="前向"):
        validate_template(tpl, KNOWN)


def test_validate_self_reference():
    tpl = {"steps": [{"id": "a", "type": "single", "inputs": "a"}], "outputs": ["a"]}
    with pytest.raises(ValueError, match="前向"):
        validate_template(tpl, KNOWN)


def test_validate_outputs_names_missing_id():
    tpl = {"steps": [{"id": "a", "type": "source"}], "outputs": ["nope"]}
    with pytest.raises(ValueError, match="nope"):
        validate_template(tpl, KNOWN)


def test_validate_duplicate_id():
    tpl = {
        "steps": [
            {"id": "a", "type": "source"},
            {"id": "a", "type": "source"},
        ],
        "outputs": ["a"],
    }
    with pytest.raises(ValueError, match="重复"):
        validate_template(tpl, KNOWN)


def test_load_template_from_file(tmp_path):
    p = tmp_path / "tpl.json"
    p.write_text(json.dumps(_template_ok()), encoding="utf-8")
    tpl = load_template(p, KNOWN)
    assert tpl["outputs"] == ["c", "a"]


# ---- (e) ProjectInput / Canvas 构造校验 ----

def test_canvas_frozen():
    c = Canvas(100, 200)
    with pytest.raises(FrozenInstanceError):
        c.w = 300  # type: ignore[misc]


@pytest.mark.parametrize("w,h", [(0, 100), (100, 0), (-1, 100), (100, -5)])
def test_canvas_non_positive_raises(w, h):
    with pytest.raises(ValueError):
        Canvas(w, h)


def test_canvas_tiles_defaults_to_one_no_drift():
    """不写 tiles 时 tiles==1 且 full_w==w——现有模板逐像素零漂移。"""
    c = Canvas(1290, 2796)
    assert c.tiles == 1
    assert c.full_w == 1290
    assert c.full_w == c.w


def test_canvas_full_w_is_w_times_tiles():
    c = Canvas(1290, 2796, tiles=4)
    assert c.w == 1290  # w 仍是单格宽，语义不变
    assert c.h == 2796  # 分格不改高
    assert c.full_w == 5160


@pytest.mark.parametrize("tiles", [0, -1, "4", 1.5, None, True])
def test_canvas_tiles_invalid_raises(tiles):
    with pytest.raises(ValueError):
        Canvas(1290, 2796, tiles=tiles)


def test_canvas_tiles_frozen():
    c = Canvas(1290, 2796, tiles=4)
    with pytest.raises(FrozenInstanceError):
        c.tiles = 2  # type: ignore[misc]


def test_project_input_frozen():
    pi = _shared()
    with pytest.raises(FrozenInstanceError):
        pi.slogan = "x"  # type: ignore[misc]


def test_project_input_missing_field_raises():
    with pytest.raises(TypeError):
        ProjectInput(  # 缺 canvas
            project_name="a", app_desc="b", slogan="c",
            screenshots=("s.png",),
        )  # type: ignore[call-arg]


@pytest.mark.parametrize("mutate", [
    {"project_name": "  "},
    {"app_desc": ""},
    {"slogan": ""},
    {"screenshots": ()},
    {"screenshots": ("ok.png", "")},
    {"canvas": {"w": 1, "h": 1}},  # 非 Canvas 实例
])
def test_project_input_validation(mutate):
    kwargs = dict(
        project_name="Glow", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=Canvas(10, 20),
    )
    kwargs.update(mutate)
    with pytest.raises(ValueError):
        ProjectInput(**kwargs)


# ---- (f) 用真实 HANDLERS 表跑通一条最小确定性链（无 AI / 无文件） ----

def test_run_minimal_chain_with_real_handlers():
    """真实 HANDLERS 表 + 确定性 build_prompt：跑通 portrait_bg → decorate 两步。"""
    tpl = {
        "steps": [
            {"id": "bg_prompt", "type": "build_prompt",
             "params": {"template": "portrait_bg", "scene": "海边日落"}},
            {"id": "decor_prompt", "type": "build_prompt",
             "params": {"template": "decorate", "instruction": "标题居中"}},
        ],
        "outputs": ["bg_prompt", "decor_prompt"],
    }
    res = run(
        tpl, _shared(),
        ai=_ai_stub(), resolve_asset=_resolve_stub, seed=1, handlers=REAL_HANDLERS,
    )
    bg, decor = res.outputs
    # portrait_bg：含 App 描述、私有场景字段、末尾保脸约束
    assert "海边日落" in bg
    assert bg.startswith("这是一张为如下App制作的竖版上架背景图：正能量成就追踪")
    assert "同一个人" in bg
    # decorate：含 slogan、排布指令、末尾「只加不改」约束
    assert "Track every glow moment" in decor
    assert "标题居中" in decor
    assert "只在原本空白的区域添加" in decor


def test_resolve_layout_dispatches_via_real_handlers(tmp_path):
    """真实 HANDLERS 表含 resolve_layout：load_asset → resolve_layout 最小链跑通。"""
    assert "resolve_layout" in REAL_HANDLERS

    from PIL import Image
    shot = tmp_path / "a.png"
    Image.new("RGBA", (1080, 2340), (10, 20, 30, 255)).save(shot)

    tpl = {
        "steps": [
            {"id": "shot", "type": "load_asset", "inputs": [],
             "params": {"from": "screenshots", "index": 0}},
            {"id": "geom", "type": "resolve_layout", "inputs": "shot",
             "params": {"layout_id": "centered_top"}},
        ],
        "outputs": ["geom"],
    }
    res = run(
        tpl, _shared(),
        ai=_ai_stub(), resolve_asset=lambda name: str(shot), seed=1,
        handlers=REAL_HANDLERS,
    )
    (geom,) = res.outputs
    # 几何真源产出三件套，画布取自 shared.canvas(1290x2796)
    assert geom["layout_id"] == "centered_top"
    assert geom["frame"] == (129, 503, 1032, 2236)
    assert geom["headline_center"] == (645, 234)


def test_analyze_theme_dispatches_via_real_handlers():
    """真实 HANDLERS 表含 analyze_theme：engine 能分派，主题产物被下游 decorate 读到。"""
    assert "analyze_theme" in REAL_HANDLERS

    class _ThemeAI:
        def analyze_images(self, images, prompt, response_schema, *, model=None):
            return {
                "primary_color": "#FF6B9D", "accent_color": "#FFD93D",
                "title_text_color": "#2D2D2D", "font_style": "圆润无衬线",
                "icon_motif": "星光", "vibe_words": ["温暖"],
            }

    tpl = {
        "steps": [
            {"id": "theme", "type": "analyze_theme", "inputs": []},
            {"id": "decor_prompt", "type": "build_prompt",
             "inputs": ["theme"],
             "params": {"template": "decorate", "instruction": "标题居中"}},
        ],
        "outputs": ["theme", "decor_prompt"],
    }
    res = run(
        tpl, _shared(),
        ai=_ThemeAI(), resolve_asset=_resolve_stub, seed=1, handlers=REAL_HANDLERS,
    )
    theme, decor = res.outputs
    # 主题产物落黑板（成功分析非兜底）
    assert theme["primary_color"] == "#FF6B9D"
    assert theme["_fallback"] is False
    # 下游 decorate 读到主题的具体值
    assert "#FF6B9D" in decor
    assert "星光" in decor
    assert "圆润无衬线" in decor
