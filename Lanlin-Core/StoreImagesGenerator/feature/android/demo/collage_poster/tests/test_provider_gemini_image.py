"""gemini_image provider 单测：尺寸映射纯函数 + 假 Vertex client 验出图/失败映射/并发聚合。

只用 stub client（不打真实 Vertex），全部确定性。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_provider_gemini_image.py
"""
from __future__ import annotations

import io

import pytest
from PIL import Image

from demo.collage_poster import ai_client
from demo.collage_poster.providers import gemini_image


def _png_bytes(w=32, h=64, color=(10, 20, 30, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


# ---- 假 Vertex 响应结构（鸭子类型，够 _extract_image / _diagnose_no_image 取值）----

class _Inline:
    def __init__(self, data):
        self.data = data


class _Part:
    def __init__(self, data):
        self.inline_data = _Inline(data)


class _Content:
    def __init__(self, parts):
        self.parts = parts


class _Cand:
    def __init__(self, parts=None, finish_reason=None):
        self.content = _Content(parts or [])
        self.finish_reason = finish_reason


class _Resp:
    def __init__(self, candidates=None, prompt_feedback=None):
        self.candidates = candidates or []
        self.prompt_feedback = prompt_feedback


class _PF:
    def __init__(self, block_reason=None, block_reason_message=""):
        self.block_reason = block_reason
        self.block_reason_message = block_reason_message


def _img_resp(data=None):
    return _Resp(candidates=[_Cand(parts=[_Part(data or _png_bytes())])])


class _FakeClient:
    """stub client.models.generate_content：记录调用、按 script 返回 resp 或抛异常。"""

    def __init__(self, script):
        self._script = script
        self.calls: list[dict] = []

        class _Models:
            def __init__(self, outer):
                self._outer = outer

            def generate_content(self, model, contents, config):
                self._outer.calls.append(
                    {"model": model, "contents": contents, "config": config})
                item = self._outer._next()
                if isinstance(item, Exception):
                    raise item
                return item

        self.models = _Models(self)

    def _next(self):
        return self._script.pop(0) if isinstance(self._script, list) else self._script


def _install_client(monkeypatch, script):
    fake = _FakeClient(script)
    monkeypatch.setattr(gemini_image.config, "get_client", lambda: fake)
    return fake


# ---------- 尺寸映射纯函数 ----------

def test_pick_aspect_ratio_tall_and_square():
    assert gemini_image._pick_aspect_ratio(1290, 2796) == "9:16"
    assert gemini_image._pick_aspect_ratio(512, 512) == "1:1"
    assert gemini_image._pick_aspect_ratio(0, 0) == "1:1"       # 非法回退
    assert gemini_image._pick_aspect_ratio(1920, 1080) == "16:9"


def test_pick_image_size_by_longest_edge_capped_2k():
    """默认 config COLLAGE_GEMINI_MAX_TIER=2K：最长边 2796 本应 4K，被封顶到 2K。"""
    assert gemini_image._pick_image_size(800, 600) == "1K"      # ≤1024
    assert gemini_image._pick_image_size(1290, 2796) == "2K"    # 本应 4K，封顶 2K


def test_pick_image_size_cap_1k(monkeypatch):
    monkeypatch.setattr(gemini_image.config, "COLLAGE_GEMINI_MAX_TIER", "1K")
    assert gemini_image._pick_image_size(800, 600) == "1K"
    assert gemini_image._pick_image_size(1290, 2796) == "1K"    # 封顶 1K
    assert gemini_image._pick_image_size(1500, 1500) == "1K"


def test_pick_image_size_cap_4k(monkeypatch):
    monkeypatch.setattr(gemini_image.config, "COLLAGE_GEMINI_MAX_TIER", "4K")
    assert gemini_image._pick_image_size(800, 600) == "1K"      # 覆盖档仍是就近最小
    assert gemini_image._pick_image_size(1290, 2796) == "4K"    # 放开到 4K
    assert gemini_image._pick_image_size(1500, 1500) == "2K"


def test_pick_image_size_illegal_cap_no_capping(monkeypatch):
    """上限非法（不在 1K/2K/4K）→ 不封顶，原样返回就近覆盖档。"""
    monkeypatch.setattr(gemini_image.config, "COLLAGE_GEMINI_MAX_TIER", "9K")
    assert gemini_image._pick_image_size(1290, 2796) == "4K"


def test_target_to_gemini_combines_both():
    assert gemini_image._target_to_gemini(1290, 2796) == ("9:16", "2K")


# ---------- generate：有/无 ref 的 contents 形态 ----------

def test_generate_no_ref_contents_is_prompt_only(monkeypatch):
    fake = _install_client(monkeypatch, _img_resp())
    out = gemini_image.generate("画个背景", (1290, 2796))
    assert isinstance(out, (bytes, bytearray))
    assert fake.calls[0]["contents"] == ["画个背景"]
    assert fake.calls[0]["model"] == "gemini-3-pro-image"


def test_generate_with_ref_contents_is_prompt_plus_refs(monkeypatch):
    fake = _install_client(monkeypatch, _img_resp())
    ref = Image.new("RGBA", (100, 200), (1, 2, 3, 255))
    gemini_image.generate("贴屏", (1290, 2796), ref_ims=[ref])
    contents = fake.calls[0]["contents"]
    assert contents[0] == "贴屏"
    assert len(contents) == 2 and isinstance(contents[1], Image.Image)


def test_generate_ref_bg_flattens_transparency_to_green(monkeypatch):
    """ref_bg 给了 → 透明区上传前铺纯绿（复用 openai_image._flatten_ref）。"""
    fake = _install_client(monkeypatch, _img_resp())
    ref = Image.new("RGBA", (40, 40), (0, 0, 0, 0))  # 全透明
    gemini_image.generate("p", (512, 512), ref_ims=[ref], ref_bg=(0, 255, 0))
    sent = fake.calls[0]["contents"][1]
    assert sent.convert("RGB").getpixel((2, 2)) == (0, 255, 0)


def test_generate_temperature_forwarded_to_config(monkeypatch):
    """temperature 给了 → 落到 GenerateContentConfig.temperature（透传进出图配置）。"""
    fake = _install_client(monkeypatch, _img_resp())
    gemini_image.generate("p", (512, 512), temperature=0.2)
    assert fake.calls[0]["config"].temperature == 0.2


def test_generate_temperature_none_omitted_from_config(monkeypatch):
    """temperature=None（缺省）→ 不写进配置，走模型默认（保持历史行为）。"""
    fake = _install_client(monkeypatch, _img_resp())
    gemini_image.generate("p", (512, 512))
    assert fake.calls[0]["config"].temperature is None


# ---------- 失败映射 ----------

def test_generate_no_image_raises_generation_error(monkeypatch):
    _install_client(monkeypatch, _Resp(candidates=[_Cand(parts=[])]))
    with pytest.raises(ai_client.AIGenerationError):
        gemini_image.generate("p", (512, 512))


def test_generate_blocked_prompt_raises_moderation(monkeypatch):
    resp = _Resp(prompt_feedback=_PF(block_reason="SAFETY", block_reason_message="bad"))
    _install_client(monkeypatch, resp)
    with pytest.raises(ai_client.ModerationBlocked):
        gemini_image.generate("p", (512, 512))


def test_generate_blocked_finish_reason_raises_moderation(monkeypatch):
    resp = _Resp(candidates=[_Cand(parts=[], finish_reason="IMAGE_SAFETY")])
    _install_client(monkeypatch, resp)
    with pytest.raises(ai_client.ModerationBlocked):
        gemini_image.generate("p", (512, 512))


def test_generate_client_exception_maps_to_generation_error(monkeypatch):
    _install_client(monkeypatch, RuntimeError("vertex boom"))
    with pytest.raises(ai_client.AIGenerationError):
        gemini_image.generate("p", (512, 512))


def test_diagnose_no_image_flags():
    assert gemini_image._diagnose_no_image(
        _Resp(prompt_feedback=_PF(block_reason="BLOCKLIST")))["blocked"] is True
    assert gemini_image._diagnose_no_image(
        _Resp(candidates=[_Cand(parts=[], finish_reason="STOP")]))["blocked"] is False
    assert gemini_image._diagnose_no_image(_Resp())["blocked"] is False


# ---------- generate_many：并发逐张调 generate ----------

def test_generate_many_aggregates_n_images(monkeypatch):
    fake = _install_client(monkeypatch, [_img_resp() for _ in range(3)])
    out = gemini_image.generate_many("p", (512, 512), n=3)
    assert len(out) == 3
    assert len(fake.calls) == 3  # 逐张调 generate 3 次


def test_generate_many_skips_bad_items(monkeypatch):
    """3 张里中间一张无图 → 跳过，实得 2 张（不因单张失败而全败）。"""
    script = [_img_resp(), _Resp(candidates=[_Cand(parts=[])]), _img_resp()]
    _install_client(monkeypatch, script)
    out = gemini_image.generate_many("p", (512, 512), n=3)
    assert len(out) == 2


def test_generate_many_all_fail_raises(monkeypatch):
    _install_client(monkeypatch, [_Resp(candidates=[_Cand(parts=[])]) for _ in range(2)])
    with pytest.raises(ai_client.AIGenerationError):
        gemini_image.generate_many("p", (512, 512), n=2)
