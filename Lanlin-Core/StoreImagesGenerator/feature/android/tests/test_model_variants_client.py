# tests/test_model_variants_client.py
"""模特工坊客户端单测：多图解析 + /images/edits 透明 n=3 请求（mock httpx）。"""
from __future__ import annotations

import base64

from PIL import Image
import io

import core.openai_image_client as oic


def _b64_png(color):
    buf = io.BytesIO()
    Image.new("RGBA", (8, 8), color).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def test_parse_all_returns_every_image():
    data = {"data": [{"b64_json": _b64_png((1, 2, 3, 255))},
                     {"b64_json": _b64_png((4, 5, 6, 255))},
                     {"b64_json": _b64_png((7, 8, 9, 255))}]}
    out = oic._parse_images_response_all(data)
    assert len(out) == 3
    assert all(isinstance(b, bytes) for b in out)


def test_parse_all_skips_bad_items():
    data = {"data": [{"b64_json": "!!!notb64!!!"}, {"b64_json": _b64_png((1, 1, 1, 255))}]}
    out = oic._parse_images_response_all(data)
    assert len(out) == 1


def test_variants_posts_edits_opaque_n3(monkeypatch, tmp_path):
    ref = tmp_path / "ref.png"
    Image.new("RGB", (64, 64), (200, 150, 150)).save(ref)

    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY", "sk-test", raising=False)
    captured = {}

    class FakeResp:
        status_code = 200
        text = ""
        def json(self):
            return {"data": [{"b64_json": _b64_png((10, 20, 30, 255))} for _ in range(3)]}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers=None, data=None, files=None):
            captured["url"] = url
            captured["data"] = data
            captured["files_len"] = len(files or [])
            return FakeResp()

    monkeypatch.setattr(oic.httpx, "Client", FakeClient)

    out = oic._openai_generate_model_variants(str(ref), "PROMPT", "1024x1536", n=3)
    assert len(out) == 3
    assert captured["url"].endswith("/images/edits")
    assert captured["data"]["background"] == "opaque"
    assert captured["data"]["n"] == "3"
    assert captured["data"]["size"] == "1024x1536"
    assert captured["files_len"] == 1


def test_request_once_two_refs_uses_image_array_field(monkeypatch, tmp_path):
    """两张参考图必须用 OpenAI 数组字段名 image[]，否则上游报 duplicate_parameter 400。"""
    ref1 = tmp_path / "ref1.png"
    ref2 = tmp_path / "ref2.png"
    Image.new("RGB", (64, 64), (200, 150, 150)).save(ref1)
    Image.new("RGB", (64, 64), (150, 200, 150)).save(ref2)

    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY", "sk-test", raising=False)
    captured = {}

    class FakeResp:
        status_code = 200
        text = ""
        def json(self):
            return {"data": [{"b64_json": _b64_png((10, 20, 30, 255))}]}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers=None, data=None, files=None):
            captured["url"] = url
            captured["files"] = files or []
            return FakeResp()

    monkeypatch.setattr(oic.httpx, "Client", FakeClient)

    oic._request_once("PROMPT", [str(ref1), str(ref2)], background="opaque")
    field_names = {f[0] for f in captured["files"]}
    assert field_names == {"image[]"}
    assert len(captured["files"]) == 2


def test_request_once_single_ref_uses_image_field(monkeypatch, tmp_path):
    """单张参考图沿用 image 字段名（两种渠道都兼容）。"""
    ref = tmp_path / "ref.png"
    Image.new("RGB", (64, 64), (200, 150, 150)).save(ref)

    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY", "sk-test", raising=False)
    captured = {}

    class FakeResp:
        status_code = 200
        text = ""
        def json(self):
            return {"data": [{"b64_json": _b64_png((10, 20, 30, 255))}]}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers=None, data=None, files=None):
            captured["files"] = files or []
            return FakeResp()

    monkeypatch.setattr(oic.httpx, "Client", FakeClient)

    oic._request_once("PROMPT", [str(ref)], background="opaque")
    field_names = {f[0] for f in captured["files"]}
    assert field_names == {"image"}
    assert len(captured["files"]) == 1


def test_variants_no_key_returns_empty(monkeypatch, tmp_path):
    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(ref)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY", "", raising=False)
    assert oic._openai_generate_model_variants(str(ref), "P", "1024x1024") == []


def test_variants_moderation_blocked_no_retry(monkeypatch, tmp_path):
    """内容审核拦截应直接停止，不重试，并写明确原因到 errors_out。"""
    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (200, 150, 150)).save(ref)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY", "sk-test", raising=False)

    calls = {"n": 0}

    class FakeResp:
        status_code = 400
        text = ('{"error":{"message":"Your request was rejected by the safety '
                'system. safety_violations=[sexual].","code":"moderation_blocked"}}')
        def json(self):
            return {}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, *a, **k):
            calls["n"] += 1
            return FakeResp()

    monkeypatch.setattr(oic.httpx, "Client", FakeClient)

    errs: list[str] = []
    out = oic._openai_generate_model_variants(
        str(ref), "P", "1024x1024", n=3, max_retries=2, errors_out=errs
    )
    assert out == []
    assert calls["n"] == 1          # 只请求一次，没有重试
    assert "拦截" in errs[0]


