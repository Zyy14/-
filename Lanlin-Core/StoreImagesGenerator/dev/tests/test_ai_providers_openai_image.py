"""core/ai_providers/openai_image.py 的路由/退化/resize 契约测试。"""
import base64
import io

import httpx
import pytest
from PIL import Image

from core.ai_providers import openai_image as oi
from core.ai_providers import relay_pool as rp
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch):
    """避免 RelayPool 的指数退避在测试里真的 sleep，保持测试快且确定。"""
    monkeypatch.setattr(rp.time, "sleep", lambda *_a, **_k: None)


# ---------------------------------------------------------------------------
# _route 分流表
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "wh,expect_pool,expect_size",
    [
        ((1024, 1024), "1k", "1024x1024"),
        ((1024, 1536), "1k", "1024x1536"),
        ((800, 1200), "1k", "1024x1536"),
        ((1290, 2796), "hd", None),
        ((2048, 2048), "hd", None),
    ],
)
def test_route(wh, expect_pool, expect_size):
    pool, size = oi._route(*wh)
    assert pool == expect_pool
    if expect_size is not None:
        assert size == expect_size
    else:
        assert size == oi.canvas_to_size(*wh)


def _png_bytes(w=64, h=64, color=(255, 0, 0)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def _fake_response(images: list[bytes], status_code: int = 200, text: str = "") -> httpx.Response:
    if status_code == 200:
        payload = {"data": [{"b64_json": base64.b64encode(b).decode()} for b in images]}
        return httpx.Response(200, json=payload, request=httpx.Request("POST", "http://x"))
    return httpx.Response(status_code, text=text, request=httpx.Request("POST", "http://x"))


def _setup_creds(monkeypatch, *, pool="1K", n=1):
    for i in range(1, n + 1):
        suffix = "" if i == 1 else f"_{i}"
        monkeypatch.setenv(f"OPENAI_IMAGE_{pool}_API_KEY{suffix}", f"{pool.lower()}-key-{i}")
        monkeypatch.setenv(f"OPENAI_IMAGE_{pool}_API_BASE{suffix}", f"https://{pool.lower()}-{i}.example")
    # .env 里可能还有第 2、3 对真凭据。不删掉的话 HD 失败会换站成功，测不到整池失败。
    for i in range(n + 1, 4):
        suffix = "" if i == 1 else f"_{i}"
        monkeypatch.delenv(f"OPENAI_IMAGE_{pool}_API_KEY{suffix}", raising=False)
        monkeypatch.delenv(f"OPENAI_IMAGE_{pool}_API_BASE{suffix}", raising=False)


def test_1k_and_hd_use_different_credentials(monkeypatch):
    _setup_creds(monkeypatch, pool="1K")
    _setup_creds(monkeypatch, pool="HD")

    seen_auth = []

    def fake_post(self, url, headers=None, **kwargs):
        seen_auth.append(headers.get("Authorization"))
        return _fake_response([_png_bytes(1024, 1024)])

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    oi.generate("a cat", (1024, 1024))
    assert seen_auth[-1] == "Bearer 1k-key-1"

    oi.generate("a cat", (2048, 2048))
    assert seen_auth[-1] == "Bearer hd-key-1"


def test_hd_pool_exhausted_does_not_fall_back_to_1k(monkeypatch):
    """高清池耗尽后直接失败，不再改走 1K 再拉回目标尺寸。

    恢复「HD 失败改打 1K」会让本测试收不到 AIGenerationError，或看到 1K 凭据被调用。
    """
    _setup_creds(monkeypatch, pool="1K")
    _setup_creds(monkeypatch, pool="HD")

    calls = {"hd": 0, "1k": 0}

    def fake_post(self, url, headers=None, **kwargs):
        auth = headers.get("Authorization")
        if auth == "Bearer hd-key-1":
            calls["hd"] += 1
            raise RuntimeError("hd relay down")
        calls["1k"] += 1
        return _fake_response([_png_bytes(1024, 1536)])

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    with pytest.raises(AIGenerationError):
        oi.generate("a cat", (2048, 2048))
    assert calls["hd"] > 0
    assert calls["1k"] == 0


def test_1k_pool_exhausted_does_not_escalate_to_hd(monkeypatch):
    _setup_creds(monkeypatch, pool="1K")
    _setup_creds(monkeypatch, pool="HD")

    hd_called = {"n": 0}

    def fake_post(self, url, headers=None, **kwargs):
        auth = headers.get("Authorization")
        if auth == "Bearer hd-key-1":
            hd_called["n"] += 1
        raise RuntimeError("boom")

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    with pytest.raises(AIGenerationError):
        oi.generate("a cat", (1024, 1024))
    assert hd_called["n"] == 0


def test_moderation_blocked_no_fallback_no_retry(monkeypatch):
    _setup_creds(monkeypatch, pool="1K")
    _setup_creds(monkeypatch, pool="HD")

    call_count = {"n": 0}

    def fake_post(self, url, headers=None, **kwargs):
        call_count["n"] += 1
        return _fake_response([], status_code=400, text="moderation_blocked: nope")

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    with pytest.raises(ModerationBlocked):
        oi.generate("a cat", (1024, 1024))
    assert call_count["n"] == 1


def test_cover_fit_keeps_subject_proportion_when_source_is_square():
    """方图贴进竖框时裁掉两侧，不把像素拉变形。"""
    src = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
    for x in range(30):
        for y in range(100):
            src.putpixel((x, y), (0, 255, 0, 255))
    buf = io.BytesIO()
    src.save(buf, format="PNG")

    covered = Image.open(io.BytesIO(oi._resize_all([buf.getvalue()], (40, 100), fit="cover")[0]))
    stretched = Image.open(io.BytesIO(oi._resize_all([buf.getvalue()], (40, 100))[0]))

    assert covered.size == (40, 100)
    assert covered.getpixel((0, 50))[:3] == (255, 0, 0)
    assert stretched.getpixel((0, 50))[1] > stretched.getpixel((0, 50))[0]


def test_output_resized_to_target(monkeypatch):
    _setup_creds(monkeypatch, pool="1K")

    def fake_post(self, url, headers=None, **kwargs):
        return _fake_response([_png_bytes(1024, 1536)])  # 与 target 不同尺寸

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    data = oi.generate("a cat", (800, 1200))
    im = Image.open(io.BytesIO(data))
    assert im.size == (800, 1200)


# ---------------------------------------------------------------------------
# on_wire_request（191 追加）：collage 门面借它接线调试追踪，缺省不改变行为
# ---------------------------------------------------------------------------


def test_on_wire_request_default_none_is_noop(monkeypatch):
    """缺省不传 on_wire_request：行为与之前完全一致（不因新增形参回归）。"""
    _setup_creds(monkeypatch, pool="1K")
    monkeypatch.setattr(httpx.Client, "post", lambda *a, **k: _fake_response([_png_bytes()]))
    data = oi.generate("a cat", (1024, 1024))
    assert isinstance(data, bytes) and data


def test_on_wire_request_called_before_generations_request(monkeypatch):
    """HD 无参考图仍走 generations：钩子带 json_body，不带文件。"""
    _setup_creds(monkeypatch, pool="HD")
    monkeypatch.setattr(httpx.Client, "post", lambda *a, **k: _fake_response([_png_bytes()]))
    calls = []
    oi.generate("a cat", (2048, 2048), on_wire_request=lambda **kw: calls.append(kw))
    assert len(calls) == 1
    call = calls[0]
    assert call["url"].endswith("/images/generations")
    assert call["credential_index"] == 1
    assert call["attempt"] == 1
    assert call["json_body"]["prompt"] == "a cat"
    assert call.get("form_fields") is None and call.get("file_fields") is None


def test_1k_text_to_image_uses_blank_canvas_edit(monkeypatch):
    """1K 文生图改走图生图：上传同比例空白图，prompt 说明这张图只用来定尺寸。"""
    _setup_creds(monkeypatch, pool="1K")
    captured = {}

    def fake_post(self, url, headers=None, files=None, data=None, **kwargs):
        captured["url"] = url
        captured["prompt"] = (data or {}).get("prompt")
        captured["blank"] = Image.open(io.BytesIO(files[0][1][1])).size
        return _fake_response([_png_bytes(1152, 1536)])

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    data = oi.generate("a red apple on a table", (900, 1200))
    bw, bh = captured["blank"]
    assert captured["url"].endswith("/images/edits")
    assert abs(bw / bh - 900 / 1200) < 0.02
    assert "a red apple on a table" in captured["prompt"]
    assert "blank canvas" in captured["prompt"].lower()
    assert Image.open(io.BytesIO(data)).size == (900, 1200)


def test_1k_portrait_edit_uploads_square_ref_at_portrait_ratio(monkeypatch):
    """1K 图生图跟着上传图的比例走。方图要 1024×1536 时，上传文件本身必须先变成 2:3。"""
    _setup_creds(monkeypatch, pool="1K")
    uploaded = {}

    def fake_post(self, url, headers=None, files=None, **kwargs):
        uploaded["size"] = Image.open(io.BytesIO(files[0][1][1])).size
        return _fake_response([_png_bytes(1024, 1536)])

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    oi.generate("edit", (1024, 1536), ref_images=[Image.new("RGB", (80, 80), (20, 30, 40))])
    w, h = uploaded["size"]
    assert abs(w / h - 1024 / 1536) < 0.02


def test_1k_edit_uploads_reference_at_caller_size_not_official_bucket(monkeypatch):
    """调用方要 900×1200 时，不能收成 1024×1536 再拉扁。上传图按 3:4，成图像素就是 900×1200。"""
    _setup_creds(monkeypatch, pool="1K")
    uploaded = {}

    def fake_post(self, url, headers=None, files=None, data=None, **kwargs):
        uploaded["size"] = Image.open(io.BytesIO(files[0][1][1])).size
        uploaded["form_size"] = (data or {}).get("size")
        return _fake_response([_png_bytes(768, 1024)])

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    data = oi.generate("edit", (900, 1200), ref_images=[Image.new("RGB", (80, 80), (20, 30, 40))])
    uw, uh = uploaded["size"]
    assert abs(uw / uh - 900 / 1200) < 0.02
    assert abs(uw / uh - 1024 / 1536) > 0.05
    assert Image.open(io.BytesIO(data)).size == (900, 1200)


def test_1k_square_edit_uploads_portrait_ref_as_square(monkeypatch):
    """1:1 目标也要把竖图参考铺成方图。原样上传时接口按竖图出图，再拉成方图会把人压扁。"""
    _setup_creds(monkeypatch, pool="1K")
    uploaded = {}

    def fake_post(self, url, headers=None, files=None, **kwargs):
        uploaded["size"] = Image.open(io.BytesIO(files[0][1][1])).size
        return _fake_response([_png_bytes()])

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    oi.generate("edit", (1024, 1024), ref_images=[Image.new("RGB", (80, 120), (20, 30, 40))])
    w, h = uploaded["size"]
    assert abs(w / h - 1) < 0.02
    assert uploaded["size"] != (80, 120)


def test_on_wire_request_called_for_edits_with_ref_images(monkeypatch):
    """带参考图：钩子带 form_fields/file_fields，不带 json_body。"""
    _setup_creds(monkeypatch, pool="1K")
    monkeypatch.setattr(httpx.Client, "post", lambda *a, **k: _fake_response([_png_bytes()]))
    calls = []
    ref = Image.new("RGB", (200, 200), (1, 2, 3))
    oi.generate(
        "edit it", (1024, 1024), ref_images=[ref],
        on_wire_request=lambda **kw: calls.append(kw),
    )
    assert len(calls) == 1
    call = calls[0]
    assert call["url"].endswith("/images/edits")
    assert call.get("json_body") is None
    assert call["form_fields"]["prompt"] == "edit it"
    assert call["file_fields"][0]["field"] == "image[]"


def test_on_wire_request_attempt_increments_across_retries(monkeypatch):
    """同一凭据重试：attempt 逐次递增；切到下一凭据后 credential_index 变化。"""
    _setup_creds(monkeypatch, pool="1K", n=2)
    call_n = {"n": 0}

    def fake_post(self, url, headers=None, **kwargs):
        call_n["n"] += 1
        if call_n["n"] <= 3:
            raise RuntimeError("boom")  # 第 1 对凭据重试到上限（默认 max_retries=2）
        return _fake_response([_png_bytes()])

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    calls = []
    oi.generate("a cat", (1024, 1024), on_wire_request=lambda **kw: calls.append(kw))
    assert [c["credential_index"] for c in calls] == [1, 1, 1, 2]
    assert [c["attempt"] for c in calls] == [1, 2, 3, 1]


# ---------------------------------------------------------------------------
# Portdan 分组模型名：字面 gpt-image-2 会 404 model_not_found，按 size/quality 换成套餐 id
# ---------------------------------------------------------------------------


def _capture_posted_model(monkeypatch):
    """拦截 httpx.Client.post，记下 JSON / multipart 里实际发出的 model。"""
    seen = {}

    def fake_post(self, url, headers=None, json=None, data=None, **kwargs):
        seen["model"] = (json or data or {}).get("model")
        return _fake_response([_png_bytes()])

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    return seen


def test_portdan_hd_base_sends_2k4k_high_model(monkeypatch):
    """HD 画布打 portdan.com 时，不能发 gpt-image-2，要发 2.6 sunburst 高质量套餐名。"""
    monkeypatch.setenv("OPENAI_IMAGE_HD_API_KEY", "hd-key")
    monkeypatch.setenv("OPENAI_IMAGE_HD_API_BASE", "https://portdan.com/v1")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_MODEL", "gpt-image-2")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_QUALITY", "high")
    seen = _capture_posted_model(monkeypatch)
    oi.generate("a cat", (2048, 2048))
    assert seen["model"] == "gpt-image-2.6-sunburst【高质量】"


