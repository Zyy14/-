"""designer_ai 模板的主工具运行时：从 product 取截图/标题/描述跑设计台流水线。

不打真实出图网络；monkeypatch generator.generate_store_image 等底层调用。
"""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
from PIL import Image

from core.designer import generator, layout_render, page_config, runtime


@pytest.fixture(autouse=True)
def _stub_postprocess(monkeypatch):
    """贴屏和模特主题会打视觉/文本模型；运行时测试只验证编排，不打网络。"""
    monkeypatch.setattr(generator, "resolve_model_theme", lambda _doc: "")
    monkeypatch.setattr(
        generator, "replace_screenshot_model",
        lambda shot, _model, _desc="", _theme="": shot,
    )


def _product(tmp_path, n=2):
    pages = []
    for i in range(n):
        shot = tmp_path / f"shot_{i}.png"
        Image.new("RGBA", (10, 10), (i * 10, 20, 30, 255)).save(shot)
        pages.append({"index": i, "title": f"标题{i}", "screenshot": str(shot)})
    return {
        "id": "focus-app",
        "name": "Focus",
        "description": "一个专注计时 App",
        "pages": pages,
    }


def _template(tmp_path, demo_root, n=2):
    template_id = "tpl-x"
    pages = []
    for i in range(n):
        ref_dir = demo_root / "references" / template_id / "evidence"
        ref_dir.mkdir(parents=True, exist_ok=True)
        ref_name = f"page_{i}.png"
        Image.new("RGBA", (16, 16), (1, 2, 3, 255)).save(ref_dir / ref_name)
        pages.append({
            "index": i,
            "prompt": f"skeleton {i}",
            "has_person": i == 0,
            "has_screenshot": True,
            "bg_prompt": f"bg skeleton {i}",
            "title": {"mode": "separate", "style": "random", "x": 0, "y": 0},
            "ref_image": f"references/{template_id}/evidence/{ref_name}",
        })
    return {"id": template_id, "label": "测试模板", "engine": "designer_ai", "pages": pages}


