"""ai_client 适配层健壮性单测（口子1增强：多凭据轮换 / 参考图压缩 / 退避重试 / moderation）。

全部 monkeypatch 掉真实 HTTP 与 time.sleep，只验确定性逻辑，不打真实 AI。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py
"""
from __future__ import annotations

import base64
import io

import httpx
import pytest
from PIL import Image

from demo.collage_poster import ai_client
from demo.collage_poster.providers import openai_image
from demo.collage_poster.providers import gemini_image


@pytest.fixture(autouse=True)
def _disable_relay_aspect_compat_by_default(monkeypatch):
    """单测不受开发机 .env 中 relay 兼容开关影响；专门用例自行显式开启。"""
    monkeypatch.setattr(ai_client.config, "COLLAGE_OPENAI_RELAY_ASPECT_COMPAT", "off", raising=False)


def _b64_png(w=64, h=48, color=(10, 20, 30, 255)) -> str:
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), color).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


class _Resp:
    """可配置状态码/文本/JSON 的假响应。"""

    def __init__(self, status_code=200, text="", payload=None):
        self.status_code = status_code
        self.text = text
        self._payload = payload if payload is not None else {"data": [{"b64_json": _b64_png()}]}

    def json(self):
        return self._payload


def _install_client(monkeypatch, handler):
    """把 ai_client.httpx.Client 换成调用 handler(url, headers, data, files, json) 的假客户端。

    handler 每次 post 被调用，返回 _Resp 或抛异常；用列表/闭包可编排「首失败后成功」等序列。
    另把 time.sleep 置空避免真实退避等待。records 收集每次调用的 (url, headers, files)。
    """
    records: list[dict] = []

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, data=None, files=None, json=None):
            rec = {"url": url, "headers": headers or {}, "files": files or [],
                   "data": data, "json": json}
            records.append(rec)
            return handler(rec)

    monkeypatch.setattr(openai_image.httpx, "Client", FakeClient)
    monkeypatch.setattr(openai_image.time, "sleep", lambda *_a, **_k: None)
    return records


# ---- (a) 凭据轮换：首个凭据失败切下一个 ----

def test_credential_rotation_first_fails_second_succeeds(monkeypatch):
    """第 1 对凭据持续 500 失败（退避重试耗尽），切到第 2 对后成功返回。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a.example/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "key2", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE_2", "https://b.example/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    def handler(rec):
        if "Bearer key1" in rec["headers"].get("Authorization", ""):
            return _Resp(status_code=500, text="boom")
        return _Resp(status_code=200)

    records = _install_client(monkeypatch, handler)
    out = openai_image._generate("p", size="256x256")

    assert isinstance(out, bytes) and out
    # 第 1 对重试到上限（默认 max_retries=2 → 3 次），再切第 2 对成功。
    key1_calls = [r for r in records if "Bearer key1" in r["headers"]["Authorization"]]
    key2_calls = [r for r in records if "Bearer key2" in r["headers"]["Authorization"]]
    assert len(key1_calls) == 3
    assert len(key2_calls) == 1
    assert key2_calls[0]["url"].startswith("https://b.example/v1")


def test_resolve_credentials_base_fallback_and_order(monkeypatch):
    """只配 KEY_2 不配 BASE_2 → 沿用主 base；顺序恒为 1→2→3；无 key 则空。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "k1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://main/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "k2", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "k3", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE_3", "https://third/v1", raising=False)

    creds = openai_image._resolve_credentials()
    assert creds == [
        ("k1", "https://main/v1"),
        ("k2", "https://main/v1"),   # BASE_2 空 → 沿用主 base
        ("k3", "https://third/v1"),
    ]

    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)
    assert openai_image._resolve_credentials() == []


