"""发布前 Prompt 检查：只查会进模型的字段，并拦住写死的主题等内容。"""
from __future__ import annotations

from core.ai_providers.errors import AIGenerationError
from core.designer import prompt_audit


def _page(**cfg):
    return {"index": cfg.pop("index", 0), "hidden": cfg.pop("hidden", False), "config": cfg}


def test_full_image_with_ai_prompt_checks_only_that_prompt():
    """整图 Prompt 有字时，背景和页面 Prompt 不进整图。把它们送去检查会误拦。"""
    targets = prompt_audit.audit_targets(_page(
        render_mode="ai_edit",
        ai_prompt="Keep the phone. Change the background theme.",
        bg_prompt="a sunlit coffee shop",
        prompt="forest green fitness layout",
        lock_layout=True,
        decor_prompt="latte art stickers",
    ))

    assert [item["field"] for item in targets] == ["ai_prompt"]
    assert targets[0]["text"] == "Keep the phone. Change the background theme."


def test_full_image_without_ai_prompt_checks_background_and_locked_page_prompt():
    """没有整图 Prompt 时，背景骨架会进模型；锁定版式还会带上页面 Prompt。"""
    targets = prompt_audit.audit_targets(_page(
        bg_prompt="full-bleed gradient, open center",
        prompt="keep the paper and clip",
        lock_layout=True,
    ))

    assert [item["field"] for item in targets] == ["bg_prompt", "prompt"]


def test_full_image_uses_page_prompt_when_background_is_empty():
    """背景为空时，页面 Prompt 会当作背景方向发出去。"""
    targets = prompt_audit.audit_targets(_page(
        bg_prompt="  ",
        prompt="deep forest with neon dumbbells",
    ))

    assert [item["field"] for item in targets] == ["prompt"]


def test_layout_edit_checks_background_and_page_prompt():
    """布局贴图不发送整图 Prompt 和绿幕 Prompt。"""
    targets = prompt_audit.audit_targets(_page(
        render_mode="layout_decorate",
        ai_prompt="coffee shop theme",
        bg_prompt="gradient from top",
        prompt="stickers around the phone",
        decor_prompt="unused greenscreen",
    ))

    assert [item["field"] for item in targets] == ["bg_prompt", "prompt"]


def test_fan_overlay_with_decor_prompt_skips_page_prompt():
    """三列错落的绿幕层用绿幕 Prompt，页面 Prompt 不进入装饰文案。"""
    targets = prompt_audit.audit_targets(_page(
        render_mode="fan",
        decorate_mode="overlay",
        bg_prompt="leave the upper area open",
        prompt="do not send this",
        decor_prompt="green screen, replace the props",
    ))

    assert [item["field"] for item in targets] == ["bg_prompt", "decor_prompt"]


def test_overlay_without_decor_prompt_checks_page_prompt():
    targets = prompt_audit.audit_targets(_page(
        render_mode="layout_decorate",
        decorate_mode="overlay",
        bg_prompt="open center",
        prompt="fallback placement",
        decor_prompt="",
    ))

    assert [item["field"] for item in targets] == ["bg_prompt", "prompt"]


def test_hidden_page_and_blank_prompts_have_no_targets():
    assert prompt_audit.audit_targets(_page(hidden=True, ai_prompt="coffee shop")) == []
    assert prompt_audit.audit_targets(_page(ai_prompt="  ", bg_prompt="", prompt="")) == []


def test_prompt_object_uses_inner_text():
    targets = prompt_audit.audit_targets(_page(
        ai_prompt={"prompt": "change the theme", "size": "1290x2796"},
    ))

    assert targets == [{
        "field": "ai_prompt",
        "label": "整图 Prompt",
        "text": "change the theme",
    }]


def test_audit_pages_reports_a_quote_from_the_checked_prompt(monkeypatch):
    seen = {}

    def fake(_images, prompt, schema, **_kwargs):
        seen["prompt"] = prompt
        seen["schema"] = schema
        return {"issues": [{
            "page_index": 2,
            "field": "ai_prompt",
            "quote": "a sunlit coffee shop",
            "kind": "theme",
            "reason": "背景被写成咖啡店",
        }]}

    monkeypatch.setattr(prompt_audit, "analyze_with_fallback", fake)
    report = prompt_audit.audit_pages([_page(
        index=2,
        ai_prompt="Keep the phone. Paint a sunlit coffee shop.",
        bg_prompt="this background is not sent",
    )])

    assert report["skipped"] is False
    assert report["issues"] == [{
        "page_index": 2,
        "field": "ai_prompt",
        "label": "整图 Prompt",
        "quote": "a sunlit coffee shop",
        "kind": "theme",
        "reason": "背景被写成咖啡店",
    }]
    assert "a sunlit coffee shop" in seen["prompt"]
    assert "bg_prompt" not in seen["prompt"]


def test_audit_pages_drops_quotes_and_kinds_outside_the_request(monkeypatch):
    def fake(_images, _prompt, _schema, **_kwargs):
        return {"issues": [
            {
                "page_index": 0,
                "field": "bg_prompt",
                "quote": "coffee shop",
                "kind": "theme",
                "reason": "这段没有送去检查",
            },
            {
                "page_index": 0,
                "field": "ai_prompt",
                "quote": "not in the prompt",
                "kind": "theme",
                "reason": "引用对不上原文",
            },
            {
                "page_index": 0,
                "field": "ai_prompt",
                "quote": "warm brown",
                "kind": "mood",
                "reason": "类别不在约定里",
            },
        ]}

    monkeypatch.setattr(prompt_audit, "analyze_with_fallback", fake)
    report = prompt_audit.audit_pages([_page(ai_prompt="Keep geometry. Use warm brown #8B5A2B.")])

    assert report["issues"] == []
    assert report["skipped"] is False


def test_audit_pages_marks_skipped_when_the_model_errors(monkeypatch):
    def fake(_images, _prompt, _schema, **_kwargs):
        raise AIGenerationError("timeout")

    monkeypatch.setattr(prompt_audit, "analyze_with_fallback", fake)
    report = prompt_audit.audit_pages([_page(ai_prompt="a coffee shop")])

    assert report == {"issues": [], "skipped": True}


def test_audit_pages_with_nothing_to_send_does_not_call_the_model(monkeypatch):
    def fake(_images, _prompt, _schema, **_kwargs):
        raise AssertionError("没有可查字段时不应调用模型")

    monkeypatch.setattr(prompt_audit, "analyze_with_fallback", fake)
    report = prompt_audit.audit_pages([_page(ai_prompt="  ", bg_prompt="")])

    assert report == {"issues": [], "skipped": False}