@pytest.fixture(autouse=True)
def _patch_demo_root(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    monkeypatch.setattr(runtime, "_DEMO_ROOT", demo_root)
    return demo_root


def test_run_designer_template_page_position_runs_only_that_page(tmp_path, monkeypatch):
    """指定页码时只跑那一页，截图和项目标题仍按整套顺序对上。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 2)
    template = _template(tmp_path, demo_root, 2)
    seen = []

    def fake_page(tpl_page, product_page, *_args, **_kwargs):
        seen.append((tpl_page.get("index"), product_page.get("title")))
        return Image.new("RGBA", (4, 4), (9, 9, 9, 255))

    monkeypatch.setattr(runtime, "_run_page", fake_page)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "pick_model_image", lambda *_a, **_k: None)

    images = runtime.run_designer_template(
        product, template, (0, 1), {}, page_position=2,
    )

    assert len(images) == 1
    assert seen == [(1, "标题1")]


def test_run_designer_template_page_position_rejects_out_of_range(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template(tmp_path, demo_root, 1)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})

    with pytest.raises(ValueError, match="页码"):
        runtime.run_designer_template(product, template, (0,), {}, page_position=2)


def test_run_designer_template_generates_one_image_per_page(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 2)
    template = _template(tmp_path, demo_root, 2)

    calls = []

    def fake_generate(*, reference_image, screenshot, prompt, model_image=None, **_k):
        calls.append({
            "ref_color": reference_image.getpixel((0, 0)),
            "shot_color": screenshot.getpixel((0, 0)) if screenshot else None,
            "has_model_img": model_image is not None,
        })
        return Image.new("RGBA", (8, 8), (200, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    images = runtime.run_designer_template(product, template, (0, 1), {})

    assert len(images) == 2
    assert all(isinstance(img, Image.Image) for img in images)
    assert sorted(c["shot_color"][:3] for c in calls) == [(0, 20, 30), (10, 20, 30)]
    # 页 0 has_person=True → 应尝试拿模特图（模特池为空时允许拿不到，不强制断言 True）


def test_run_designer_template_computes_theme_colors_once(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 2)
    template = _template(tmp_path, demo_root, 2)

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    extract_calls = []
    bg_calls = []

    def fake_extract(screenshot):
        extract_calls.append(screenshot.getpixel((0, 0)))
        return {"primary_color": "#abcdef"}

    def fake_bg(bg, doc, colors=None):
        bg_calls.append((bg, colors))
        return bg

    monkeypatch.setattr(generator, "extract_theme_colors", fake_extract)
    monkeypatch.setattr(generator, "materialize_background_prompt", fake_bg)

    runtime.run_designer_template(product, template, (0, 1), {})

    assert len(extract_calls) == 1
    assert sorted(bg_calls, key=lambda item: item[0]) == [
        ("bg skeleton 0", {"primary_color": "#abcdef"}),
        ("bg skeleton 1", {"primary_color": "#abcdef"}),
    ]


def test_run_designer_template_resolves_random_title_style_once(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 2)
    template = _template(tmp_path, demo_root, 2)

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    pick_calls = []
    title_calls = []

    monkeypatch.setattr(generator, "pick_random_title_style", lambda: (pick_calls.append(1) or "style-x"))
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style, out_size=None: (title_calls.append(style) or None),
    )

    runtime.run_designer_template(product, template, (0, 1), {})

    assert len(pick_calls) == 1
    assert title_calls == ["style-x", "style-x"]


def _template_with_title_cfg(demo_root, title_cfgs):
    """按给定的 title 子配置列表逐页建模板，供 text_source/style_source 场景测试用。"""
    template_id = "tpl-title-x"
    pages = []
    for i, title_cfg in enumerate(title_cfgs):
        ref_dir = demo_root / "references" / template_id / "evidence"
        ref_dir.mkdir(parents=True, exist_ok=True)
        ref_name = f"page_{i}.png"
        Image.new("RGBA", (16, 16), (1, 2, 3, 255)).save(ref_dir / ref_name)
        pages.append({
            "index": i,
            "prompt": f"skeleton {i}",
            "has_person": False,
            "has_screenshot": True,
            "bg_prompt": f"bg skeleton {i}",
            "title": title_cfg,
            "ref_image": f"references/{template_id}/evidence/{ref_name}",
        })
    return {"id": template_id, "label": "测试模板", "engine": "designer_ai", "pages": pages}


def test_run_designer_template_text_source_ai_generates_slogan_from_skeleton_and_doc(tmp_path, monkeypatch):
    """title.text_source="ai" 且项目标题留空：由 generate_slogan(版式骨架, 产品描述) 现场写。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = ""
    template = _template_with_title_cfg(demo_root, [
        {"mode": "separate", "text_source": "ai", "style": "random", "x": 0, "y": 0},
    ])

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    slogan_calls = []
    title_calls = []

    def fake_generate_slogan(page_prompt, product_doc):
        slogan_calls.append((page_prompt, product_doc))
        return "AI 现场写的标题"

    monkeypatch.setattr(generator, "generate_slogan", fake_generate_slogan)
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style_id=None, reference_image=None, out_size=None: (
            title_calls.append(text) or None
        ),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert slogan_calls == [("skeleton 0", "一个专注计时 App")]
    assert title_calls == ["AI 现场写的标题"]


def test_run_designer_template_ai_integrated_text_source_uses_title_copy(tmp_path, monkeypatch):
    """AI 直出 + text_source=ai 且项目标题留空：用参考图写一整组文案画进图，不合成艺术字。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = ""
    template = _template_with_title_cfg(demo_root, [
        {"mode": "ai_integrated", "text_source": "ai", "style": "random", "x": 0, "y": 0},
    ])

    prompts = []
    copy_calls = []
    slogan_calls = []
    title_calls = []

    def fake_store(**kwargs):
        prompts.append(kwargs.get("prompt", ""))
        return Image.new("RGBA", (8, 8), (200, 0, 0, 255))

    def fake_title_copy(reference_image, product_doc):
        copy_calls.append((reference_image is not None, product_doc))
        return [
            {"role": "name", "text": "Focus"},
            {"role": "headline", "text": "Stay on the clock"},
        ]

    monkeypatch.setattr(generator, "generate_store_image", fake_store)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_copy", fake_title_copy)
    monkeypatch.setattr(
        generator, "generate_slogan",
        lambda *_a, **_k: slogan_calls.append(1) or "不应使用的单句",
    )
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda *a, **k: title_calls.append(1),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert copy_calls == [(True, "一个专注计时 App")]
    assert slogan_calls == []
    assert title_calls == []
    assert prompts and "Focus" in prompts[0]
    assert "Stay on the clock" in prompts[0]


def test_run_published_empty_titles_ai_integrated_generates_title_copy(tmp_path, monkeypatch):
    """已发布模板 titles 为空数组时，项目标题留空仍生成文案并写进出图 Prompt。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = ""
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "ai_integrated",
            "text_source": "ai",
            "titles": [],
            "placements": [],
        },
    ])
    prompts = []
    copy_calls = []

    def fake_store(**kwargs):
        prompts.append(kwargs.get("prompt", ""))
        return Image.new("RGBA", (8, 8), (200, 0, 0, 255))

    def fake_title_copy(reference_image, product_doc):
        copy_calls.append((reference_image is not None, product_doc))
        return [
            {"role": "name", "text": "Focus"},
            {"role": "headline", "text": "Stay on the clock"},
        ]

    monkeypatch.setattr(generator, "generate_store_image", fake_store)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_copy", fake_title_copy)
    monkeypatch.setattr(
        generator, "generate_slogan",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("空标题槽不应逐条写 slogan")),
    )
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("AI 直出不合成艺术字")),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert copy_calls == [(True, "一个专注计时 App")]
    assert prompts
    assert "Focus" in prompts[0]
    assert "Stay on the clock" in prompts[0]
    assert "composited later" not in prompts[0].lower()


