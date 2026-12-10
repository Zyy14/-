# tests/test_corner_model_theme.py
"""项目级主题描述：_build_corner_model_prompt 的主题优先分支单测。

覆盖：
- theme 非空 → 交给 LLM 扩写成「动作 + 主题相关道具」，扩写结果进 prompt，
  且完全替代关键词派生的英文场景；
- LLM 不可用/失败 → 回落原样 theme（离线 & 向后兼容）；
- theme 为空 → 回退原有关键词链（美妆关键词仍命中）；
- 性别铁律不受主题影响（图4 仍为 man，图1~3 仍为 woman）。

为保证确定性，本测试 monkeypatch 掉 LLM 扩写函数，不依赖真实后端。
"""
from __future__ import annotations

import pytest

import core.prompt_polish as prompt_polish
from core.prompt_builder import _build_corner_model_prompt


# 美妆关键词派生场景里的英文特征串（theme 命中时应被完全替代、不出现）。
_BEAUTY_MARKER = "luxury lipstick near her face"


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "MyApp", "type": "App", "intro": ""}
    base.update(kw)
    return base


def _page(index: int = 1) -> dict:
    return {"index": index, "page": f"图{index}", "title": ""}


@pytest.fixture
def stub_expand(monkeypatch):
    """把 LLM 扩写替换成可控桩：默认返回固定哨兵串，便于断言。"""
    calls: list[str] = []

    def _fake(user: str) -> str:
        calls.append(user)
        return "SCENE_EXPANDED_BY_LLM holding a themed prop toward the left"

    monkeypatch.setattr(prompt_polish, "expand_scene_from_theme", _fake)
    return calls


def test_custom_theme_expanded_by_llm(stub_expand):
    theme = "她优雅地拿着口红靠近脸庞，精致妆容，美妆杂志大片风。"
    prompt = _build_corner_model_prompt(_product(theme=theme), _page(1))
    # 用扩写结果，而非原样主题。
    assert "SCENE_EXPANDED_BY_LLM" in prompt
    # 扩写输入应包含原始主题文本。
    assert any(theme in c for c in stub_expand)


def test_custom_theme_fully_replaces_keyword_scene(stub_expand):
    # 即便 intro 含美妆关键词，theme 非空也应走扩写、完全替代关键词派生英文场景。
    theme = "她站在霓虹灯下，手持荧光棒，赛博朋克夜景风。"
    prompt = _build_corner_model_prompt(
        _product(theme=theme, intro="美妆 口红 lipstick beauty"), _page(1)
    )
    assert "SCENE_EXPANDED_BY_LLM" in prompt
    assert _BEAUTY_MARKER not in prompt


def test_llm_failure_falls_back_to_verbatim_theme(monkeypatch):
    # LLM 扩写抛异常 → 回落原样主题，保证离线/失败可用。
    def _boom(user: str) -> str:
        raise RuntimeError("backend down")

    monkeypatch.setattr(prompt_polish, "expand_scene_from_theme", _boom)
    theme = "她站在霓虹灯下，手持荧光棒，赛博朋克夜景风。"
    prompt = _build_corner_model_prompt(_product(theme=theme), _page(1))
    assert theme in prompt


def test_empty_theme_falls_back_to_keyword_scene():
    # theme 为空 + 美妆关键词 → 仍命中原有美妆场景（向后兼容）。
    prompt = _build_corner_model_prompt(
        _product(theme="", intro="美妆 口红 lipstick beauty"), _page(1)
    )
    assert _BEAUTY_MARKER in prompt


def test_missing_theme_key_falls_back():
    # 完全没有 theme 键（Excel 内置产品）→ 等价于空，回退关键词链。
    prompt = _build_corner_model_prompt(
        _product(intro="美妆 口红 lipstick beauty"), _page(1)
    )
    assert _BEAUTY_MARKER in prompt


def test_theme_does_not_break_gender_for_page4(stub_expand):
    # 图4 必须男性，主题只换场景，不动性别铁律。
    theme = "他在咖啡馆里看书，温暖午后光线。"
    prompt = _build_corner_model_prompt(_product(theme=theme), _page(4))
    assert "young adult man" in prompt
    assert "SCENE_EXPANDED_BY_LLM" in prompt


def test_theme_keeps_woman_for_page1(stub_expand):
    theme = "她在花园里浇花，清新自然风。"
    prompt = _build_corner_model_prompt(_product(theme=theme), _page(1))
    assert "young adult woman" in prompt
    assert "SCENE_EXPANDED_BY_LLM" in prompt


# ---------- plan 69：正面视人 + 手持道具 + 放宽腰线/背景（base 文本更新） ----------


def test_base_pose_faces_camera_no_left():
    # 新 base：正面视人 + 微笑 + 手持主题道具；不再朝左、不再腰线严格裁切、不再强制纯白底。
    prompt = _build_corner_model_prompt(
        _product(intro="美妆 口红 lipstick beauty"), _page(1)
    )
    low = prompt.lower()
    # 正面视人 + 微笑 + 手持道具
    assert "facing the viewer" in low
    assert "smile" in low
    assert "holds one themed prop" in low or "themed prop" in low
    # 不含朝左约束
    assert "left side of the frame" not in low
    assert "toward the left" not in low
    assert "left-of-center" not in low