def test_no_credentials_raises_generation_error(monkeypatch):
    """无任何凭据 → 抛 AIGenerationError（技术失败），信息含「未配置」。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)
    with pytest.raises(ai_client.AIGenerationError, match="未配置"):
        openai_image._generate("p", size="256x256")


# ---- (b) moderation 命中不重试、不换凭据 ----

def test_moderation_blocked_no_retry_no_rotation(monkeypatch):
    """moderation 命中：只调用一次，立刻抛 ModerationBlocked，不重试也不切第 2 对。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "key2", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE_2", "https://b/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    records = _install_client(
        monkeypatch,
        lambda rec: _Resp(status_code=400, text='{"error":{"code":"moderation_blocked"}}'),
    )
    with pytest.raises(ai_client.ModerationBlocked):
        openai_image._generate("p", size="256x256")
    assert len(records) == 1  # 只调一次，无重试/无轮换


def test_moderation_is_subclass_of_ai_client_error():
    """ModerationBlocked / AIGenerationError 均为 AIClientError 且都是 RuntimeError（向后兼容）。"""
    assert issubclass(ai_client.ModerationBlocked, ai_client.AIClientError)
    assert issubclass(ai_client.AIGenerationError, ai_client.AIClientError)
    assert issubclass(ai_client.AIClientError, RuntimeError)


# ---- (c) 可重试错误重试到上限后抛 ----

def test_retryable_error_retries_to_limit_then_raises(monkeypatch):
    """单对凭据持续 500：重试到上限（max_retries=1 → 2 次）后抛 AIGenerationError。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    records = _install_client(monkeypatch, lambda rec: _Resp(status_code=500, text="err"))
    with pytest.raises(ai_client.AIGenerationError):
        openai_image._generate("p", size="256x256", max_retries=1)
    assert len(records) == 2  # max_retries=1 → 首次 + 1 次重试


def test_transport_exception_retried(monkeypatch):
    """httpx 传输异常也走重试：首次抛、第 2 次成功。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    calls = {"n": 0}

    def handler(rec):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("conn reset")
        return _Resp(status_code=200)

    _install_client(monkeypatch, handler)
    out = openai_image._generate("p", size="256x256", max_retries=2)
    assert isinstance(out, bytes) and out
    assert calls["n"] == 2


# ---- (d) 参考图压缩：触发条件与目标尺寸 ----

def test_compress_ref_downscales_when_over_max_edge(monkeypatch):
    """超上限：最长边压到 max_edge，等比缩放，短边同比。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_REF_MAX_EDGE", 1024, raising=False)
    im = Image.new("RGB", (2048, 1024), (1, 2, 3))
    out = openai_image._compress_ref(im)
    assert max(out.size) == 1024
    assert out.size == (1024, 512)


def test_compress_ref_noop_when_within_limit(monkeypatch):
    """未超上限：原样返回同一对象，不缩放。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_REF_MAX_EDGE", 1024, raising=False)
    im = Image.new("RGB", (800, 600), (1, 2, 3))
    assert openai_image._compress_ref(im) is im


def test_compress_ref_disabled_when_zero(monkeypatch):
    """上限设 0 → 关闭压缩，原样返回大图。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_REF_MAX_EDGE", 0, raising=False)
    im = Image.new("RGB", (4000, 3000), (1, 2, 3))
    out = openai_image._compress_ref(im)
    assert out is im


def test_pil_to_upload_compresses_before_upload(monkeypatch):
    """_pil_to_upload 上传前压缩：字段名 image[]，落盘 PNG 尺寸 == 压缩目标。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_REF_MAX_EDGE", 1024, raising=False)
    im = Image.new("RGB", (2048, 1024), (5, 6, 7))
    field, (name, data, mime) = openai_image._pil_to_upload(im, 0)
    assert field == "image[]"
    assert name == "ref_0.png" and mime == "image/png"
    with Image.open(io.BytesIO(data)) as saved:
        assert saved.size == (1024, 512)


# ---- (d2) 参考图透明区铺底：绿幕链路的示意图不能被压成杂色 ----

def _p_mode_with_transparent_border() -> Image.Image:
    """造一张 mode P + transparency 的图，复刻 references/card-fan/*.png 的形态。

    调色板 0 号色是墨绿 (71,112,76) 且被标记为透明——直接 convert("RGB") 会把透明四周
    落成这个不透明墨绿（真实素材的 bug 成因）。中间一块 1 号色不透明红作「前景」。
    """
    im = Image.new("P", (40, 30), 0)
    im.putpalette([71, 112, 76, 200, 30, 40] + [0] * (256 * 3 - 6))
    im.paste(1, (10, 10, 30, 20))
    im.info["transparency"] = 0
    return im