def test_run_published_empty_titles_ai_integrated_uses_project_title(tmp_path, monkeypatch):
    """已发布模板 titles 为空数组、项目页已有标题时，用项目标题，不生成文案。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "ai_integrated",
            "text_source": "ai",
            "titles": [],
            "placements": [],
        },
    ])
    prompts = []
    copy_calls = []
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **kw: prompts.append(kw.get("prompt", "")) or Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(
        generator, "generate_title_copy",
        lambda *_a, **_k: copy_calls.append("copy") or [],
    )
    monkeypatch.setattr(
        generator, "generate_slogan",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("项目标题已有，不应再写 slogan")),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert copy_calls == []
    assert prompts
    assert "标题0" in prompts[0]
    assert "composited later" not in prompts[0].lower()


def test_run_published_empty_titles_copy_failure_asks_model_to_write_title(tmp_path, monkeypatch):
    """文案生成失败时，出图 Prompt 改为按产品文档在原标题位置写新标题。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = ""
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "ai_integrated",
            "text_source": "ai",
            "titles": [],
            "placements": [],
        },
    ])
    prompts = []
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **kw: prompts.append(kw.get("prompt", "")) or Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_copy", lambda *_a, **_k: [])

    runtime.run_designer_template(product, template, (0,), {})

    assert prompts
    lower = prompts[0].lower()
    assert "composited later" not in lower
    assert "write a new title for my app where the title sits in reference.png" in lower
    assert "一个专注计时 App" in prompts[0]


