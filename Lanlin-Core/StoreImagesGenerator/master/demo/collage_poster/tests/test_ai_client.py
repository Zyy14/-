"""ai_client 门面单测（191 迁移后）。

191 把 collage 的出图 HTTP 直连/凭据轮换/退避重试/moderation 短路整体收进
`core/ai_providers/`（180/181/182），`demo/collage_poster/providers/{openai_image,
gemini_image}.py` 现在只是薄壳 re-export，`ai_client._dispatch_rgba`/
`_dispatch_rgba_many` 统一调 `core.ai_providers.fallback.generate_image_with_fallback`。

本文件因此分两类：
1. 门面自身的逻辑（backend 解析 / RGBA 归一 / 抠绿 / wire 追踪接线 / 参考图压缩铺底等
   纯函数，这些仍在 `core.ai_providers.openai_image` 里但被 collage 复用）——继续在本文件
   验证，多数 mock `ai_client.generate_image_with_fallback` 而不打真实网络。
2. Provider 内部的凭据轮换 / 退避重试 / relay 比例兼容——已整体搬到
   `core/ai_providers/`，对应覆盖搬到 `tests/test_ai_providers_openai_image.py` /
   `tests/test_ai_providers_gemini_image.py` / `tests/test_ai_providers_fallback.py`，
   本文件不再重复。`COLLAGE_OPENAI_RELAY_ASPECT_COMPAT`（relay 比例兼容开关）随 191 一并
   退休——180 设计统一入口时已明确不继承这个 collage 特有的历史兼容手段（见
   `plans/180-ai-providers-openai-image.md`），本文件因此不再有对应测试。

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


def _b64_png(w=64, h=48, color=(10, 20, 30, 255)) -> str:
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), color).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _png_bytes(w, h, color=(10, 20, 30, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


# ---- (a) 参考图压缩 / 铺底 / multipart 编码：纯函数，191 后仍是 core 的 re-export ----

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


def test_extract_image_bytes_list_multi():
    """多图响应逐项解析；坏项跳过；单图取首张的 _extract_image_bytes 行为不变。"""
    payload = {"data": [{"b64_json": _b64_png()}, {"b64_json": "!!bad!!"},
                        {"b64_json": _b64_png()}]}
    items = openai_image._extract_image_bytes_list(payload)
    assert len(items) == 2
    assert openai_image._extract_image_bytes(payload) == items[0]
    assert openai_image._extract_image_bytes({"data": []}) is None


# ---- (b) 异常类：向后兼容签名不变 ----

def test_moderation_is_subclass_of_ai_client_error():
    """ModerationBlocked / AIGenerationError 均为 AIClientError 且都是 RuntimeError（向后兼容）。"""
    assert issubclass(ai_client.ModerationBlocked, ai_client.AIClientError)
    assert issubclass(ai_client.AIGenerationError, ai_client.AIClientError)
    assert issubclass(ai_client.AIClientError, RuntimeError)


# ---- (c) 抠绿：纯 numpy/scipy 逻辑，与出图 provider 无关 ----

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


# ---- (d) backend 分派：默认走 openai，可切 gemini ----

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


# ---- (e) 门面出图 5 函数：mock 统一入口 generate_image_with_fallback，验参数映射与后处理 ----

class _Calls(list):
    """记录调用参数的 list，额外挂一个可变 state 字典供测试调整返回值/异常。"""


@pytest.fixture
def stub_fallback(monkeypatch):
    """把 `ai_client.generate_image_with_fallback` 换成可控桩：记录调用参数，返回图字节列表。"""
    calls = _Calls()
    state = {"images": None, "exc": None}

    def _fake(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1,
              temperature=None, prefer="gemini", model=None, on_wire_request=None):
        calls.append({
            "prompt": prompt, "target_wh": target_wh, "ref_images": ref_images,
            "ref_bg": ref_bg, "n": n, "temperature": temperature, "prefer": prefer,
            "model": model, "on_wire_request": on_wire_request,
        })
        if state["exc"] is not None:
            raise state["exc"]
        imgs = state["images"]
        if imgs is None:
            w, h = target_wh
            imgs = [_png_bytes(w, h) for _ in range(n)]
        return imgs

    monkeypatch.setattr(ai_client, "generate_image_with_fallback", _fake)
    calls.state = state
    return calls


def test_text_to_image_default_dispatches_to_openai(stub_fallback, monkeypatch):
    """默认后端：text_to_image 走 prefer="openai"，target_wh 为 canvas_to_size 解析结果。"""
    monkeypatch.delattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", raising=False)
    out = ai_client.text_to_image("p", (1290, 2796))
    assert stub_fallback[0]["prefer"] == "openai"
    assert stub_fallback[0]["target_wh"] == ai_client._parse_size(
        ai_client.canvas_to_size(1290, 2796))
    assert isinstance(out, Image.Image) and out.mode == "RGBA"
    assert out.size == stub_fallback[0]["target_wh"]  # 门面不再自己 resize，原样转 RGBA


def test_text_to_image_gemini_dispatches_with_temperature(stub_fallback, monkeypatch):
    """切 gemini：prefer="gemini"，temperature 透传。"""
    monkeypatch.setattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", "gemini",
                        raising=False)
    ai_client.text_to_image("p", (1290, 2796), temperature=0.3)
    assert stub_fallback[0]["prefer"] == "gemini"
    assert stub_fallback[0]["temperature"] == 0.3


def test_text_to_images_single_request_n(stub_fallback):
    """text_to_images(prompt, wh, n) → 一次调用、n 透传，返回 n 张 RGBA。"""
    out = ai_client.text_to_images("照片 prompt", (1024, 1024), 4)
    assert len(stub_fallback) == 1
    assert stub_fallback[0]["n"] == 4
    assert len(out) == 4
    assert all(isinstance(im, Image.Image) and im.mode == "RGBA" for im in out)


def test_text_to_images_returns_fewer_than_n(stub_fallback):
    """上游只给 2 张：如实返回 2 张（补齐交调用方），不报错。"""
    stub_fallback.state["images"] = [_png_bytes(1024, 1024), _png_bytes(1024, 1024)]
    assert len(ai_client.text_to_images("p", (1024, 1024), 4)) == 2


def test_image_to_image_signature_and_return(stub_fallback):
    """image_to_image(ref_ims, prompt, size=None) → RGBA；单张/多张均传 ref_images。"""
    single = Image.new("RGBA", (500, 1000), (9, 9, 9, 255))
    out = ai_client.image_to_image(single, "prompt")
    assert isinstance(out, Image.Image) and out.mode == "RGBA"
    assert stub_fallback[-1]["ref_images"] == [single]

    two = [Image.new("RGBA", (500, 1000), (1, 1, 1, 255)),
           Image.new("RGBA", (400, 800), (2, 2, 2, 255))]
    out2 = ai_client.image_to_image(two, "prompt", size="256x256")
    assert isinstance(out2, Image.Image) and out2.mode == "RGBA"
    assert stub_fallback[-1]["ref_images"] == two
    assert stub_fallback[-1]["target_wh"] == (256, 256)


def test_phone_screen_replace_signature_and_return(stub_fallback):
    """phone_screen_replace(mockup, shot, prompt_extra="") → 抠绿后 RGBA；两张 ref_images。"""
    mockup = Image.new("RGBA", (1280, 972), (0, 0, 0, 0))
    shot = Image.new("RGBA", (1080, 2340), (232, 236, 244, 255))
    # provider 出图假定为纯绿背景，抠绿后应仍是合法 RGBA。
    w, h = ai_client._parse_size(ai_client.canvas_to_size(*mockup.size))
    stub_fallback.state["images"] = [_png_bytes(w, h, color=(0, 255, 0, 255))]
    out = ai_client.phone_screen_replace(mockup, shot, prompt_extra="轻微暖光")
    assert isinstance(out, Image.Image) and out.mode == "RGBA"
    assert stub_fallback[-1]["ref_images"] == [mockup, shot]
    assert stub_fallback[-1]["ref_bg"] == ai_client.GREENSCREEN_RGB
    assert stub_fallback[-1]["model"] is None

    stub_fallback.state["images"] = [_png_bytes(w, h, color=(0, 255, 0, 255))]
    ai_client.phone_screen_replace(
        mockup, shot, backend="gemini", model="gemini-3.1-flash-image",
    )
    assert stub_fallback[-1]["prefer"] == "gemini"
    assert stub_fallback[-1]["model"] == "gemini-3.1-flash-image"


def test_foreground_on_greenscreen_signature_and_return(stub_fallback):
    """foreground_on_greenscreen(ref_ims, prompt, size=None) → 抠绿后 RGBA；prompt 不被拼词。"""
    refs = [Image.new("RGBA", (1290, 2796), (0, 255, 0, 255)),
            Image.new("RGBA", (1080, 2340), (232, 236, 244, 255))]
    stub_fallback.state["images"] = [_png_bytes(256, 256)]
    out = ai_client.foreground_on_greenscreen(refs, "画一个扇形卡片前景", size="256x256")
    assert isinstance(out, Image.Image) and out.mode == "RGBA"
    assert stub_fallback[-1]["ref_images"] == refs
    assert stub_fallback[-1]["prompt"] == "画一个扇形卡片前景"


def test_foreground_on_greenscreen_empty_refs_requires_size(monkeypatch):
    """无参考图时 size 必须显式给（无法从图推断），否则报错。"""
    with pytest.raises(ValueError, match="无参考图时须显式给 size"):
        ai_client.foreground_on_greenscreen([], "p", size=None)


def test_foreground_on_greenscreen_empty_refs_with_size_ok(stub_fallback):
    """无参考图 + 显式给 size：走纯文生图（ref_images=None），仍抠绿。"""
    stub_fallback.state["images"] = [_png_bytes(512, 512, color=(0, 255, 0, 255))]
    result = ai_client.foreground_on_greenscreen([], "画贴纸", size="512x512")
    assert result.mode == "RGBA"
    assert stub_fallback[-1]["ref_images"] is None
    # 纯绿 → 抠完全透明（alpha 通道全 0）
    assert result.getchannel("A").getbbox() is None


def test_foreground_on_greenscreen_flattens_ref_transparency_to_green(stub_fallback):
    """绿幕出图口：带透明区的示意图作为 ref_images 原样透传给统一入口（铺绿在 provider 内部做）。"""
    ref = _p_mode_with_transparent_border()
    ai_client.foreground_on_greenscreen([ref], "p", size="256x256")
    assert stub_fallback[-1]["ref_images"] == [ref]
    assert stub_fallback[-1]["ref_bg"] == ai_client.GREENSCREEN_RGB


def test_foreground_on_greenscreen_keep_raw_attaches_pre_key_image(stub_fallback):
    """keep_raw=True → 产物 .info 带抠绿**前**的 AI 原图；缺省不带（不白占内存）。"""
    ref = Image.new("RGBA", (64, 64), (1, 2, 3, 255))
    stub_fallback.state["images"] = [_png_bytes(256, 256)]

    plain = ai_client.foreground_on_greenscreen([ref], "p", size="256x256")
    assert "greenscreen_raw" not in plain.info

    kept = ai_client.foreground_on_greenscreen([ref], "p", size="256x256", keep_raw=True)
    raw = kept.info.get("greenscreen_raw")
    assert isinstance(raw, Image.Image) and raw.mode == "RGBA"
    assert raw.size == kept.size


def test_dispatch_propagates_moderation_blocked(stub_fallback):
    """统一入口抛 ModerationBlocked → 门面原样向上抛，不吞不降级。"""
    stub_fallback.state["exc"] = ai_client.ModerationBlocked("blocked")
    with pytest.raises(ai_client.ModerationBlocked):
        ai_client.text_to_image("p", (1024, 1024))


def test_dispatch_propagates_generation_error(stub_fallback):
    """统一入口抛 AIGenerationError（全部供应商耗尽）→ 门面原样向上抛。"""
    stub_fallback.state["exc"] = ai_client.AIGenerationError("未配置任何中转站凭据")
    with pytest.raises(ai_client.AIGenerationError):
        ai_client.text_to_image("p", (1024, 1024))


# ---- (f) wire 追踪：接真实 core.ai_providers.openai_image + 假 httpx，验证 hook 落地 ----

class _Resp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self.text = ""
        self._payload = payload if payload is not None else {"data": [{"b64_json": _b64_png()}]}

    def json(self):
        return self._payload


def _install_real_openai_client(monkeypatch, *, pool="HD"):
    """给 core.ai_providers.openai_image 的真实 `_pool(pool)` 配好环境变量凭据，
    并把 httpx.Client.post 换成假实现，让 wire 追踪走真实 `_request_once` 分支。
    """
    import core.ai_providers.openai_image as core_openai_image

    monkeypatch.setenv(f"OPENAI_IMAGE_{pool}_API_KEY", "wire-key")
    monkeypatch.setenv(f"OPENAI_IMAGE_{pool}_API_BASE", "https://a.example/v1")
    monkeypatch.setattr(core_openai_image.httpx.Client, "post",
                        lambda self, url, headers=None, **kw: _Resp())


def test_generation_trace_records_exact_openai_wire_payload(monkeypatch):
    """落盘 trace 必须保留实际 JSON 字段名，而不是只记录业务侧 size 摘要。"""
    _install_real_openai_client(monkeypatch, pool="HD")
    token = ai_client.begin_generation_trace()
    try:
        ai_client.text_to_image("wire prompt", (1290, 2796))
        trace = ai_client.end_generation_trace(token)
    except Exception:
        ai_client.end_generation_trace(token)
        raise
    wire = trace[0]["wire_requests"][0]
    assert wire["url"] == "https://a.example/v1/images/generations"
    assert wire["content_type"] == "application/json"
    assert wire["json"]["model"] == ai_client.config.OPENAI_IMAGE_MODEL
    assert wire["json"]["size"] == "1456x3152"
    assert wire["json"]["n"] == 1
    assert wire["json"]["output_format"] == "png"
    assert "quality" in wire["json"]


def test_edit_trace_records_exact_multipart_field_names(monkeypatch):
    """带参考图的 edit 要记录 data 字段和 image[] 文件字段名。"""
    _install_real_openai_client(monkeypatch, pool="HD")
    token = ai_client.begin_generation_trace()
    try:
        ai_client.image_to_image(Image.new("RGB", (32, 48)), "edit prompt", size="1456x3152")
        trace = ai_client.end_generation_trace(token)
    except Exception:
        ai_client.end_generation_trace(token)
        raise
    wire = trace[0]["wire_requests"][0]
    assert wire["url"] == "https://a.example/v1/images/edits"
    assert wire["content_type"] == "multipart/form-data"
    assert wire["form_fields"]["size"] == "1456x3152"
    assert wire["files"][0]["field"] == "image[]"


def test_generation_trace_gemini_backend_has_no_wire_requests(monkeypatch):
    """gemini 分支不产生 wire_requests（该供应商走 SDK client，非本模块可观测的 HTTP 请求），
    但 trace 条目本身仍应携带 aspect/tier 折算结果。
    """
    def _fake_generate_many(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1,
                            temperature=None, prefer="gemini", model=None, on_wire_request=None):
        w, h = target_wh
        return [_png_bytes(w, h)]

    monkeypatch.setattr(ai_client, "generate_image_with_fallback", _fake_generate_many)
    monkeypatch.setattr(ai_client.config, "COLLAGE_DEFAULT_IMAGE_BACKEND", "gemini",
                        raising=False)
    token = ai_client.begin_generation_trace()
    try:
        ai_client.text_to_image("wire prompt", (1290, 2796))
        trace = ai_client.end_generation_trace(token)
    except Exception:
        ai_client.end_generation_trace(token)
        raise
    assert trace[0]["backend"] == "gemini"
    assert trace[0]["model"] == ai_client.config.GEMINI_IMAGE_MODEL
    assert "gemini_image_config" in trace[0]
    assert "wire_requests" not in trace[0]