def test_flatten_ref_fills_transparent_area_with_given_bg():
    """带透明区的图：透明处铺成指定纯色，不透明前景像素不动。"""
    out = openai_image._flatten_ref(_p_mode_with_transparent_border(), (0, 255, 0))
    assert out.mode == "RGB"
    assert out.getpixel((2, 2)) == (0, 255, 0)      # 原透明区 → 纯绿
    assert out.getpixel((20, 15)) == (200, 30, 40)  # 前景原样


def test_flatten_ref_opaque_image_untouched():
    """全不透明的图无需铺底，逐像素等于直接 convert("RGB")。"""
    im = Image.new("RGB", (8, 8), (12, 34, 56))
    out = openai_image._flatten_ref(im, (0, 255, 0))
    assert out.mode == "RGB"
    assert out.getpixel((0, 0)) == (12, 34, 56)


def test_relay_aspect_compat_turns_text_to_image_into_blank_carrier_edit(monkeypatch):
    """人工开启兼容后，文生图走 edits，并上传一张与 size 相同的空白首图。"""
    base = "https://compat.example/v1"
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", base, raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)
    monkeypatch.setattr(ai_client.config, "COLLAGE_OPENAI_RELAY_ASPECT_COMPAT", "on", raising=False)

    records = _install_client(monkeypatch, lambda _rec: _Resp())
    openai_image._generate("p", "1456x3152", max_retries=0)
    assert records[0]["url"].endswith("/images/edits")
    assert "Ignore that image completely" in records[0]["data"]["prompt"]
    _field, (_name, data, _mime) = records[0]["files"][0]
    with Image.open(io.BytesIO(data)) as uploaded:
        assert uploaded.size == (1456, 3152)


def test_edit_appends_requested_size_aspect_instruction(monkeypatch):
    """图生图将 size 比例同时写入 prompt，抵消部分 relay 优先读首图比例的行为。"""
    _stub_creds(monkeypatch)
    monkeypatch.setattr(ai_client.config, "COLLAGE_OPENAI_RELAY_ASPECT_COMPAT", "on", raising=False)
    records = _install_client(monkeypatch, lambda _rec: _Resp())
    openai_image._generate("p", "1456x3152", ref_ims=[Image.new("RGB", (200, 400))], max_retries=0)
    assert records[0]["url"].endswith("/images/edits")
    assert records[0]["data"]["prompt"].startswith("p\n\n")
    assert "exact width-to-height ratio" in records[0]["data"]["prompt"]
    assert "1456x3152" in records[0]["data"]["prompt"]


def test_pil_to_upload_without_bg_keeps_historic_behavior():
    """不给 bg（缺省）→ 逐字保持历史：透明区落成调色板残留色，不铺绿。

    钉住这条是为了让「铺绿」是绿幕链路的显式选择，而非全局改掉所有上传口的行为。
    """
    _field, (_n, data, _m) = openai_image._pil_to_upload(_p_mode_with_transparent_border(), 0)
    with Image.open(io.BytesIO(data)) as saved:
        assert saved.convert("RGB").getpixel((2, 2)) == (71, 112, 76)


def test_pil_to_upload_with_bg_flattens_to_pure_green():
    """给 bg=(0,255,0) → 透明区在上传前变纯绿，与 prompt 要求、抠绿判据同一口径。"""
    _field, (_n, data, _m) = openai_image._pil_to_upload(
        _p_mode_with_transparent_border(), 0, bg=ai_client.GREENSCREEN_RGB)
    with Image.open(io.BytesIO(data)) as saved:
        assert saved.convert("RGB").getpixel((2, 2)) == (0, 255, 0)