def test_run_published_title_slots_stay_per_slot(tmp_path, monkeypatch):
    """titles 里已有落点时仍逐条写文案，不整页调用 generate_title_copy。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = "Project Title"
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "ai_integrated",
            "text_source": "ai",
            "titles": [
                {"text": "Template Copy", "x": 10, "y": 20, "scale": 1},
                {"text": "Other", "x": 30, "y": 40, "scale": 1},
            ],
            "placements": [
                {"x": 10, "y": 20, "scale": 1},
                {"x": 30, "y": 40, "scale": 1},
            ],
        },
    ])
    prompts = []
    copy_calls = []
    slogan_calls = []
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **kw: prompts.append(kw.get("prompt", "")) or Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(
        generator, "generate_title_copy",
        lambda *_a, **_k: copy_calls.append("copy") or [],
    )
    monkeypatch.setattr(
        generator, "generate_slogan",
        lambda *_a, **_k: slogan_calls.append("slogan") or "AI Second",
    )
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("AI 直出不合成艺术字")),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert copy_calls == []
    assert slogan_calls == ["slogan"]
    assert prompts
    assert "Project Title" in prompts[0]
    assert "AI Second" in prompts[0]
    assert "composited later" not in prompts[0].lower()


def _stub_basic_generation(monkeypatch):
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)


@pytest.mark.parametrize("mode", ["separate", "ai_integrated"])
def test_run_designer_template_text_source_ai_prefers_project_title(tmp_path, monkeypatch, mode):
    """来源是 AI 生成的页，项目页填了标题就用项目标题，不调用任何 AI 写文案。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)  # 项目标题 "标题0"
    template = _template_with_title_cfg(demo_root, [
        {"mode": mode, "text_source": "ai", "style": "random", "x": 0, "y": 0},
    ])
    _stub_basic_generation(monkeypatch)

    prompts = []
    title_calls = []
    ai_calls = []
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **kw: prompts.append(kw.get("prompt", "")) or Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "generate_slogan", lambda *_a, **_k: ai_calls.append("slogan") or "AI")
    monkeypatch.setattr(generator, "generate_title_copy", lambda *_a, **_k: ai_calls.append("copy") or [])
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style_id=None, reference_image=None, out_size=None: (
            title_calls.append(text) or None
        ),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert ai_calls == []
    if mode == "separate":
        assert title_calls == ["标题0"]
    else:
        assert title_calls == []
        assert prompts and "标题0" in prompts[0]


def test_run_designer_template_text_source_ai_blank_project_title_falls_back_to_ai(tmp_path, monkeypatch):
    """项目标题只有空白时同样视为留空，由 AI 补写。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = "   "
    template = _template_with_title_cfg(demo_root, [
        {"mode": "separate", "text_source": "ai", "style": "random", "x": 0, "y": 0},
    ])
    _stub_basic_generation(monkeypatch)

    title_calls = []
    monkeypatch.setattr(generator, "generate_slogan", lambda *_a, **_k: "AI 补的标题")
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style_id=None, reference_image=None, out_size=None: (
            title_calls.append(text) or None
        ),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert title_calls == ["AI 补的标题"]


def test_run_designer_template_manual_blank_project_title_does_not_call_ai(tmp_path, monkeypatch):
    """来源是手填、项目标题留空：不合成标题，也不能偷偷调 AI。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = ""
    template = _template_with_title_cfg(demo_root, [
        {"mode": "separate", "text_source": "manual", "style": "random", "x": 0, "y": 0},
    ])
    _stub_basic_generation(monkeypatch)

    calls = []
    monkeypatch.setattr(generator, "generate_slogan", lambda *_a, **_k: calls.append("slogan") or "AI")
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: calls.append("title"))

    runtime.run_designer_template(product, template, (0,), {})

    assert calls == []


