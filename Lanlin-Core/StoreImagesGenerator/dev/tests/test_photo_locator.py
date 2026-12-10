"""屏内换图新流程·定位：locate_largest_embedded_photo。

194 迁移：VLM 定位改走 core.ai_providers.fallback.analyze_with_fallback（已由
response_schema 约束为合法 dict），mock 对象改为直接 monkeypatch
`core.photo_locator.analyze_with_fallback`，不再模拟 google-genai client/models。
验证 box_2d(0-1000) → 像素映射、占屏比计算、有序/夹紧，以及未找到 / 全站失败 → None。
不触网。
"""
from __future__ import annotations

from PIL import Image

import core.photo_locator as pl
from core.ai_providers.errors import AIGenerationError
from core.photo_locator import locate_largest_embedded_photo


class _FakeAnalyze:
    """按序返回不同结果的 fake analyze_with_fallback。

    - result 非 None：每次调用都返回该 dict（用于「稳定成功」场景）。
    - raise_exc 非 None：每次调用都抛该异常（用于「稳定失败」场景）。
    - seq：[(dict|Exception), ...] 按序弹出，用于「先失败几次再成功」的重试场景。
    """

    def __init__(self, result=None, raise_exc=None, seq=None):
        self._result = result
        self._raise = raise_exc
        self._seq = list(seq) if seq is not None else None
        self.calls = 0

    def __call__(self, *_args, **_kwargs):
        self.calls += 1
        if self._seq is not None:
            item = self._seq.pop(0) if self._seq else self._result
            if isinstance(item, Exception):
                raise item
            return item
        if self._raise is not None:
            raise self._raise
        return self._result


def _shot(tmp_path, w=400, h=800):
    p = tmp_path / "shot.png"
    Image.new("RGB", (w, h), (200, 200, 200)).save(p)
    return str(p)


def test_box_2d_maps_to_pixels_and_area(tmp_path, monkeypatch):
    # box_2d=[ymin,xmin,ymax,xmax] 归一化 0-1000；y→高 x→宽。
    # 这里 [250,100,750,300] 在 400x800 上 → x:(40,120) y:(200,600)。
    fake = _FakeAnalyze({"found": True, "box_2d": [250, 100, 750, 300], "label": "a dog"})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    loc = locate_largest_embedded_photo(None, _shot(tmp_path), use_cache=False)
    assert loc is not None
    assert loc["box_px"] == (40, 200, 120, 600)
    # 占屏比 = (80 * 400) / (400 * 800) = 0.1
    assert abs(loc["area_frac"] - 0.1) < 1e-6
    assert loc["label"] == "a dog"


def test_not_found_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(pl, "analyze_with_fallback", _FakeAnalyze({"found": False}))
    loc = locate_largest_embedded_photo(None, _shot(tmp_path), use_cache=False)
    assert loc is None


def test_missing_box_2d_returns_none(tmp_path, monkeypatch):
    # schema 不强制 box_2d；found=true 但漏给 box_2d 时视作未定位到。
    monkeypatch.setattr(pl, "analyze_with_fallback", _FakeAnalyze({"found": True}))
    loc = locate_largest_embedded_photo(None, _shot(tmp_path), use_cache=False)
    assert loc is None


def test_call_exception_returns_none(tmp_path, monkeypatch):
    fake = _FakeAnalyze(raise_exc=AIGenerationError("全部中转站均失败: boom"))
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    assert locate_largest_embedded_photo(None, _shot(tmp_path), use_cache=False) is None


def test_missing_file_returns_none(tmp_path, monkeypatch):
    fake = _FakeAnalyze({"found": True, "box_2d": [0, 0, 500, 500], "label": "x"})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    assert locate_largest_embedded_photo(None, str(tmp_path / "nope.png"), use_cache=False) is None
    assert fake.calls == 0  # 文件不存在时应短路，不该调 VLM