def test_flattened_green_survives_chroma_key_but_palette_green_does_not():
    """成因实证：墨绿 (71,112,76) 抠不掉，铺成纯绿后能抠掉。

    这正是 bug 的危害——模型若照抄示意图的墨绿底，`_chroma_key_green` 一块都删不掉，
    整幅前景会不透明地盖住背景拼贴。
    """
    murky = Image.new("RGBA", (20, 20), (71, 112, 76, 255))
    assert ai_client._chroma_key_green(murky).getpixel((0, 0))[3] == 255  # 抠不掉
    green = Image.new("RGBA", (20, 20), (0, 255, 0, 255))
    assert ai_client._chroma_key_green(green).getpixel((0, 0))[3] == 0    # 能抠掉


def test_chroma_key_removes_all_green_regardless_of_connectivity():
    """全图抠绿：只要符合绿幕特征就抠掉，不论是否与边缘连通。

    改为全图阈值删绿（不再判断连通域）：外围绿幕、卡面内部的绿色元素都会被抠成透明。
    这是预期行为——card-fan 等模板的 prompt 已约束「元素本身不要用绿色」，避免误抠。
    """
    im = Image.new("RGBA", (200, 300), (0, 255, 0, 255))                  # 外围绿幕
    im.paste(Image.new("RGBA", (120, 200), (230, 230, 240, 255)), (40, 50))  # 卡体
    im.paste(Image.new("RGBA", (20, 20), (0, 255, 0, 255)), (90, 140))    # 卡面正中一块绿

    keyed = ai_client._chroma_key_green(im)
    assert keyed.getpixel((2, 2))[3] == 0        # 外围绿幕：抠掉
    assert keyed.getpixel((100, 150))[3] == 0    # 卡面内部的绿：也抠掉（全图删绿）
    assert keyed.getpixel((100, 60))[3] == 255   # 卡体本身：保留


# ---- (e) 对外三函数签名与返回类型不变 ----

def test_text_to_image_signature_and_return(monkeypatch):
    """text_to_image(prompt, canvas_wh) → RGBA PIL 图；走 /images/generations（无参考图）。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    records = _install_client(monkeypatch, lambda rec: _Resp(status_code=200))
    out = ai_client.text_to_image("背景 prompt", (1284, 2778))
    assert isinstance(out, Image.Image) and out.mode == "RGBA"
    assert records[0]["url"].endswith("/images/generations")
    assert not records[0]["files"]  # 无参考图


def test_generation_trace_records_exact_openai_wire_payload(monkeypatch):
    """落盘 trace 必须保留实际 JSON 字段名，而不是只记录业务侧 size 摘要。"""
    _stub_creds(monkeypatch)
    _install_client(monkeypatch, lambda rec: _Resp(status_code=200))
    token = ai_client.begin_generation_trace()
    try:
        ai_client.text_to_image("wire prompt", (1290, 2796))
        trace = ai_client.end_generation_trace(token)
    except Exception:
        ai_client.end_generation_trace(token)
        raise
    wire = trace[0]["wire_requests"][0]
    assert wire["url"] == "https://a/v1/images/generations"
    assert wire["content_type"] == "application/json"
    assert wire["json"]["model"] == ai_client.config.OPENAI_IMAGE_MODEL
    assert wire["json"]["size"] == "1456x3152"
    assert wire["json"]["n"] == 1
    assert wire["json"]["output_format"] == "png"
    assert "quality" in wire["json"]


def test_edit_trace_records_exact_multipart_field_names(monkeypatch):
    """带参考图的 edit 要记录 data 字段和 image[] 文件字段名。"""
    _stub_creds(monkeypatch)
    _install_client(monkeypatch, lambda rec: _Resp(status_code=200))
    token = ai_client.begin_generation_trace()
    try:
        ai_client.image_to_image(Image.new("RGB", (32, 48)), "edit prompt", size="1456x3152")
        trace = ai_client.end_generation_trace(token)
    except Exception:
        ai_client.end_generation_trace(token)
        raise
    wire = trace[0]["wire_requests"][0]
    assert wire["url"] == "https://a/v1/images/edits"
    assert wire["content_type"] == "multipart/form-data"
    assert wire["form_fields"]["size"] == "1456x3152"
    assert wire["files"][0]["field"] == "image[]"


def test_text_to_images_single_request_n(monkeypatch):
    """text_to_images(prompt, wh, n) → **一次请求**、data.n==n，返回 n 张 RGBA。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    payload = {"data": [{"b64_json": _b64_png(color=(i, i, i, 255))} for i in range(4)]}
    records = _install_client(
        monkeypatch, lambda rec: _Resp(status_code=200, payload=payload))
    out = ai_client.text_to_images("照片 prompt", (1024, 1024), 4)
    assert len(records) == 1  # 一个请求要 4 张，不是发 4 次
    assert records[0]["json"]["n"] == 4
    assert len(out) == 4
    assert all(isinstance(im, Image.Image) and im.mode == "RGBA" for im in out)