def test_run_designer_template_style_source_ai_mimic_reference_uses_page_ref_image(tmp_path, monkeypatch):
    """title.style_source="ai_mimic_reference"：不查本地风格库，照本页参考图现场生成艺术字。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template_with_title_cfg(demo_root, [
        {"mode": "separate", "style_source": "ai_mimic_reference", "x": 0, "y": 0},
    ])

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (200, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    pick_calls = []
    title_calls = []

    monkeypatch.setattr(
        generator, "pick_random_title_style",
        lambda: (pick_calls.append(1) or "should-not-be-used"),
    )
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style_id=None, reference_image=None, out_size=None: (
            title_calls.append((text, style_id, reference_image is not None)) or None
        ),
    )

    runtime.run_designer_template(product, template, (0,), {})

    # 唯一页走 ai_mimic_reference，不参与「整套只随机一次」预扫描。
    assert pick_calls == []
    assert title_calls == [("标题0", None, True)]


def test_run_designer_template_layout_decorate_uses_layout_render(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template(tmp_path, demo_root, 1)
    page = template["pages"][0]
    page["render_mode"] = "layout_decorate"
    page["layout_id"] = "centered_top"
    page["frame_style_id"] = "white"
    page["has_person"] = True
    page["model_gender"] = "male"
    page["title"] = {
        "mode": "ai_integrated",
        "text_source": "manual",
        "style_source": "library",
        "style": "chat_bubble",
        "x": 12,
        "y": 34,
    }
    model_path = tmp_path / "model.png"
    Image.new("RGBA", (4, 4), (9, 9, 9, 255)).save(model_path)
    calls = []

    def fake_render(**kwargs):
        calls.append(kwargs)
        return {
            "image": Image.new("RGBA", (6, 6), (1, 2, 3, 255)),
            "prompt": "DECORATE-ONLY",
            "title_status": "pasted",
        }

    monkeypatch.setattr(layout_render, "render_layout_page", fake_render)
    monkeypatch.setattr(generator, "pick_model_image", lambda *_a, **_k: str(model_path))
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: f"material:{bg}")
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: (_ for _ in ()).throw(AssertionError("整图 AI 不应被调用")),
    )
    monkeypatch.setattr(
        generator, "generate_title_copy",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("布局贴图不走标题直出文案")),
    )

    images = runtime.run_designer_template(product, template, (0,), {})

    assert images[0].getpixel((0, 0))[:3] == (1, 2, 3)
    assert len(calls) == 1
    got = calls[0]
    assert got["bg_prompt"] == "material:bg skeleton 0"
    assert got["slogan"] == "标题0"
    assert got["title_style"] == "chat_bubble"
    assert got["title_x"] == 12
    assert got["title_y"] == 34
    assert got["layout_id"] == "centered_top"
    assert got["frame_style_id"] == "white"
    assert got["model_gender"] == "male"
    assert got["screenshot"].getpixel((0, 0))[:3] == (0, 20, 30)
    assert got["model_image"].getpixel((0, 0))[:3] == (9, 9, 9)


def test_run_designer_template_reads_object_prompts_as_text(tmp_path, monkeypatch):
    """已发布模板里的 Prompt 对象只取 prompt 正文，不改模板对象本身。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template(tmp_path, demo_root, 1)
    page = template["pages"][0]
    page["has_person"] = False
    page["render_mode"] = "layout_decorate"
    page["prompt"] = {"prompt": "版式正文", "size": "1290x2796", "negative_prompt": "no logo"}
    page["bg_prompt"] = {"prompt": "背景正文", "background": "pink"}
    page["decor_prompt"] = {"prompt": "装饰正文", "size": "1x1"}
    seen = {}

    def fake_bg(bg, _doc, colors=None):
        seen["bg"] = bg
        return bg

    def fake_render(**kwargs):
        seen["page_prompt"] = kwargs["page_prompt"]
        seen["decor_prompt"] = kwargs["decor_prompt"]
        return {
            "image": Image.new("RGBA", (6, 6), (1, 2, 3, 255)),
            "prompt": "ok",
            "title_status": "pasted",
        }

    monkeypatch.setattr(generator, "materialize_background_prompt", fake_bg)
    monkeypatch.setattr(layout_render, "render_layout_page", fake_render)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: (_ for _ in ()).throw(AssertionError("布局贴图不应走整图 AI")),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert seen["bg"] == "背景正文"
    assert seen["page_prompt"] == "版式正文"
    assert seen["decor_prompt"] == "装饰正文"
    assert template["pages"][0]["prompt"]["size"] == "1290x2796"


def test_published_template_without_ai_prompt_uses_background_prompt(tmp_path, monkeypatch):
    """已发布的旧模板没有 ai_prompt，整图继续把背景 Prompt 具体化后送出。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template(tmp_path, demo_root, 1)
    page = template["pages"][0]
    assert "ai_prompt" not in page
    page["bg_prompt"] = "legacy background skeleton"
    page["render_mode"] = "ai_edit"
    captured = []

    def fake_generate(*, prompt, **_k):
        captured.append(prompt)
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    def fake_bg(bg, _doc, colors=None):
        assert bg == "legacy background skeleton"
        return "MATERIALIZED LEGACY BACKGROUND"

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", fake_bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    runtime.run_designer_template(product, template, (0,), {})

    assert "MATERIALIZED LEGACY BACKGROUND" in captured[0]
    assert "What stays and what changes" not in captured[0]


def test_blank_ai_prompt_on_published_template_still_uses_background_prompt(tmp_path, monkeypatch):
    """整图 Prompt 只有空白时，与旧模板一样走背景 Prompt。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template(tmp_path, demo_root, 1)
    template["pages"][0]["ai_prompt"] = "   "
    template["pages"][0]["bg_prompt"] = "legacy background skeleton"
    captured = []

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda *, prompt, **_k: captured.append(prompt) or Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(
        generator, "materialize_background_prompt",
        lambda bg, _doc, colors=None: f"MATERIALIZED {bg}",
    )
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    runtime.run_designer_template(product, template, (0,), {})

    assert "MATERIALIZED legacy background skeleton" in captured[0]
    assert "What stays and what changes" not in captured[0]