def test_portdan_hd_medium_quality_sends_2k4k_medium_model(monkeypatch):
    """Portdan 没有 2.6 中质量套餐，quality=medium 的 HD 请求也发 sunburst 高质量。"""
    monkeypatch.setenv("OPENAI_IMAGE_HD_API_KEY", "hd-key")
    monkeypatch.setenv("OPENAI_IMAGE_HD_API_BASE", "https://portdan.com/v1")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_MODEL", "gpt-image-2")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_QUALITY", "medium")
    seen = _capture_posted_model(monkeypatch)
    oi.generate("a cat", (2048, 2048))
    assert seen["model"] == "gpt-image-2.6-sunburst【高质量】"


def test_portdan_1k_base_sends_1k_fast_model(monkeypatch):
    """官方三档尺寸打 portdan.com 时走 1k 快速套餐。"""
    monkeypatch.setenv("OPENAI_IMAGE_1K_API_KEY", "1k-key")
    monkeypatch.setenv("OPENAI_IMAGE_1K_API_BASE", "https://portdan.com/v1")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_MODEL", "gpt-image-2")
    seen = _capture_posted_model(monkeypatch)
    oi.generate("a cat", (1024, 1024))
    assert seen["model"] == "gpt-image-2.6【1k快速】"


def test_non_portdan_base_keeps_configured_model(monkeypatch):
    """其它中转站仍发 OPENAI_IMAGE_MODEL，不套 Portdan 后缀。"""
    _setup_creds(monkeypatch, pool="1K")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_MODEL", "gpt-image-2")
    seen = _capture_posted_model(monkeypatch)
    oi.generate("a cat", (1024, 1024))
    assert seen["model"] == "gpt-image-2"