def test_degenerate_box_returns_none(tmp_path, monkeypatch):
    # 近零面积框（同点）→ 视作未找到。
    fake = _FakeAnalyze({"found": True, "box_2d": [500, 500, 500, 500], "label": "tiny"})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    assert locate_largest_embedded_photo(None, _shot(tmp_path), use_cache=False) is None


def test_unordered_box_is_sorted(tmp_path, monkeypatch):
    # ymax<ymin / xmax<xmin → 自动排序，仍得到正向框。
    fake = _FakeAnalyze({"found": True, "box_2d": [750, 300, 250, 100], "label": "y"})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    loc = locate_largest_embedded_photo(None, _shot(tmp_path), use_cache=False)
    assert loc is not None
    assert loc["box_px"] == (40, 200, 120, 600)


def test_out_of_range_box_is_clamped(tmp_path, monkeypatch):
    # 超过 1000 的坐标被夹紧到画面边界。
    fake = _FakeAnalyze({"found": True, "box_2d": [-50, -50, 1200, 1200], "label": "full"})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    loc = locate_largest_embedded_photo(None, _shot(tmp_path, 400, 800), use_cache=False)
    assert loc is not None
    assert loc["box_px"] == (0, 0, 400, 800)
    assert abs(loc["area_frac"] - 1.0) < 1e-6


def test_bad_box_shape_returns_none(tmp_path, monkeypatch):
    fake = _FakeAnalyze({"found": True, "box_2d": [1, 2, 3], "label": "z"})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    assert locate_largest_embedded_photo(None, _shot(tmp_path), use_cache=False) is None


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
    fake = _FakeAnalyze({"found": True, "box_2d": [250, 100, 750, 300], "label": "a dog"})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    shot = _shot(tmp_path)

    loc1 = locate_largest_embedded_photo(None, shot)
    assert loc1 is not None and loc1["box_px"] == (40, 200, 120, 600)
    assert fake.calls == 1

    loc2 = locate_largest_embedded_photo(None, shot)
    assert loc2 == loc1  # 结果一致（含 box_px 为 tuple）
    assert isinstance(loc2["box_px"], tuple)
    assert fake.calls == 1  # 命中缓存，未再调 VLM


def test_cache_hit_not_found_skips_second_vlm_call(monkeypatch, tmp_path):
    # 「确认无框」也是确定性结论，应落盘并在二次命中。
    _isolate_cache(monkeypatch, tmp_path)
    fake = _FakeAnalyze({"found": False})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    shot = _shot(tmp_path)

    assert locate_largest_embedded_photo(None, shot) is None
    assert fake.calls == 1
    assert locate_largest_embedded_photo(None, shot) is None
    assert fake.calls == 1  # 无框结论同样命中缓存


def test_transient_failure_not_cached(monkeypatch, tmp_path):
    # 瞬时失败（非 429 异常）重试耗尽 → None，但**不落盘**：下次仍会重探。
    _isolate_cache(monkeypatch, tmp_path)
    fake = _FakeAnalyze(raise_exc=AIGenerationError("全部中转站均失败: boom"))
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    shot = _shot(tmp_path)

    assert locate_largest_embedded_photo(None, shot) is None
    calls_after_first = fake.calls
    assert calls_after_first >= 2  # 非 429 也走满重试轮次（只是不 sleep）

    # 第二次仍应真调 VLM（缓存里没有这次的失败），调用次数继续增长。
    assert locate_largest_embedded_photo(None, shot) is None
    assert fake.calls > calls_after_first


def test_rate_limit_retry_then_success(monkeypatch, tmp_path):
    # 前两次 429、第三次成功：应重试到成功，返回框并落盘。
    monkeypatch.setattr(pl.time, "sleep", lambda *_: None)
    _isolate_cache(monkeypatch, tmp_path)
    ok = {"found": True, "box_2d": [250, 100, 750, 300], "label": "ok"}
    fake = _FakeAnalyze(seq=[
        AIGenerationError("429 RESOURCE_EXHAUSTED"),
        AIGenerationError("429 RESOURCE_EXHAUSTED"),
        ok,
    ])
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)
    shot = _shot(tmp_path)

    loc = locate_largest_embedded_photo(None, shot)
    assert loc is not None and loc["box_px"] == (40, 200, 120, 600)
    assert fake.calls == 3  # 两次失败 + 一次成功