def test_run_designer_template_ai_prompt_skips_background_direction(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template(tmp_path, demo_root, 1)
    template["pages"][0]["ai_prompt"] = "Keep the person region. Change the outfit and decorations."
    template["pages"][0]["bg_prompt"] = "DO NOT SEND BACKGROUND"
    captured = []

    def fake_generate(*, prompt, **_k):
        captured.append(prompt)
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(
        generator, "materialize_background_prompt",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("整图已有 ai_prompt")),
    )
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    runtime.run_designer_template(product, template, (0,), {})

    assert "Keep the person region. Change the outfit and decorations." in captured[0]
    assert "DO NOT SEND BACKGROUND" not in captured[0]


def test_run_designer_template_lock_layout_keeps_page_prompt_in_generation(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template(tmp_path, demo_root, 1)
    template["pages"][0]["lock_layout"] = True
    template["pages"][0]["prompt"] = "CLIPPED NOTE WITH SCREENSHOT IN THE MIDDLE"
    captured = []

    def fake_generate(*, prompt, **_k):
        captured.append(prompt)
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    runtime.run_designer_template(product, template, (0,), {})

    assert "CLIPPED NOTE WITH SCREENSHOT IN THE MIDDLE" in captured[0]
    assert "Foreground structure to keep" in captured[0]


def test_run_designer_template_without_render_mode_does_not_call_layout_render(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template(tmp_path, demo_root, 1)
    calls = []
    monkeypatch.setattr(layout_render, "render_layout_page", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setattr(generator, "generate_store_image", lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)))
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    runtime.run_designer_template(product, template, (0,), {})

    assert calls == []


def test_run_designer_template_skips_screenshot_for_pages_that_do_not_show_one(tmp_path, monkeypatch):
    """5 页里第 1 页不展示截图时，4 张素材按顺序只贴到后面几页。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 4)
    template = _template(tmp_path, demo_root, 5)
    template["pages"][0]["has_screenshot"] = False
    template["pages"][0]["title"] = {"mode": "ai_integrated", "text_source": "ai", "style": "random"}

    calls = {}

    def fake_generate(*, reference_image, screenshot, prompt, model_image=None, **_k):
        page_no = int(prompt.split("skeleton ", 1)[1].split()[0])
        calls[page_no] = None if screenshot is None else screenshot.getpixel((0, 0))[:3]
        return Image.new("RGBA", (8, 8), (200, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda shot: {"from": shot.getpixel((0, 0))[:3]})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)
    monkeypatch.setattr(generator, "generate_title_copy", lambda *_a, **_k: [{"text": "封面"}])
    monkeypatch.setattr(generator, "format_title_copy", lambda blocks: blocks[0]["text"])

    images = runtime.run_designer_template(product, template, (0, 1, 2, 3), {})

    assert len(images) == 5
    assert calls[0] is None
    assert [calls[i] for i in range(1, 5)] == [
        (0, 20, 30), (10, 20, 30), (20, 20, 30), (30, 20, 30),
    ]


def test_run_designer_template_rejects_mismatched_source_pages_count(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 2)
    template = _template(tmp_path, demo_root, 2)

    with pytest.raises(ValueError, match="pages 数量"):
        runtime.run_designer_template(product, template, (0,), {})


def test_run_designer_template_rejects_unavailable_source_page(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 2)
    template = _template(tmp_path, demo_root, 2)

    with pytest.raises(ValueError, match="source_pages"):
        runtime.run_designer_template(product, template, (0, 99), {})


def test_run_uses_project_title_for_every_placement(tmp_path, monkeypatch):
    """已发布页有多条模特、多处摆放时，每一处都贴项目页标题，不读模板文案。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = "Project Title"
    placements = [
        {"x": 10, "y": 20, "scale": 0.5},
        {"x": 30, "y": 40, "scale": 1},
    ]
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "separate",
            "text_source": "manual",
            "style": "random",
            "x": 10,
            "y": 20,
            "main_title": "Template Copy",
            "placements": placements,
        },
    ])
    template["pages"][0]["models"] = [{"gender": "female"}, {"gender": "male"}]
    _stub_basic_generation(monkeypatch)

    pick_genders = []
    title_calls = []

    def fake_pick(_used, gender):
        pick_genders.append(gender)
        path = tmp_path / f"model-{gender}-{len(pick_genders)}.png"
        Image.new("RGBA", (4, 4), (9, 9, 9, 255)).save(path)
        return str(path)

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        title_calls.append((text, out_size))
        return None

    monkeypatch.setattr(generator, "pick_model_image", fake_pick)
    monkeypatch.setattr(generator, "generate_title_image", fake_title)

    runtime.run_designer_template(product, template, (0,), {})

    # 屏内先占一名女模特，再按模板模特条目逐条占女、男。
    assert pick_genders == ["female", "female", "male"]
    assert title_calls == [
        ("Project Title", page_config.placement_size(0.5)),
        ("Project Title", page_config.placement_size(1)),
    ]
    assert all(text != "Template Copy" for text, _size in title_calls)