def test_text_to_images_returns_fewer_than_n(monkeypatch):
    """上游只给 2 张：如实返回 2 张（补齐交调用方），不报错。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    payload = {"data": [{"b64_json": _b64_png()}, {"b64_json": _b64_png()}]}
    _install_client(monkeypatch, lambda rec: _Resp(status_code=200, payload=payload))
    assert len(ai_client.text_to_images("p", (1024, 1024), 4)) == 2


def test_extract_image_bytes_list_multi(monkeypatch):
    """多图响应逐项解析；坏项跳过；单图取首张的 _extract_image_bytes 行为不变。"""
    payload = {"data": [{"b64_json": _b64_png()}, {"b64_json": "!!bad!!"},
                        {"b64_json": _b64_png()}]}
    items = openai_image._extract_image_bytes_list(payload)
    assert len(items) == 2
    assert openai_image._extract_image_bytes(payload) == items[0]
    assert openai_image._extract_image_bytes({"data": []}) is None


def test_image_to_image_signature_and_return(monkeypatch):
    """image_to_image(ref_ims, prompt, size=None) → RGBA；单张/多张均走 /images/edits。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    records = _install_client(monkeypatch, lambda rec: _Resp(status_code=200))
    single = Image.new("RGBA", (500, 1000), (9, 9, 9, 255))
    out = ai_client.image_to_image(single, "prompt")
    assert isinstance(out, Image.Image) and out.mode == "RGBA"
    assert records[0]["url"].endswith("/images/edits")
    assert [f[0] for f in records[0]["files"]] == ["image[]"]

    records.clear()
    two = [Image.new("RGBA", (500, 1000), (1, 1, 1, 255)),
           Image.new("RGBA", (400, 800), (2, 2, 2, 255))]
    out2 = ai_client.image_to_image(two, "prompt", size="256x256")
    assert isinstance(out2, Image.Image) and out2.mode == "RGBA"
    assert [f[0] for f in records[0]["files"]] == ["image[]", "image[]"]


def test_phone_screen_replace_signature_and_return(monkeypatch):
    """phone_screen_replace(mockup, shot, prompt_extra="") → 抠绿后 RGBA；两张 image[]。"""
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    records = _install_client(monkeypatch, lambda rec: _Resp(status_code=200))
    mockup = Image.new("RGBA", (1280, 972), (0, 0, 0, 0))
    shot = Image.new("RGBA", (1080, 2340), (232, 236, 244, 255))
    out = ai_client.phone_screen_replace(mockup, shot, prompt_extra="轻微暖光")
    assert isinstance(out, Image.Image) and out.mode == "RGBA"
    assert records[0]["url"].endswith("/images/edits")
    assert [f[0] for f in records[0]["files"]] == ["image[]", "image[]"]


