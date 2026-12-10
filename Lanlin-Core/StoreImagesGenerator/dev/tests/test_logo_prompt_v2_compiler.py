import pytest

from core.logo_prompt_v2.compiler import compile_prompt, validate_package
from core.logo_prompt_v2.contracts import PromptContractError


def package_fixture(template=None):
    return {
        "theme": "word",
        "base_prompt": "clean app logo",
        "dimensions": [{"id": "text_form", "name": "文字造型", "options": [{"id": "soft", "name": "软胶字", "prompt_fragment": "rounded soft lettering", "enabled": True}]}],
        "rules": [{"id": "clean", "when": {"text_form": "soft"}, "append": "keep letter edges clean"}],
        "negative_constraints": "no watermark",
        "template": template or ["product_context", "base_prompt", "dimensions", "rules", "negative_constraints"],
    }


def test_compile_uses_declared_order_and_matching_rules():
    result = compile_prompt(package_fixture(), {"app_name": "Momo", "description": "chat"}, {"text_form": "soft"})
    assert result.selected_options == {"text_form": "soft"}
    assert "rounded soft lettering" in result.prompt
    assert "keep letter edges clean" in result.prompt


def test_word_theme_locks_app_name_as_the_only_lettering():
    # 回归：word 主题以前把 App 名裸贴在句首（"Artslf Create a polished app logo. 1. Candy Pop: ..."）。
    # 生图模型把这个前缀当成可有可无的提示，改去画风格片段里更好看的英文词。
    package = package_fixture()
    package["base_prompt"] = "Create a polished app logo."
    package["dimensions"][0]["options"][0]["prompt_fragment"] = (
        "1. Candy Pop: playful candy-inspired lettering"
    )
    result = compile_prompt(
        package,
        {"app_name": "Artslf", "description": "chat"},
        {"text_form": "soft"},
    )
    prompt = result.prompt
    assert 'The only text in the image must be the app name "Artslf"' in prompt
    assert "A-r-t-s-l-f" in prompt
    assert not prompt.startswith("Artslf ")
    assert "1. Candy Pop:" in prompt
    assert "chat" in prompt
    # 锁必须出现在风格片段之后，否则后半段的标题词仍会盖过句首的名字。
    assert prompt.rfind("A-r-t-s-l-f") > prompt.find("Candy Pop")


def test_word_theme_without_app_name_does_not_invent_a_lettering_lock():
    result = compile_prompt(package_fixture(), {"description": "chat"}, {"text_form": "soft"})
    assert "only text" not in result.prompt.lower()
    assert result.prompt.startswith("chat ")


def test_non_word_theme_keeps_the_plain_app_name_prefix():
    package = package_fixture()
    package["theme"] = "beauty"
    result = compile_prompt(package, {"app_name": "Artslf", "description": "chat"}, {"text_form": "soft"})
    assert result.prompt.startswith("Artslf chat ")
    assert "only text" not in result.prompt.lower()


def test_cartoon_theme_locks_app_name_after_style_fragments():
    package = package_fixture()
    package["theme"] = "cartoon"
    package["base_prompt"] = "Create a polished app logo."
    package["dimensions"][0]["options"][0]["prompt_fragment"] = (
        "1. Candy Pop: playful candy-inspired lettering"
    )
    result = compile_prompt(
        package,
        {"app_name": "Motivo", "description": "chat"},
        {"text_form": "soft"},
    )
    prompt = result.prompt
    assert 'The only text in the image must be the app name "Motivo"' in prompt
    assert "M-o-t-i-v-o" in prompt
    assert not prompt.startswith("Motivo ")
    assert "1. Candy Pop:" in prompt
    assert prompt.rfind("M-o-t-i-v-o") > prompt.find("Candy Pop")


def test_cartoon_theme_without_app_name_does_not_lock():
    package = package_fixture()
    package["theme"] = "cartoon"
    result = compile_prompt(package, {"description": "chat"}, {"text_form": "soft"})
    assert "only text" not in result.prompt.lower()
    assert result.prompt.startswith("chat ")


def test_unknown_template_variable_is_rejected():
    with pytest.raises(PromptContractError, match="unknown template variable"):
        validate_package(package_fixture(template=["arbitrary_code"]))