def test_run_empty_placements_skips_title_without_failure_log(tmp_path, monkeypatch, caplog):
    """模板标题位置是空数组时单独合成，不调用出标题，也不记标题生成失败。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = "Project Title"
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "separate",
            "text_source": "manual",
            "style": "fixed",
            "x": 12,
            "y": 34,
            "placements": [],
        },
    ])
    _stub_basic_generation(monkeypatch)
    title_calls = []
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style_id=None, reference_image=None, out_size=None: title_calls.append(text),
    )

    with caplog.at_level(logging.WARNING, logger="core.designer.runtime"):
        images = runtime.run_designer_template(product, template, (0,), {})

    assert len(images) == 1
    assert title_calls == []
    assert "标题生成失败" not in caplog.text


def test_run_manual_without_project_title_skips_title(tmp_path, monkeypatch):
    """手填来源且项目标题为空：不读模板 main_title，也不合成艺术字。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = ""
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "separate",
            "text_source": "manual",
            "style": "random",
            "x": 10,
            "y": 20,
            "main_title": "Template Copy",
            "subtitle": "Daily",
            "placements": [
                {"x": 10, "y": 20, "scale": 0.5},
                {"x": 30, "y": 40, "scale": 1},
            ],
        },
    ])
    _stub_basic_generation(monkeypatch)

    title_calls = []
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style_id=None, reference_image=None, out_size=None: title_calls.append(
            (text, out_size)
        ),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert title_calls == []


def test_run_project_title_fills_first_slot_and_ai_writes_the_rest(tmp_path, monkeypatch):
    """项目页只有一句时第 1 条用这句，第 2 条由 AI 写，不读模板预览文案。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = "Project Title"
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "separate",
            "text_source": "manual",
            "style": "fixed",
            "titles": [
                {"text": "Template Copy", "x": 10, "y": 20, "scale": 1},
                {"text": "Template Copy", "x": 30, "y": 40, "scale": 0.5},
            ],
        },
    ])
    _stub_basic_generation(monkeypatch)
    title_calls = []
    monkeypatch.setattr(
        generator, "generate_slogan",
        lambda *_a, **_k: "AI Second",
    )
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style_id=None, reference_image=None, out_size=None: title_calls.append(text) or Image.new("RGBA", (4, 4), (0, 255, 0, 255)),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert title_calls == ["Project Title", "AI Second"]


def test_run_blank_project_title_still_ai_writes_later_slots(tmp_path, monkeypatch):
    """手填来源且项目标题为空：第 1 条不贴，第 2 条仍由 AI 写。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    product["pages"][0]["title"] = ""
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "separate",
            "text_source": "manual",
            "style": "fixed",
            "titles": [
                {"text": "Template Copy", "x": 0, "y": 0, "scale": 1},
                {"text": "", "x": 40, "y": 40, "scale": 1},
            ],
        },
    ])
    _stub_basic_generation(monkeypatch)
    title_calls = []
    monkeypatch.setattr(generator, "generate_slogan", lambda *_a, **_k: "AI Second")
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda text, style_id=None, reference_image=None, out_size=None: title_calls.append(text) or Image.new("RGBA", (4, 4), (0, 255, 0, 255)),
    )

    runtime.run_designer_template(product, template, (0,), {})

    assert title_calls == ["AI Second"]