def test_foreground_on_greenscreen_signature_and_return(monkeypatch):
    """foreground_on_greenscreen(ref_ims, prompt, size=None) → 抠绿后 RGBA；多张走 image[]。

    prompt 由调用方给全（本函数不拼词）；给了 size 直接透传、未给按首张就近取合法档。
    """
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)

    records = _install_client(monkeypatch, lambda rec: _Resp(status_code=200))
    refs = [Image.new("RGBA", (1290, 2796), (0, 255, 0, 255)),
            Image.new("RGBA", (1080, 2340), (232, 236, 244, 255))]
    out = ai_client.foreground_on_greenscreen(refs, "画一个扇形卡片前景", size="256x256")
    assert isinstance(out, Image.Image) and out.mode == "RGBA"
    assert records[0]["url"].endswith("/images/edits")
    assert [f[0] for f in records[0]["files"]] == ["image[]", "image[]"]
    # relay 兼容关闭时，业务 prompt 保持原样。
    assert records[0]["data"]["prompt"] == "画一个扇形卡片前景"


def test_foreground_on_greenscreen_empty_refs_requires_size(monkeypatch):
    """无参考图时 size 必须显式给（无法从图推断），否则报错。"""
    with pytest.raises(ValueError, match="无参考图时须显式给 size"):
        ai_client.foreground_on_greenscreen([], "p", size=None)


def test_foreground_on_greenscreen_empty_refs_with_size_ok(monkeypatch):
    """无参考图 + 显式给 size：走 /images/generations（纯文生图），仍抠绿。"""
    _stub_creds(monkeypatch)
    fake_out = Image.new("RGB", (512, 512), (0, 255, 0))  # 纯绿，抠完全透明
    buf = io.BytesIO()
    fake_out.save(buf, "PNG")
    monkeypatch.setattr(
        openai_image, "generate",
        lambda prompt, size, ref_ims=None, ref_bg=None: buf.getvalue()
    )
    result = ai_client.foreground_on_greenscreen([], "画贴纸", size="512x512")
    assert result.mode == "RGBA"
    # 纯绿 → 抠完全透明（alpha 通道全 0）
    assert result.getchannel("A").getbbox() is None


def _stub_creds(monkeypatch):
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY", "key1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_BASE", "https://a/v1", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(ai_client.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)


def test_foreground_on_greenscreen_flattens_ref_transparency_to_green(monkeypatch):
    """绿幕出图口：带透明区的示意图上传时透明处已是纯绿（不是调色板残留的墨绿）。"""
    _stub_creds(monkeypatch)
    records = _install_client(monkeypatch, lambda rec: _Resp(status_code=200))
    ai_client.foreground_on_greenscreen(
        [_p_mode_with_transparent_border()], "p", size="256x256")
    (_field, (_name, data, _mime)) = records[0]["files"][0]
    with Image.open(io.BytesIO(data)) as saved:
        assert saved.convert("RGB").getpixel((2, 2)) == (0, 255, 0)


def test_foreground_on_greenscreen_keep_raw_attaches_pre_key_image(monkeypatch):
    """keep_raw=True → 产物 .info 带抠绿**前**的 AI 原图；缺省不带（不白占内存）。"""
    _stub_creds(monkeypatch)
    _install_client(monkeypatch, lambda rec: _Resp(status_code=200))
    ref = Image.new("RGBA", (64, 64), (1, 2, 3, 255))

    plain = ai_client.foreground_on_greenscreen([ref], "p", size="256x256")
    assert "greenscreen_raw" not in plain.info

    kept = ai_client.foreground_on_greenscreen([ref], "p", size="256x256", keep_raw=True)
    raw = kept.info.get("greenscreen_raw")
    assert isinstance(raw, Image.Image) and raw.mode == "RGBA"
    assert raw.size == kept.size


# ---- (h) 门面 backend 分派：默认走 openai，可切 gemini，后处理两边都跑 ----