def test_is_moderation_blocked_detects():
    assert oic._is_moderation_blocked('{"code":"moderation_blocked"}')
    assert oic._is_moderation_blocked("rejected by the safety system")
    assert oic._is_moderation_blocked("safety_violations=[sexual]")
    assert not oic._is_moderation_blocked("HTTP 401 Invalid Token")


def test_prepare_ref_downscales_large_image(monkeypatch, tmp_path):
    """大图按最长边压缩；不透明图转 JPEG，分辨率不超过上限。"""
    ref = tmp_path / "big.png"
    Image.new("RGB", (1290, 2796), (180, 120, 90)).save(ref)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_REF_MAX_EDGE", 1024, raising=False)

    content, name, mime = oic._prepare_ref_upload(str(ref))
    with Image.open(io.BytesIO(content)) as im:
        assert max(im.size) == 1024
        assert im.size == (472, 1024)  # 等比，不变形
    assert mime == "image/jpeg" and name.endswith(".jpg")
    assert len(content) < ref.stat().st_size


def test_prepare_ref_keeps_alpha_as_png(monkeypatch, tmp_path):
    """带透明通道的大图压缩后仍是 PNG，保留 alpha。"""
    ref = tmp_path / "big_rgba.png"
    Image.new("RGBA", (2048, 1024), (10, 20, 30, 128)).save(ref)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_REF_MAX_EDGE", 1024, raising=False)

    content, name, mime = oic._prepare_ref_upload(str(ref))
    with Image.open(io.BytesIO(content)) as im:
        assert max(im.size) == 1024
        assert "A" in im.getbands()
    assert mime == "image/png" and name.endswith(".png")


def test_prepare_ref_small_image_untouched(monkeypatch, tmp_path):
    """小于上限的图原样回退，字节与文件名后缀不变。"""
    ref = tmp_path / "small.png"
    Image.new("RGB", (64, 64), (1, 2, 3)).save(ref)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_REF_MAX_EDGE", 1024, raising=False)

    content, name, mime = oic._prepare_ref_upload(str(ref))
    assert content == ref.read_bytes()
    assert name.endswith(".png") and mime == "image/png"


def test_prepare_ref_disabled_returns_original(monkeypatch, tmp_path):
    """上限设 0 关闭压缩，大图也原样上传。"""
    ref = tmp_path / "big.png"
    Image.new("RGB", (2000, 2000), (5, 5, 5)).save(ref)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_REF_MAX_EDGE", 0, raising=False)

    content, _, _ = oic._prepare_ref_upload(str(ref))
    assert content == ref.read_bytes()


# ---------- plan 68：角落模特温度可配 + 锚点数量可配 ----------

def _make_refs(tmp_path, n):
    refs = []
    for i in range(n):
        p = tmp_path / f"m{i}.png"
        Image.new("RGB", (32, 32), (100 + i, 120, 140)).save(p)
        refs.append(str(p))
    return refs


def test_openai_corner_ref_count_configurable(monkeypatch, tmp_path):
    """ChatGPT Image 角落模特：喂给 /images/edits 的锚点张数随 CORNER_MODEL_REF_COUNT。"""
    refs = _make_refs(tmp_path, 3)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY", "sk-test", raising=False)
    monkeypatch.setattr(oic.config, "CORNER_MODEL_REF_COUNT", 3, raising=False)
    captured = {}

    class FakeResp:
        status_code = 200
        text = ""
        def json(self):
            return {"data": [{"b64_json": _b64_png((10, 20, 30, 255))}]}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers=None, data=None, files=None):
            captured["files"] = files or []
            return FakeResp()

    monkeypatch.setattr(oic.httpx, "Client", FakeClient)
    oic._request_once("PROMPT", refs, background="opaque")
    assert len(captured["files"]) == 3
    assert {f[0] for f in captured["files"]} == {"image[]"}


def test_openai_corner_ref_count_default_two(monkeypatch, tmp_path):
    """缺省 CORNER_MODEL_REF_COUNT=2 时锚点仍为 2 张（零漂移）。"""
    refs = _make_refs(tmp_path, 3)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY", "sk-test", raising=False)
    monkeypatch.setattr(oic.config, "CORNER_MODEL_REF_COUNT", 2, raising=False)
    captured = {}

    class FakeResp:
        status_code = 200
        text = ""
        def json(self):
            return {"data": [{"b64_json": _b64_png((10, 20, 30, 255))}]}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers=None, data=None, files=None):
            captured["files"] = files or []
            return FakeResp()

    monkeypatch.setattr(oic.httpx, "Client", FakeClient)
    oic._request_once("PROMPT", refs, background="opaque")
    assert len(captured["files"]) == 2
