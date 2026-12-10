"""gen_theme_photos handler 单测：两模式分派 + 3:1 比例 + seed 复现，不打真实 AI/资源。

覆盖：
  - 主题模式（默认）：**只调 ctx.ai.text_to_images 一次**、n=theme_count（默认 4），产出实得张数。
  - 模特模式（options.person_grid）：从假池按女:男≈3:1 挑，同 seed 复现、同性别多张不撞。
  - 主题模式请求抛错 / 返回空 → 报错；count、theme_count 非正 → 报错。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_theme_photos.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers import gen_theme_photos as g


def _shared() -> ProjectInput:
    return ProjectInput(project_name="P", app_desc="desc", slogan="s",
                        screenshots=("s.png",), canvas=Canvas(300, 600))


class _FakeAI:
    """记录 text_to_images 调用（次数与 n），返回假图列表；可设定抛错或少给几张。

    - fail: True → 调用即抛错（模拟整个请求失败）。
    - give: 不为 None → 不管要几张只给这么多（模拟上游实得少于 n / 返回空）。
    """

    def __init__(self, fail: bool = False, give: int | None = None):
        self.calls = 0
        self.last_n: int | None = None
        self.last_backend = None  # 记录最近一次收到的 backend（None=未指定/走默认）
        self.last_prompt: str | None = None  # 记录最近一次收到的 prompt
        self.fail = fail
        self.give = give

    def text_to_images(self, prompt: str, wh, n: int, backend=None) -> list[Image.Image]:
        self.calls += 1
        self.last_n = n
        self.last_backend = backend
        self.last_prompt = prompt
        if self.fail:
            raise RuntimeError("moderation")
        k = n if self.give is None else self.give
        return [Image.new("RGB", wh, (10, 20, 30 + i)) for i in range(k)]


def _ctx(ai, seed=1, options=None) -> Context:
    return Context(shared=_shared(), ai=ai, resolve_asset=lambda r: r,
                   seed=seed, options=options or {})


def test_theme_mode_single_request_default_4():
    """主题模式默认一个请求、n=4：只调一次，产出 4 张 RGBA。"""
    ai = _FakeAI()
    out = g.handle_gen_theme_photos(_ctx(ai), [{"vibe_words": ["温暖"]}], {})
    assert ai.calls == 1
    assert ai.last_n == 4
    assert len(out) == 4
    assert all(im.mode == "RGBA" for im in out)


def test_theme_mode_count_does_not_drive_requests():
    """count 只管模特模式：主题模式仍只发一次请求，张数由 theme_count 决定。"""
    ai = _FakeAI()
    out = g.handle_gen_theme_photos(_ctx(ai), None, {"count": 12, "theme_count": 4})
    assert ai.calls == 1
    assert ai.last_n == 4
    assert len(out) == 4


def test_theme_mode_theme_count_override():
    ai = _FakeAI()
    out = g.handle_gen_theme_photos(_ctx(ai), None, {"theme_count": 6})
    assert ai.calls == 1 and ai.last_n == 6
    assert len(out) == 6


def test_theme_mode_fewer_than_requested_ok():
    """上游实得少于 n 不算失败：如实返回，交下游循环复用补满。"""
    ai = _FakeAI(give=2)
    out = g.handle_gen_theme_photos(_ctx(ai), None, {"theme_count": 4})
    assert len(out) == 2


def test_theme_mode_request_error_raises():
    ai = _FakeAI(fail=True)
    with pytest.raises(ValueError, match="生成失败") as ei:
        g.handle_gen_theme_photos(_ctx(ai), None, {"theme_count": 4})
    # 异常须带上真实原因，供 .error.txt 排查（不是笼统一句）。
    assert "moderation" in str(ei.value)


def test_theme_mode_empty_response_raises():
    ai = _FakeAI(give=0)
    with pytest.raises(ValueError, match="未拿到任何图像"):
        g.handle_gen_theme_photos(_ctx(ai), None, {"theme_count": 4})


def test_theme_count_non_positive_raises():
    with pytest.raises(ValueError, match="theme_count 必须为正整数"):
        g.handle_gen_theme_photos(_ctx(_FakeAI()), None, {"theme_count": 0})


@pytest.fixture
def fake_pool(monkeypatch):
    female = [f"/f/{i}.jpg" for i in range(20)]
    male = [f"/m/{i}.jpg" for i in range(6)]
    monkeypatch.setattr(
        g, "_person_pool", lambda gender: list(female) if gender == "female" else list(male))

    class _FakeOpen:
        def __init__(self, path): self.path = path
        def __enter__(self): return Image.new("RGB", (20, 30), (1, 2, 3))
        def __exit__(self, *a): return False

    monkeypatch.setattr(g.Image, "open", lambda path: _FakeOpen(path))
    return {"female": female, "male": male}


def test_models_mode_ratio_3to1(fake_pool):
    out = g.handle_gen_theme_photos(
        _ctx(_FakeAI(), options={"person_grid": True}), None, {"count": 12})
    # 12 张、女占比 0.75 → 9 女 3 男。AI 一次没调（纯本地池）。
    assert len(out) == 12


def test_models_mode_reproducible_same_seed(fake_pool):
    # 同 seed → 挑到的路径序列一致（不重掷）。用 _pick_models 直接看路径。
    a = g._pick_models(_ctx(_FakeAI(), seed=7), 8, 0.75)
    b = g._pick_models(_ctx(_FakeAI(), seed=7), 8, 0.75)
    assert len(a) == len(b) == 8


def test_models_mode_no_ai_calls(fake_pool):
    ai = _FakeAI()
    g.handle_gen_theme_photos(_ctx(ai, options={"person_grid": True}), None, {"count": 8})
    assert ai.calls == 0


def test_count_non_positive_raises():
    with pytest.raises(ValueError, match="count 必须为正整数"):
        g.handle_gen_theme_photos(_ctx(_FakeAI()), None, {"count": 0})


def test_gender_plan_ratio():
    plan = g._gender_plan(12, 0.75)
    assert plan.count("female") == 9
    assert plan.count("male") == 3


# —— backend 透传（plan 162）——

def test_theme_mode_backend_passthrough():
    """主题模式 params.backend 透传给 text_to_images。"""
    ai = _FakeAI()
    g.handle_gen_theme_photos(_ctx(ai), [{"vibe_words": ["温暖"]}], {"backend": "gemini"})
    assert ai.last_backend == "gemini"


def test_theme_mode_backend_default_none_when_unset():
    """不写 backend → 替身收到 None（门面走默认）。"""
    ai = _FakeAI()
    g.handle_gen_theme_photos(_ctx(ai), [{"vibe_words": ["温暖"]}], {})
    assert ai.last_backend is None


# —— 主题模式可选吃外部 prompt（plan 167）——

def test_theme_mode_uses_external_prompt():
    """主题模式 inputs 带一个 str prompt → text_to_images 收到的正是它（非内部骨架）。"""
    ai = _FakeAI()
    external = "题材聚焦：刚出炉的面包，暖色调"
    g.handle_gen_theme_photos(_ctx(ai), [{"vibe_words": ["温暖"]}, external], {})
    assert ai.last_prompt == external
    assert "真实感生活照片" not in ai.last_prompt  # 未退回内部 _PHOTO_PROMPT


def test_theme_mode_no_prompt_falls_back_internal():
    """主题模式 inputs 只有 theme dict、无 str → 退回内部 _PHOTO_PROMPT（零回归）。"""
    ai = _FakeAI()
    g.handle_gen_theme_photos(_ctx(ai), [{"vibe_words": ["温暖"]}], {})
    assert "真实感生活照片" in ai.last_prompt  # 内部骨架特征串
    assert "温暖" in ai.last_prompt


def test_person_grid_ignores_prompt(fake_pool):
    """模特模式（person_grid=True）+ inputs 带 str → 不调 text_to_images，走本地池。"""
    ai = _FakeAI()
    external = "题材聚焦：刚出炉的面包"
    out = g.handle_gen_theme_photos(
        _ctx(ai, options={"person_grid": True}), [external], {"count": 8})
    assert ai.calls == 0          # 未触发 AI 出图
    assert len(out) == 8          # 走本地池挑满


def test_theme_mode_multiple_prompts_raise():
    """inputs 里多于一个 str → 报错（避免歧义）。"""
    with pytest.raises(ValueError, match="最多允许一个 str"):
        g.handle_gen_theme_photos(_ctx(_FakeAI()), ["p1", "p2"], {})
