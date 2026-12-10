"""pick_person handler 单测：固定 seed→选中确定、元信息正确、固化读回不重掷。

池 provider 用 monkeypatch 塞入假池（不打真实 assets 目录），并用假图代替真实文件读取。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_pick_person.py
"""
from __future__ import annotations

import random

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers import pick_person as pp


def _shared() -> ProjectInput:
    return ProjectInput(
        project_name="Glow", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=Canvas(1290, 2796),
    )


def _ctx(seed: int) -> Context:
    return Context(shared=_shared(), ai=object(), resolve_asset=lambda r: r, seed=seed)


@pytest.fixture
def fake_pool(monkeypatch):
    """假女池 8 张、男池 3 张，并把 Image.open 换成按路径产出固定尺寸的假图。"""
    female = [f"/f/{i}.jpg" for i in range(8)]
    male = [f"/m/{i}.jpg" for i in range(3)]

    def _pool(gender):
        return list(female) if gender == "female" else list(male)

    monkeypatch.setattr(pp, "_person_pool", _pool)

    class _FakeOpen:
        def __init__(self, path):
            self.path = path

        def __enter__(self):
            im = Image.new("RGB", (20, 30), (1, 2, 3))
            return im

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(pp.Image, "open", lambda path: _FakeOpen(path))
    return {"female": female, "male": male}


def test_fixed_seed_selects_deterministically(fake_pool):
    im1 = pp.handle_pick_person(_ctx(42), [], {"gender": "female"})
    im2 = pp.handle_pick_person(_ctx(42), [], {"gender": "female"})
    # 同 seed + 同 index（默认 0）→ 选中同一张
    assert im1.info["picked_path"] == im2.info["picked_path"]
    # 与直接用 random.Random("seed|gender|index").choice 一致
    expected = random.Random("42|female|0").choice(fake_pool["female"])
    assert im1.info["picked_path"] == expected


def test_index_diverges_within_same_seed(fake_pool):
    # 同 seed 不同 index：同性别多次挑应互不相同（网格多张模特不撞车）。
    picks = {
        pp.handle_pick_person(_ctx(42), [], {"gender": "female", "index": i}).info["picked_path"]
        for i in range(6)
    }
    # 8 张池、6 次挑，子 rng 各自独立，至少挑出多个不同项（不再恒为同一张）。
    assert len(picks) >= 4


def test_distinct_group_never_reuses_a_person(fake_pool):
    picks = [
        pp.handle_pick_person(_ctx(42), [], {
            "gender": "female", "distinct_group": "dream-board", "index": i,
        }).info["picked_path"]
        for i in range(8)
    ]
    assert len(set(picks)) == 8


def test_distinct_group_rejects_more_people_than_pool(fake_pool):
    with pytest.raises(ValueError, match="无法保证人物不重复"):
        pp.handle_pick_person(_ctx(42), [], {
            "gender": "female", "distinct_group": "dream-board", "index": 8,
        })


def test_meta_fields_correct(fake_pool):
    im = pp.handle_pick_person(_ctx(7), [], {"gender": "male"})
    assert im.mode == "RGBA"
    assert im.info["gender"] == "male"
    assert im.info["seed"] == 7
    assert im.info["picked_path"] in fake_pool["male"]


def test_picked_path_reads_back_without_rng(fake_pool, monkeypatch):
    # 固化选择：不该再调 rng。把 random.Random 打成炸弹，一旦被掷即失败。
    def _boom(*a, **k):
        raise AssertionError("固化读回不应再掷 rng")

    monkeypatch.setattr(pp.random, "Random", _boom)
    im = pp.handle_pick_person(_ctx(1), [], {"gender": "female", "picked_path": "/f/3.jpg"})
    assert im.info["picked_path"] == "/f/3.jpg"
    assert im.info["seed"] == 1


def test_empty_pool_raises(monkeypatch):
    monkeypatch.setattr(pp, "_person_pool", lambda g: [])
    with pytest.raises(ValueError, match="模特池为空"):
        pp.handle_pick_person(_ctx(1), [], {"gender": "female"})
