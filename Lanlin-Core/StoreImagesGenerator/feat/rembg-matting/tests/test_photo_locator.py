"""屏内换图新流程·定位：locate_largest_embedded_photo。

mock VLM 返回，验证 box_2d(0-1000) → 像素映射、占屏比计算、有序/夹紧，
以及未找到 / 解析失败 / 调用异常 → None。不触网。
"""
from __future__ import annotations

from PIL import Image

from core.photo_locator import locate_largest_embedded_photo, _parse_locate_json


class _FakeResp:
    def __init__(self, text):
        self.text = text


class _FakeModels:
    def __init__(self, text=None, raise_exc=None):
        self._text = text
        self._raise = raise_exc

    def generate_content(self, **kwargs):
        if self._raise is not None:
            raise self._raise
        return _FakeResp(self._text)


class _FakeClient:
    def __init__(self, text=None, raise_exc=None):
        self.models = _FakeModels(text, raise_exc)


def _shot(tmp_path, w=400, h=800):
    p = tmp_path / "shot.png"
    Image.new("RGB", (w, h), (200, 200, 200)).save(p)
    return str(p)


def test_box_2d_maps_to_pixels_and_area(tmp_path):
    # box_2d=[ymin,xmin,ymax,xmax] 归一化 0-1000；y→高 x→宽。
    # 这里 [250,100,750,300] 在 400x800 上 → x:(40,120) y:(200,600)。
    text = '{"found": true, "box_2d": [250, 100, 750, 300], "label": "a dog"}'
    loc = locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path))
    assert loc is not None
    assert loc["box_px"] == (40, 200, 120, 600)
    # 占屏比 = (80 * 400) / (400 * 800) = 0.1
    assert abs(loc["area_frac"] - 0.1) < 1e-6
    assert loc["label"] == "a dog"


def test_not_found_returns_none(tmp_path):
    loc = locate_largest_embedded_photo(_FakeClient('{"found": false}'), _shot(tmp_path))
    assert loc is None


def test_parse_failure_returns_none(tmp_path):
    loc = locate_largest_embedded_photo(_FakeClient("no json here at all"), _shot(tmp_path))
    assert loc is None


def test_call_exception_returns_none(tmp_path):
    client = _FakeClient(raise_exc=RuntimeError("boom"))
    assert locate_largest_embedded_photo(client, _shot(tmp_path)) is None


def test_missing_file_returns_none(tmp_path):
    text = '{"found": true, "box_2d": [0, 0, 500, 500], "label": "x"}'
    assert locate_largest_embedded_photo(_FakeClient(text), str(tmp_path / "nope.png")) is None


def test_degenerate_box_returns_none(tmp_path):
    # 近零面积框（同点）→ 视作未找到。
    text = '{"found": true, "box_2d": [500, 500, 500, 500], "label": "tiny"}'
    assert locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path)) is None


def test_unordered_box_is_sorted(tmp_path):
    # ymax<ymin / xmax<xmin → 自动排序，仍得到正向框。
    text = '{"found": true, "box_2d": [750, 300, 250, 100], "label": "y"}'
    loc = locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path))
    assert loc is not None
    assert loc["box_px"] == (40, 200, 120, 600)


def test_out_of_range_box_is_clamped(tmp_path):
    # 超过 1000 的坐标被夹紧到画面边界。
    text = '{"found": true, "box_2d": [-50, -50, 1200, 1200], "label": "full"}'
    loc = locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path, 400, 800))
    assert loc is not None
    assert loc["box_px"] == (0, 0, 400, 800)
    assert abs(loc["area_frac"] - 1.0) < 1e-6


def test_bad_box_shape_returns_none(tmp_path):
    text = '{"found": true, "box_2d": [1, 2, 3], "label": "z"}'
    assert locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path)) is None


def test_parse_json_helper():
    assert _parse_locate_json('prefix {"a": 1} suffix') == {"a": 1}
    assert _parse_locate_json("nope") is None
    assert _parse_locate_json("{bad json}") is None
