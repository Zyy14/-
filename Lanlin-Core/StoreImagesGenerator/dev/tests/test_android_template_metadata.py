import pytest

from core import collage_adapter


def _android_template() -> dict:
    return {
        "id": "android-test",
        "label": "Android test",
        "platform": "android",
        "canvas": {"w": 1242, "h": 2208},
        "tiles": 5,
        "page_roles": ["gallery", "profile", "call", "chat", "chat_list"],
        "required_roles": ["call"],
        "layout_profiles": {
            "gallery": "tilted_overflow",
            "profile": "clean_showcase",
            "call": "large_call",
            "chat": "chat_focus",
            "chat_list": "chat_focus",
        },
        "people_policy": {"female": "off", "male": "off"},
        "steps": [
            {"id": f"shot{i}", "type": "load_asset", "params": {"from": "screenshots", "index": i}}
            for i in range(5)
        ],
        "outputs": ["shot0"],
    }


def test_android_template_requires_exact_canvas_and_five_tiles():
    template = _android_template()
    validated = collage_adapter._validated_template(template)
    assert validated["canvas"] == {"w": 1242, "h": 2208}
    assert validated["tiles"] == 5


def test_android_template_rejects_wrong_canvas_or_missing_call_role():
    template = _android_template()
    template["canvas"] = {"w": 1290, "h": 2796}
    with pytest.raises(ValueError, match="Android canvas"):
        collage_adapter._validated_template(template)

    template = _android_template()
    template["required_roles"] = ["video"]
    with pytest.raises(ValueError, match="required_roles"):
        collage_adapter._validated_template(template)


def test_android_template_requires_five_screenshot_inputs():
    template = _android_template()
    template["steps"] = [template["steps"][0]]
    with pytest.raises(ValueError, match="五个截图"):
        collage_adapter._validated_template(template)