def test_cache_invalidated_when_image_changes(monkeypatch, tmp_path):
    # 同路径但内容变了 → 哈希变 → 旧缓存失效，重新调 VLM。
    _isolate_cache(monkeypatch, tmp_path)
    p = tmp_path / "shot.png"
    Image.new("RGB", (400, 800), (200, 200, 200)).save(p)
    fake = _FakeAnalyze({"found": True, "box_2d": [250, 100, 750, 300], "label": "v1"})
    monkeypatch.setattr(pl, "analyze_with_fallback", fake)

    locate_largest_embedded_photo(None, str(p))
    assert fake.calls == 1
    locate_largest_embedded_photo(None, str(p))
    assert fake.calls == 1  # 内容未变，命中缓存

    # 覆写成不同内容（换颜色）→ 哈希变 → 应重探。
    Image.new("RGB", (400, 800), (10, 20, 30)).save(p)
    locate_largest_embedded_photo(None, str(p))
    assert fake.calls == 2


def test_gen_photo_bytes_prefers_openai(tmp_path, monkeypatch):
    ref = tmp_path / "m.png"
    Image.new("RGB", (16, 16), (1, 2, 3)).save(ref)
    captured = {}

    def fake(prompt, target_wh, *, ref_images=None, prefer=None, **_k):
        captured["prefer"] = prefer
        captured["ref_images"] = ref_images
        captured["target_wh"] = target_wh
        captured["fit"] = _k.get("fit")
        return [b"PNG"]

    monkeypatch.setattr(pl, "generate_image_with_fallback", fake)
    out = pl._gen_photo_bytes(None, "m", str(ref), {"index": 1}, "a park", (64, 128))
    assert out == b"PNG"
    assert captured["prefer"] == "openai"
    tw, th = captured["target_wh"]
    assert abs(tw / th - 64 / 128) < 0.02
    assert captured["fit"] == "cover"
    assert captured["ref_images"] and len(captured["ref_images"]) == 1


def test_gen_photo_bytes_does_not_snap_near_square_box_to_1_1(tmp_path, monkeypatch):
    """550×620 比 2:3 更接近正方形。直接拿框像素去路由会要 1024×1024，再拉回框就把人压扁。"""
    from core.ai_providers.openai_image import _route

    ref = tmp_path / "m.png"
    Image.new("RGB", (16, 16), (1, 2, 3)).save(ref)
    captured = {}

    def fake(prompt, target_wh, *, ref_images=None, prefer=None, **_k):
        captured["target_wh"] = target_wh
        captured["fit"] = _k.get("fit")
        return [b"PNG"]

    monkeypatch.setattr(pl, "generate_image_with_fallback", fake)
    pl._gen_photo_bytes(None, "m", str(ref), {"index": 1}, "a park", (550, 620))

    tw, th = captured["target_wh"]
    _pool, size = _route(tw, th)
    assert size != "1024x1024"
    assert abs(tw / th - 550 / 620) < 0.02
    assert captured["fit"] == "cover"


def test_gen_scene_bytes_prefers_openai(monkeypatch):
    captured = {}

    def fake(prompt, target_wh, *, prefer=None, **_k):
        captured["prefer"] = prefer
        captured["target_wh"] = target_wh
        captured["fit"] = _k.get("fit")
        return [b"PNG"]

    monkeypatch.setattr(pl, "generate_image_with_fallback", fake)
    out = pl._gen_scene_bytes(None, "m", {"index": 1}, "a park", (80, 120))
    assert out == b"PNG"
    assert captured["prefer"] == "openai"
    tw, th = captured["target_wh"]
    assert abs(tw / th - 80 / 120) < 0.02
    assert captured["fit"] == "cover"
