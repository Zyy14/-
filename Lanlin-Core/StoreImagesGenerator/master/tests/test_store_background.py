"""普通工具流背景走 OpenAI 1K。"""
from core.orchestrator import _STORE_BG_WH, _generate_store_background


def test_store_background_uses_openai_1k(monkeypatch):
    seen = {}

    def fake(prompt, target_wh, *, ref_images=None, prefer="gemini", **_k):
        seen["prompt"] = prompt
        seen["target_wh"] = target_wh
        seen["prefer"] = prefer
        seen["refs"] = ref_images
        return [b"png"]

    monkeypatch.setattr(
        "core.orchestrator.generate_image_with_fallback", fake,
    )
    assert _generate_store_background("soft gradient") == b"png"
    assert seen["prefer"] == "openai"
    assert seen["target_wh"] == _STORE_BG_WH == (709, 1536)
    assert seen["refs"] is None