def test_run_partial_title_failure_keeps_image_and_notes_index(tmp_path, monkeypatch, caplog):
    """两处标题里第 2 处失败时仍返回成图，并在说明里写下从 1 计的序号。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 1)
    template = _template_with_title_cfg(demo_root, [
        {
            "mode": "separate",
            "text_source": "manual",
            "style": "fixed",
            "x": 0,
            "y": 0,
            "placements": [
                {"x": 0, "y": 0, "scale": 1},
                {"x": 4, "y": 0, "scale": 1},
            ],
        },
    ])
    _stub_basic_generation(monkeypatch)

    made = []

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        made.append(out_size)
        if len(made) == 2:
            return None
        return Image.new("RGBA", (2, 2), (1, 2, 3, 255))

    monkeypatch.setattr(generator, "generate_title_image", fake_title)

    with caplog.at_level(logging.WARNING, logger="core.designer.runtime"):
        images = runtime.run_designer_template(product, template, (0,), {})

    assert len(images) == 1
    assert isinstance(images[0], Image.Image)
    assert "第 2 处" in caplog.text


def test_run_screenshot_count_selects_from_incoming_list(tmp_path, monkeypatch):
    """第二页只拿一张时用传入的第二张；整图拿 3 张时从开头连续取。"""
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 4)
    template = _template(tmp_path, demo_root, 4)
    template["pages"][1]["screenshot_count"] = 1
    template["pages"][2]["screenshot_count"] = 3
    template["pages"][3]["render_mode"] = "layout_decorate"
    template["pages"][3]["screenshot_count"] = 3
    seen = {}

    def fake_generate(*, reference_image, screenshot, prompt, screenshots=None, **_k):
        page_no = int(prompt.split("skeleton ", 1)[1].split()[0])
        shots = screenshots if screenshots is not None else ([screenshot] if screenshot else [])
        seen[page_no] = [shot.getpixel((0, 0))[:3] for shot in shots]
        return Image.new("RGBA", (8, 8), (200, 0, 0, 255))

    def fake_layout(**kwargs):
        seen["layout"] = kwargs["screenshot"].getpixel((0, 0))[:3]
        return {"image": Image.new("RGBA", (4, 4), (1, 1, 1, 255)), "prompt": "", "title_status": "skipped_empty"}

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(layout_render, "render_layout_page", fake_layout)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    runtime.run_designer_template(product, template, (0, 1, 2, 3), {})

    assert seen[1] == [(10, 20, 30)]
    assert seen[2] == [(0, 20, 30), (10, 20, 30), (20, 20, 30)]
    assert seen["layout"] == (30, 20, 30)


def test_run_short_incoming_list_does_not_raise_for_larger_count(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo_root"
    product = _product(tmp_path, 2)
    template = _template(tmp_path, demo_root, 2)
    template["pages"][0]["screenshot_count"] = 3
    seen = {}

    def fake_generate(*, screenshot, prompt, screenshots=None, **_k):
        page_no = int(prompt.split("skeleton ", 1)[1].split()[0])
        shots = screenshots if screenshots is not None else [screenshot]
        seen[page_no] = [shot.getpixel((0, 0))[:3] for shot in shots]
        return Image.new("RGBA", (8, 8), (1, 1, 1, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    runtime.run_designer_template(product, template, (0, 1), {})

    assert seen[0] == [(0, 20, 30), (10, 20, 30)]