def test_portdan_keeps_already_suffixed_model(monkeypatch):
    """已经写成 Portdan 套餐名时原样转发，不按 size 再改写成另一档。"""
    monkeypatch.setenv("OPENAI_IMAGE_1K_API_KEY", "1k-key")
    monkeypatch.setenv("OPENAI_IMAGE_1K_API_BASE", "https://portdan.com/v1")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_MODEL", "gpt-image-2.6-sunburst【高质量】")
    seen = _capture_posted_model(monkeypatch)
    oi.generate("a cat", (1024, 1024))
    assert seen["model"] == "gpt-image-2.6-sunburst【高质量】"


def test_portdan_edits_also_rewrites_model(monkeypatch):
    """有参考图走 /images/edits 时同样换套餐名，不能只改 generations。"""
    monkeypatch.setenv("OPENAI_IMAGE_HD_API_KEY", "hd-key")
    monkeypatch.setenv("OPENAI_IMAGE_HD_API_BASE", "https://portdan.com/v1")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_MODEL", "gpt-image-2")
    monkeypatch.setattr(oi.config, "OPENAI_IMAGE_QUALITY", "high")
    seen = _capture_posted_model(monkeypatch)
    ref = Image.new("RGB", (200, 200), (1, 2, 3))
    oi.generate("edit it", (2048, 2048), ref_images=[ref])
    assert seen["model"] == "gpt-image-2.6-sunburst【高质量】"


def test_request_timeout_reads_openai_timeout_config(monkeypatch):
    """teamorouter 等慢站经常 60s+；超时必须跟 config.OPENAI_TIMEOUT，不能写死 300。"""
    monkeypatch.setattr(oi.config, "OPENAI_TIMEOUT", 600.0)
    timeout = oi._request_timeout()
    assert timeout.read == 600.0
    assert timeout.connect == 180.0


def test_generate_passes_configured_timeout_to_httpx(monkeypatch):
    _setup_creds(monkeypatch, pool="1K")
    monkeypatch.setattr(oi.config, "OPENAI_TIMEOUT", 600.0)
    seen = {}

    class CapturingClient(httpx.Client):
        def __init__(self, *args, **kwargs):
            seen["timeout"] = kwargs.get("timeout")
            super().__init__(*args, **kwargs)

        def post(self, url, headers=None, **kwargs):
            return _fake_response([_png_bytes(1024, 1024)])

    monkeypatch.setattr(httpx, "Client", CapturingClient)
    oi.generate("a cat", (1024, 1024))
    assert seen["timeout"].read == 600.0
