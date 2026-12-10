"""load_asset handler 单测：from/index 取值、path 取值、缺文件报错、越界报错。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_load_asset.py
"""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.load_asset import handle_load_asset


def _shared(screenshots=("shots/a.png", "shots/b.png")) -> ProjectInput:
    return ProjectInput(
        project_name="Glow",
        app_desc="正能量成就追踪",
        slogan="Track every glow moment",
        screenshots=tuple(screenshots),
        canvas=Canvas(1290, 2796),
    )


def _ctx(tmp_path: Path, shared=None) -> Context:
    # resolve_asset：相对名拼到 tmp_path，模拟真实资源解析。
    return Context(
        shared=shared or _shared(),
        ai=object(),
        resolve_asset=lambda rel: str(tmp_path / rel),
        seed=1,
    )


def _make_png(path: Path, size=(8, 6), color=(10, 20, 30, 255)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", size, color).save(path)


def test_from_index_reads_shared_list_item(tmp_path):
    _make_png(tmp_path / "shots" / "b.png", size=(12, 9))
    ctx = _ctx(tmp_path)
    im = handle_load_asset(ctx, [], {"from": "screenshots", "index": 1})
    assert im.mode == "RGBA"
    assert im.size == (12, 9)


def test_from_index_defaults_to_zero(tmp_path):
    _make_png(tmp_path / "shots" / "a.png", size=(5, 5))
    ctx = _ctx(tmp_path)
    im = handle_load_asset(ctx, [], {"from": "screenshots"})
    assert im.size == (5, 5)


def test_path_reads_fixed_asset(tmp_path):
    _make_png(tmp_path / "phones" / "mockup.png", size=(7, 4))
    ctx = _ctx(tmp_path)
    im = handle_load_asset(ctx, [], {"path": "phones/mockup.png"})
    assert im.mode == "RGBA"
    assert im.size == (7, 4)


def test_missing_file_raises(tmp_path):
    ctx = _ctx(tmp_path)
    with pytest.raises(FileNotFoundError, match="找不到素材"):
        handle_load_asset(ctx, [], {"path": "phones/nope.png"})


def test_index_out_of_range_raises(tmp_path):
    ctx = _ctx(tmp_path)
    with pytest.raises(IndexError, match="越界"):
        handle_load_asset(ctx, [], {"from": "screenshots", "index": 5})


def test_missing_from_and_path_raises(tmp_path):
    ctx = _ctx(tmp_path)
    with pytest.raises(ValueError, match="path 或 params.from"):
        handle_load_asset(ctx, [], {})


def test_from_non_list_field_raises(tmp_path):
    ctx = _ctx(tmp_path)
    with pytest.raises(ValueError, match="不是列表字段"):
        handle_load_asset(ctx, [], {"from": "project_name"})
