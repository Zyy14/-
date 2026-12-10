from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.stitch_reference import handle_stitch_reference


def _ctx():
    shared = ProjectInput(project_name="P", app_desc="D", slogan="S", screenshots=("a",), canvas=Canvas(10, 20, tiles=5))
    return Context(shared=shared, ai=None, resolve_asset=lambda path: path, seed=1)


def test_stitch_reference_allows_partial_tiles_and_preserves_order():
    red = Image.new("RGBA", (10, 20), (255, 0, 0, 255))
    blue = Image.new("RGBA", (10, 20), (0, 0, 255, 255))
    out = handle_stitch_reference(_ctx(), [red, blue], {})
    assert out.size == (20, 20)
    assert out.getpixel((2, 2))[:3] == (255, 0, 0)
    assert out.getpixel((12, 2))[:3] == (0, 0, 255)
