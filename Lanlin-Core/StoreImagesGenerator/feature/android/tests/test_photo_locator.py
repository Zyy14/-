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
        self.calls = 0  # 记录 VLM 实调次数，用于验证缓存命中后不再调用

    def generate_content(self, **kwargs):
        self.calls += 1
        if self._raise is not None:
            raise self._raise
        return _FakeResp(self._text)


class _FakeClient:
    def __init__(self, text=None, raise_exc=None):
        self.models = _FakeModels(text, raise_exc)

    @property
    def calls(self):
        return self.models.calls


class _SeqModels:
    """按序返回不同结果的 fake：前 N 次抛异常，之后给正常文本。

    用于验证 429 退避重试——先瞬时失败、后成功。
    """

    def __init__(self, exc, exc_times, then_text):
        self._exc = exc
        self._exc_times = exc_times
        self._then_text = then_text
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        if self.calls <= self._exc_times:
            raise self._exc
        return _FakeResp(self._then_text)


class _SeqClient:
    def __init__(self, exc, exc_times, then_text):
        self.models = _SeqModels(exc, exc_times, then_text)

    @property
    def calls(self):
        return self.models.calls


def _shot(tmp_path, w=400, h=800):
    p = tmp_path / "shot.png"
    Image.new("RGB", (w, h), (200, 200, 200)).save(p)
    return str(p)


def test_box_2d_maps_to_pixels_and_area(tmp_path):
    # box_2d=[ymin,xmin,ymax,xmax] 归一化 0-1000；y→高 x→宽。
    # 这里 [250,100,750,300] 在 400x800 上 → x:(40,120) y:(200,600)。
    text = '{"found": true, "box_2d": [250, 100, 750, 300], "label": "a dog"}'
    loc = locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path), use_cache=False)
    assert loc is not None
    assert loc["box_px"] == (40, 200, 120, 600)
    # 占屏比 = (80 * 400) / (400 * 800) = 0.1
    assert abs(loc["area_frac"] - 0.1) < 1e-6
    assert loc["label"] == "a dog"


def test_not_found_returns_none(tmp_path):
    loc = locate_largest_embedded_photo(_FakeClient('{"found": false}'), _shot(tmp_path), use_cache=False)
    assert loc is None


def test_parse_failure_returns_none(tmp_path):
    loc = locate_largest_embedded_photo(_FakeClient("no json here at all"), _shot(tmp_path), use_cache=False)
    assert loc is None


def test_call_exception_returns_none(tmp_path):
    client = _FakeClient(raise_exc=RuntimeError("boom"))
    assert locate_largest_embedded_photo(client, _shot(tmp_path), use_cache=False) is None


def test_missing_file_returns_none(tmp_path):
    text = '{"found": true, "box_2d": [0, 0, 500, 500], "label": "x"}'
    assert locate_largest_embedded_photo(_FakeClient(text), str(tmp_path / "nope.png"), use_cache=False) is None


def test_degenerate_box_returns_none(tmp_path):
    # 近零面积框（同点）→ 视作未找到。
    text = '{"found": true, "box_2d": [500, 500, 500, 500], "label": "tiny"}'
    assert locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path), use_cache=False) is None


def test_unordered_box_is_sorted(tmp_path):
    # ymax<ymin / xmax<xmin → 自动排序，仍得到正向框。
    text = '{"found": true, "box_2d": [750, 300, 250, 100], "label": "y"}'
    loc = locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path), use_cache=False)
    assert loc is not None
    assert loc["box_px"] == (40, 200, 120, 600)


def test_out_of_range_box_is_clamped(tmp_path):
    # 超过 1000 的坐标被夹紧到画面边界。
    text = '{"found": true, "box_2d": [-50, -50, 1200, 1200], "label": "full"}'
    loc = locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path, 400, 800), use_cache=False)
    assert loc is not None
    assert loc["box_px"] == (0, 0, 400, 800)
    assert abs(loc["area_frac"] - 1.0) < 1e-6


def test_bad_box_shape_returns_none(tmp_path):
    text = '{"found": true, "box_2d": [1, 2, 3], "label": "z"}'
    assert locate_largest_embedded_photo(_FakeClient(text), _shot(tmp_path), use_cache=False) is None