def _png_bytes(w, h, color=(10, 20, 30, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def test_resolve_backend_default_is_openai(monkeypatch):
    """缺省（未配 COLLAGE_DEFAULT_IMAGE_BACKEND）→ openai provider。"""
    monkeypatch.delattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", raising=False)
    assert ai_client._resolve_backend() is openai_image
    assert ai_client._resolve_backend("gemini") is gemini_image
    assert ai_client._resolve_backend("chatgpt_image") is openai_image
    # 未知名保守回退 openai
    assert ai_client._resolve_backend("unknown_x") is openai_image


def test_resolve_backend_config_default(monkeypatch):
    """配了 COLLAGE_DEFAULT_IMAGE_BACKEND=gemini → 缺省解析到 gemini。"""
    monkeypatch.setattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", "gemini",
                        raising=False)
    assert ai_client._resolve_backend() is gemini_image


def test_text_to_image_default_dispatches_to_openai(monkeypatch):
    """默认后端：text_to_image 调 openai_image.generate（吃 size 字符串），不 resize。"""
    monkeypatch.delattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", raising=False)
    calls = {}

    def _fake(prompt, size, ref_ims=None, ref_bg=None):
        calls["size"] = size
        return _png_bytes(1456, 3152)

    monkeypatch.setattr(openai_image, "generate", _fake)
    out = ai_client.text_to_image("p", (1290, 2796))
    assert isinstance(calls["size"], str) and "x" in calls["size"]  # openai 吃档字符串
    assert out.size == (1456, 3152)  # 门面不 resize（历史行为）


def test_text_to_image_gemini_dispatches_and_resizes(monkeypatch):
    """切 gemini：调 gemini_image.generate（吃 (W,H) 元组），出图后门面 resize 回精确尺寸。"""
    monkeypatch.setattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", "gemini",
                        raising=False)
    calls = {}

    def _fake(prompt, target_wh, ref_ims=None, ref_bg=None, temperature=None):
        calls["target_wh"] = target_wh
        # gemini 返回固定档尺寸（非精确目标），门面须 resize 回精确档字符串对应尺寸。
        return _png_bytes(1152, 2048)

    monkeypatch.setattr(gemini_image, "generate", _fake)
    out = ai_client.text_to_image("p", (1290, 2796))
    # 门面把 canvas_to_size 折出的档字符串解析成 (W,H) 元组喂 gemini
    assert isinstance(calls["target_wh"], tuple) and len(calls["target_wh"]) == 2
    # 门面 resize 回该精确尺寸（= parse(canvas_to_size(1290,2796))）
    assert out.size == ai_client._parse_size(ai_client.canvas_to_size(1290, 2796))
    assert out.mode == "RGBA"


def test_foreground_on_greenscreen_gemini_runs_chroma_key(monkeypatch):
    """切 gemini + 绿幕链路：gemini 出纯绿图 → 门面 resize + 抠绿两步都跑，产物透明。"""
    monkeypatch.setattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", "gemini",
                        raising=False)
    calls = {}

    def _fake(prompt, target_wh, ref_ims=None, ref_bg=None, temperature=None):
        calls["target_wh"] = target_wh
        calls["ref_bg"] = ref_bg
        return _png_bytes(256, 256, color=(0, 255, 0, 255))  # 纯绿

    monkeypatch.setattr(gemini_image, "generate", _fake)
    result = ai_client.foreground_on_greenscreen([], "画贴纸", size="512x512")
    assert calls["target_wh"] == (512, 512)      # 门面把 size 字符串解析成元组喂 gemini
    assert calls["ref_bg"] == ai_client.GREENSCREEN_RGB
    assert result.mode == "RGBA" and result.size == (512, 512)  # resize 回精确尺寸
    assert result.getchannel("A").getbbox() is None             # 抠绿全透明


def test_text_to_images_gemini_aggregates(monkeypatch):
    """切 gemini：text_to_images 调 gemini_image.generate_many（吃元组），resize 回精确尺寸。"""
    monkeypatch.setattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", "gemini",
                        raising=False)
    calls = {}

    def _fake_many(prompt, target_wh, ref_ims=None, n=1, ref_bg=None):
        calls["target_wh"] = target_wh
        calls["n"] = n
        return [_png_bytes(1152, 2048) for _ in range(n)]

    monkeypatch.setattr(gemini_image, "generate_many", _fake_many)
    out = ai_client.text_to_images("p", (1290, 2796), n=3)
    assert calls["n"] == 3 and isinstance(calls["target_wh"], tuple)
    assert len(out) == 3
    exact = ai_client._parse_size(ai_client.canvas_to_size(1290, 2796))
    assert all(im.size == exact for im in out)