def test_base_composition_allows_hands_and_prop():
    # 放宽腰线：允许手部与道具完整入镜，不再「strictly cropped at the waist」。
    prompt = _build_corner_model_prompt(_product(), _page(1))
    low = prompt.lower()
    assert "strictly cropped at the waist" not in low
    assert "hands" in low and "prop" in low
    # 仍保留不露胯/腿/脚的收口。
    assert "do not show hips" in low


def test_base_background_not_forced_white():
    # 移除写死白底/razor-sharp 硬约束，改为自然背景 + 便于抠图。
    prompt = _build_corner_model_prompt(_product(), _page(1))
    low = prompt.lower()
    assert "pure solid white background" not in low
    assert "razor sharp" not in low and "razor-sharp" not in low
    assert "rgb 255,255,255" not in low
    # 保留「便于抠图 / 主体清晰分离」提示。
    assert "background removal" in low or "cut out" in low



# ---------- plan 68：Gemini 角落模特温度可配 + 锚点数量可配 ----------
# plan 187：底层生成改走 core.ai_providers.fallback.generate_image_with_fallback，
# 不再自己持有 google-genai client；以下测试相应改为 monkeypatch 该统一入口，断言
# 传给它的 temperature / ref_images 数量，而非旧的 FakeClient.captured。

import core.vertex_client as vc  # noqa: E402


def _base_cfg():
    from google.genai import types
    return types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        image_config=types.ImageConfig(aspect_ratio="9:16", person_generation="ALLOW_ADULT"),
    )


@pytest.fixture
def stub_generate_with_fallback(monkeypatch):
    """把统一生图入口替换成可控桩：记录调用参数，返回固定 PNG 字节。"""
    calls: list[dict] = []

    def _fake(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1,
              temperature=None, prefer="gemini", fit="stretch"):
        calls.append({
            "prompt": prompt, "target_wh": target_wh, "ref_images": ref_images,
            "temperature": temperature, "prefer": prefer, "fit": fit,
        })
        return [b"PNGBYTES"]

    monkeypatch.setattr(vc, "generate_image_with_fallback", _fake)
    return calls


def test_corner_model_temperature_configurable(monkeypatch, tmp_path, stub_generate_with_fallback):
    """Gemini 角落模特生成 temperature 随 CORNER_MODEL_TEMPERATURE。"""
    from PIL import Image
    ref = tmp_path / "m.png"
    Image.new("RGB", (32, 32), (1, 2, 3)).save(ref)
    monkeypatch.setattr(vc.config, "CORNER_MODEL_TEMPERATURE", 0.9, raising=False)
    monkeypatch.setattr(vc.config, "CORNER_MODEL_REF_COUNT", 2, raising=False)
    vc._ai_generate_corner_model(
        None, "gemini-x", _base_cfg(), [str(ref)],
        _product(), _page(1), lambda p: Image.open(p),
    )
    assert stub_generate_with_fallback[0]["temperature"] == 0.9
    assert stub_generate_with_fallback[0]["prefer"] == "openai"
    assert stub_generate_with_fallback[0]["fit"] == "cover"


def test_corner_model_ref_count_configurable(monkeypatch, tmp_path, stub_generate_with_fallback):
    """喂给统一入口的锚点参考图张数随 CORNER_MODEL_REF_COUNT。"""
    from PIL import Image
    refs = []
    for i in range(4):
        p = tmp_path / f"m{i}.png"
        Image.new("RGB", (32, 32), (i, 2, 3)).save(p)
        refs.append(str(p))
    monkeypatch.setattr(vc.config, "CORNER_MODEL_TEMPERATURE", 0.9, raising=False)
    monkeypatch.setattr(vc.config, "CORNER_MODEL_REF_COUNT", 3, raising=False)
    vc._ai_generate_corner_model(
        None, "gemini-x", _base_cfg(), refs,
        _product(), _page(1), lambda p: Image.open(p),
    )
    assert len(stub_generate_with_fallback[0]["ref_images"]) == 3


def test_corner_model_ref_count_default_two(monkeypatch, tmp_path, stub_generate_with_fallback):
    """缺省 CORNER_MODEL_REF_COUNT=2 时锚点仍 2 张（零漂移）。"""
    from PIL import Image
    refs = []
    for i in range(4):
        p = tmp_path / f"m{i}.png"
        Image.new("RGB", (32, 32), (i, 2, 3)).save(p)
        refs.append(str(p))
    monkeypatch.setattr(vc.config, "CORNER_MODEL_REF_COUNT", 2, raising=False)
    vc._ai_generate_corner_model(
        None, "gemini-x", _base_cfg(), refs,
        _product(), _page(1), lambda p: Image.open(p),
    )
    assert len(stub_generate_with_fallback[0]["ref_images"]) == 2
