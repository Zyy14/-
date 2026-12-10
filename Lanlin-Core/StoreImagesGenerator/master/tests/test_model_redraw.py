"""安全拦截后换库存模特再生成。"""
from __future__ import annotations

from PIL import Image

from core.ai_providers.errors import ModerationBlocked
import core.model_redraw as redraw
import core.openai_image_client as oic
import core.photo_locator as pl


def test_redraw_skips_blocked_stock_model(tmp_path, monkeypatch):
    folder = tmp_path / "female_models"
    folder.mkdir()
    first = folder / "a.png"
    second = folder / "b.png"
    Image.new("RGB", (4, 4), (1, 1, 1)).save(first)
    Image.new("RGB", (4, 4), (2, 2, 2)).save(second)
    monkeypatch.setattr(
        "core.prompt_builder._model_refs", lambda gender="female": [str(first), str(second)],
    )
    monkeypatch.setattr("core.model_blacklist.blacklisted_refs", lambda: set())
    monkeypatch.setattr("core.model_usage.exhausted_refs", lambda: set())

    assert redraw.redraw_model_ref(str(first), {str(first)}) == str(second)
    assert redraw.redraw_model_ref(str(tmp_path / "shot.png"), set()) is None


def test_corner_model_redraws_once_after_safety_block(tmp_path, monkeypatch):
    folder = tmp_path / "female_models"
    folder.mkdir()
    first = folder / "a.png"
    second = folder / "b.png"
    Image.new("RGB", (8, 8), (3, 3, 3)).save(first)
    Image.new("RGB", (8, 8), (4, 4, 4)).save(second)
    monkeypatch.setattr(oic.config, "CORNER_MODEL_REF_COUNT", 1, raising=False)
    monkeypatch.setattr(oic, "_build_corner_model_prompt", lambda *a, **k: "PROMPT")
    hits = []
    monkeypatch.setattr("core.model_blacklist.record_moderation_hit", lambda ref: hits.append(ref))
    monkeypatch.setattr(redraw, "redraw_model_ref", lambda blocked, exclude=None: str(second))

    calls = []

    def generate_many(prompt, target_wh, *, ref_images=None, fit="stretch"):
        calls.append(None if not ref_images else ref_images[0].size)
        if len(calls) == 1:
            raise ModerationBlocked("safety_violations=[sexual]")
        buf = __import__("io").BytesIO()
        Image.new("RGB", (4, 4), (9, 9, 9)).save(buf, format="PNG")
        return [buf.getvalue()]

    monkeypatch.setattr(oic.openai_image, "generate_many", generate_many)
    out = oic._openai_generate_corner_model([str(first)], {"name": "P"}, {"index": 1})

    assert out
    assert hits == [str(first)]
    assert len(calls) == 2


def test_screen_replace_redraws_after_safety_block(tmp_path, monkeypatch):
    folder = tmp_path / "female_models"
    folder.mkdir()
    first = folder / "a.png"
    second = folder / "b.png"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(first)
    Image.new("RGB", (8, 8), (4, 5, 6)).save(second)
    seen = []

    def fake(prompt, target_wh, *, ref_images=None, prefer=None, **_k):
        seen.append(ref_images[0].getpixel((0, 0)))
        if len(seen) == 1:
            raise ModerationBlocked("safety_violations=[sexual]")
        return [b"PNG"]

    monkeypatch.setattr(pl, "generate_image_with_fallback", fake)
    monkeypatch.setattr(pl, "_generation_target", lambda w, h: (w, h))
    monkeypatch.setattr("core.model_blacklist.record_moderation_hit", lambda ref: None)
    monkeypatch.setattr(
        "core.model_redraw.redraw_model_ref", lambda blocked, exclude=None: str(second),
    )

    out = pl._gen_photo_bytes(None, "m", str(first), {"index": 1}, "a park", (32, 48))

    assert out == b"PNG"
    assert len(seen) == 2