def test_parse_json_helper():
    assert _parse_locate_json('prefix {"a": 1} suffix') == {"a": 1}
    assert _parse_locate_json("nope") is None
    assert _parse_locate_json("{bad json}") is None


# ---- 缓存与重试 ----
# 这些用例把 config.OUTPUT_DIR 指到 tmp_path，避免写进真实 outputs/；缓存键按截图
# 内容哈希，故每个用例用独立 tmp_path 天然互不干扰。


def _isolate_cache(monkeypatch, tmp_path):
    """把定位缓存目录隔离到 tmp_path（cache_manager 从 config.OUTPUT_DIR 派生）。"""
    import config
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")


def test_cache_hit_found_skips_second_vlm_call(monkeypatch, tmp_path):
    # 第一次真调 VLM 拿到框并落盘；第二次同图应命中缓存、不再调 VLM。
    _isolate_cache(monkeypatch, tmp_path)
    text = '{"found": true, "box_2d": [250, 100, 750, 300], "label": "a dog"}'
    client = _FakeClient(text)
    shot = _shot(tmp_path)

    loc1 = locate_largest_embedded_photo(client, shot)
    assert loc1 is not None and loc1["box_px"] == (40, 200, 120, 600)
    assert client.calls == 1

    loc2 = locate_largest_embedded_photo(client, shot)
    assert loc2 == loc1  # 结果一致（含 box_px 为 tuple）
    assert isinstance(loc2["box_px"], tuple)
    assert client.calls == 1  # 命中缓存，未再调 VLM


def test_cache_hit_not_found_skips_second_vlm_call(monkeypatch, tmp_path):
    # 「确认无框」也是确定性结论，应落盘并在二次命中。
    _isolate_cache(monkeypatch, tmp_path)
    client = _FakeClient('{"found": false}')
    shot = _shot(tmp_path)

    assert locate_largest_embedded_photo(client, shot) is None
    assert client.calls == 1
    assert locate_largest_embedded_photo(client, shot) is None
    assert client.calls == 1  # 无框结论同样命中缓存


def test_transient_failure_not_cached(monkeypatch, tmp_path):
    # 瞬时失败（非 429 异常）重试耗尽 → None，但**不落盘**：下次仍会重探。
    _isolate_cache(monkeypatch, tmp_path)
    client = _FakeClient(raise_exc=RuntimeError("boom"))
    shot = _shot(tmp_path)

    assert locate_largest_embedded_photo(client, shot) is None
    calls_after_first = client.calls
    assert calls_after_first >= 2  # 非 429 也走满重试轮次（只是不 sleep）

    # 第二次仍应真调 VLM（缓存里没有这次的失败），调用次数继续增长。
    assert locate_largest_embedded_photo(client, shot) is None
    assert client.calls > calls_after_first


def test_rate_limit_retry_then_success(monkeypatch, tmp_path):
    # 前两次 429、第三次成功：应重试到成功，返回框并落盘。
    monkeypatch.setattr("core.photo_locator.time.sleep", lambda *_: None)
    _isolate_cache(monkeypatch, tmp_path)
    text = '{"found": true, "box_2d": [250, 100, 750, 300], "label": "ok"}'
    client = _SeqClient(RuntimeError("429 RESOURCE_EXHAUSTED"), 2, text)
    shot = _shot(tmp_path)

    loc = locate_largest_embedded_photo(client, shot)
    assert loc is not None and loc["box_px"] == (40, 200, 120, 600)
    assert client.calls == 3  # 两次失败 + 一次成功


def test_cache_invalidated_when_image_changes(monkeypatch, tmp_path):
    # 同路径但内容变了 → 哈希变 → 旧缓存失效，重新调 VLM。
    _isolate_cache(monkeypatch, tmp_path)
    p = tmp_path / "shot.png"
    Image.new("RGB", (400, 800), (200, 200, 200)).save(p)
    text = '{"found": true, "box_2d": [250, 100, 750, 300], "label": "v1"}'
    client = _FakeClient(text)

    locate_largest_embedded_photo(client, str(p))
    assert client.calls == 1
    locate_largest_embedded_photo(client, str(p))
    assert client.calls == 1  # 内容未变，命中缓存

    # 覆写成不同内容（换颜色）→ 哈希变 → 应重探。
    Image.new("RGB", (400, 800), (10, 20, 30)).save(p)
    locate_largest_embedded_photo(client, str(p))
    assert client.calls == 2
