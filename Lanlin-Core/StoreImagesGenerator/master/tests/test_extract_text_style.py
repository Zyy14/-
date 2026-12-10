"""scripts.extract_text_style 离线自检：mock 掉 analyze_with_fallback，喂假报告 dict，

验证「gemini 直出预设 → 纯 Python 拼装 → 零 token 校验/试渲 → 落 NN-<id>.json」这条链路的
契约，**不打真实 gemini**（CI 无凭证、避免费用）。覆盖：拼装映射（font_character→候选、
空字段省略、pill enabled 守卫）、NN/id 自动分配（跨批扫现有、同批去重）、校验+试渲落预设、
单图异常被吞不中断整批、_manifest.json 汇总正确。

199 迁移：脚本内部改走 core.ai_providers.fallback.analyze_with_fallback（不再自己
config.get_client() + client.models.generate_content 裸调 Vertex），本文件的 mock 目标
相应从 `ets.config.get_client` 换成 `ets.analyze_with_fallback`。
"""
from __future__ import annotations

import json

import pytest

from scripts import extract_text_style as ets


# ---------- stub analyze_with_fallback（按图序逐次返回 payload）----------

class _StubAnalyze:
    """签名对齐 analyze_with_fallback(images, prompt, response_schema, *, model=None,
    prefer="gemini")；payload 为 Exception 实例则抛出（模拟单图失败）。"""

    def __init__(self, payloads: list):
        self._payloads = list(payloads)
        self.calls = 0

    def __call__(self, images, prompt, response_schema, *, model=None, prefer="gemini"):
        item = self._payloads[self.calls]
        self.calls += 1
        if isinstance(item, Exception):
            raise item
        return item


def _full_report(**kw) -> dict:
    """一份字段齐全的合法 gemini 直出预设报告（覆盖 schema 全部 required 键 + 常见可选）。"""
    base = {
        "id": "purple_card",
        "label": "紫渐变白底卡左倾",
        "headline": "BIG TITLE",
        "subtitle": "small subtitle",
        "notes": "白圆角底卡 + 紫色渐变主标题",
        "main_size_frac": 0.15,
        "emphasis_n": 1,
        "main_fill_gradient": [[201, 120, 255], [138, 56, 224]],
        "main_stroke_frac": 0.045,
        "main_stroke_rgba": [255, 255, 255, 255],
        "block_rotate_deg": 5.0,
        "italic_shear": 0.0,
        "shadow_alpha": 150,
        "shadow_blur": 4,
        "main_glow_rgba": [],
        "main_glow_blur": 0,
        "sub_size_frac": 0.06,
        "sub_color_rgb": [247, 240, 230],
        "sub_stroke_rgba": [92, 54, 30, 255],
        "sub_stroke_frac": 0.06,
        "main_pill": {
            "enabled": True,
            "fill_rgba": [255, 255, 255, 255],
            "radius_frac": 0.42,
            "pad_x_frac": 0.5,
            "pad_y_frac": 0.34,
            "shadow_blur": 18,
            "shadow_alpha": 80,
        },
        "pill": {"enabled": False},
        "font_character": "rounded",
    }
    base.update(kw)
    return base


def _make_image(path) -> None:
    """造一张真实可解码的最小图片（_analyze_one 会用 PIL.Image.open 打开它）。"""
    from PIL import Image

    Image.new("RGB", (4, 4), (200, 200, 200)).save(path)


# ---------- _analyze_one：直出报告字段齐全 ----------

def test_analyze_one_returns_full_report(tmp_path, monkeypatch):
    img = tmp_path / "ref.png"
    _make_image(img)
    monkeypatch.setattr(ets, "analyze_with_fallback", _StubAnalyze([_full_report()]))

    report = ets._analyze_one(img, ets._DEFAULT_MODEL)

    for key in ets._RESPONSE_SCHEMA["required"]:
        assert key in report, f"报告缺字段 {key}"
    assert report["main_fill_gradient"] == [[201, 120, 255], [138, 56, 224]]


# ---------- _report_to_preset：纯 Python 拼装映射 ----------

def test_report_to_preset_copies_core_and_optional_fields():
    preset = ets._report_to_preset(_full_report())
    # 核心字段直搬
    assert preset["main_size_frac"] == 0.15
    assert preset["main_fill_gradient"] == [[201, 120, 255], [138, 56, 224]]
    assert preset["sub_size_frac"] == 0.06
    # 有色+宽>0 的描边写入
    assert preset["main_stroke_frac"] == 0.045
    assert preset["main_stroke_rgba"] == [255, 255, 255, 255]
    # 倾斜、副标题色、副标题描边、底卡写入
    assert preset["block_rotate_deg"] == 5.0
    assert preset["sub_color_rgb"] == [247, 240, 230]
    assert preset["sub_stroke_frac"] == 0.06
    assert preset["main_pill"]["enabled"] is True
    assert preset["main_pill"]["radius_frac"] == 0.42


def test_report_to_preset_omits_disabled_and_zero_fields():
    """斜体=0 / 发光=0 / 描边宽=0 / pill disabled → 省略（落 TextStyle 默认关闭）。"""
    report = _full_report(
        italic_shear=0.0,
        main_glow_blur=0, main_glow_rgba=[],
        main_stroke_frac=0.0, main_stroke_rgba=[],
        sub_stroke_frac=0.0, sub_stroke_rgba=[],
        main_pill={"enabled": False},
        pill={"enabled": False},
        sub_color_rgb=[],
    )
    preset = ets._report_to_preset(report)
    assert "italic_shear" not in preset
    assert "main_glow_blur" not in preset and "main_glow_rgba" not in preset
    assert "main_stroke_frac" not in preset and "main_stroke_rgba" not in preset
    assert "sub_stroke_frac" not in preset
    assert "main_pill" not in preset
    assert "pill" not in preset
    assert "sub_color_rgb" not in preset


def test_report_to_preset_glow_needs_both_color_and_blur():
    """发光只给模糊半径、没给颜色 → 不写（避免半残发光）。"""
    p1 = ets._report_to_preset(_full_report(main_glow_blur=14, main_glow_rgba=[]))
    assert "main_glow_blur" not in p1
    p2 = ets._report_to_preset(
        _full_report(main_glow_blur=14, main_glow_rgba=[255, 230, 240, 200])
    )
    assert p2["main_glow_blur"] == 14
    assert p2["main_glow_rgba"] == [255, 230, 240, 200]


def test_font_character_maps_to_candidates():
    """serif → Georgia/Times；rounded/bold/other → 省略（走 TextStyle 默认圆体）。"""
    serif = ets._report_to_preset(_full_report(font_character="serif"))
    assert serif["font_candidates"] and "Georgia" in serif["font_candidates"][0]

    for ch in ("rounded", "bold", "other"):
        p = ets._report_to_preset(_full_report(font_character=ch))
        assert "font_candidates" not in p, f"{ch} 不该写 font_candidates"


def test_report_to_preset_drops_non_textstyle_fields():
    """headline / subtitle / notes / font_character 不进预设（避免 deserialize_style 刷 warning）。"""
    preset = ets._report_to_preset(_full_report())
    for k in ("headline", "subtitle", "notes", "font_character",
              "emphasis_words", "main_fill", "tilt", "base_shape"):
        assert k not in preset, f"预设不该含非 TextStyle 字段 {k}"


# ---------- slug / NN / id 分配 ----------

def test_slugify():
    assert ets._slugify("Magenta Italic!") == "magenta_italic"
    assert ets._slugify("  紫渐变  ") == "style"  # 全非 ASCII → 兜底
    assert ets._slugify("") == "style"


def test_alloc_id_dedup():
    taken = {"neon", "neon_2"}
    assert ets._alloc_id("fresh", taken) == "fresh"
    assert ets._alloc_id("neon", taken) == "neon_3"


def test_existing_indices_and_ids(tmp_path):
    (tmp_path / "01-neon_pill.json").write_text("{}")
    (tmp_path / "12-view_outline.json").write_text("{}")
    (tmp_path / "not-a-preset.txt").write_text("x")
    assert ets._existing_indices(tmp_path) == {1, 12}
    assert ets._existing_ids(tmp_path) == {"neon_pill", "view_outline"}


# ---------- 端到端 main：直出 → 拼装 → 校验试渲 → 落预设 + 预览 + manifest ----------

def test_main_writes_preset_preview_and_manifest(tmp_path, monkeypatch):
    img1 = tmp_path / "a.png"
    img2 = tmp_path / "b.jpg"
    _make_image(img1)
    _make_image(img2)
    out_dir = tmp_path / "_reports"
    presets_dir = tmp_path / "text_styles"
    presets_dir.mkdir()
    # 预置一个 03-* 占位，验证 NN 从 04 起、id 撞名去重
    (presets_dir / "03-purple_card.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(ets, "analyze_with_fallback", _StubAnalyze([
        _full_report(id="purple_card", label="A"),       # id 撞已存在 → purple_card_2
        _full_report(id="steel_blue", label="B", block_rotate_deg=0.0),
    ]))
    monkeypatch.setattr(
        ets.sys, "argv",
        ["extract_text_style", "--images", str(img1), str(img2),
         "--out", str(out_dir), "--presets-dir", str(presets_dir)],
    )

    rc = ets.main()
    assert rc == 0

    # 预设落盘：NN 从 04 起，id 撞名加后缀
    assert (presets_dir / "04-purple_card_2.json").exists()
    assert (presets_dir / "05-steel_blue.json").exists()
    p1 = json.loads((presets_dir / "04-purple_card_2.json").read_text(encoding="utf-8"))
    assert p1["id"] == "purple_card_2"
    assert p1["main_size_frac"] == 0.15

    # 原始输出存档 + 缩略预览
    assert (out_dir / "a.json").exists()
    assert (out_dir / "b.json").exists()
    assert (out_dir / "_preview" / "04-purple_card_2.png").exists()
    assert (out_dir / "_preview" / "05-steel_blue.png").exists()

    # manifest 汇总
    manifest = json.loads((out_dir / "_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 2
    assert all(e["ok"] for e in manifest)
    assert manifest[0]["preset"] == "04-purple_card_2.json"
    assert manifest[0]["preset_id"] == "purple_card_2"
    assert manifest[0]["preview"] == "_preview/04-purple_card_2.png"


def test_main_swallows_single_image_failure(tmp_path, monkeypatch):
    """中间那张 gemini 抛错，前后两张正常 → 整批不中断，失败图记进 manifest。"""
    imgs = [tmp_path / n for n in ("good.png", "bad.png", "good2.png")]
    for p in imgs:
        _make_image(p)
    out_dir = tmp_path / "_reports"
    presets_dir = tmp_path / "text_styles"

    monkeypatch.setattr(ets, "analyze_with_fallback", _StubAnalyze([
        _full_report(id="g1"),
        RuntimeError("backend down"),
        _full_report(id="g2"),
    ]))
    monkeypatch.setattr(
        ets.sys, "argv",
        ["extract_text_style", "--images", *[str(p) for p in imgs],
         "--out", str(out_dir), "--presets-dir", str(presets_dir)],
    )

    rc = ets.main()
    assert rc == 0

    manifest = json.loads((out_dir / "_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 3
    assert manifest[0]["ok"] is True
    assert manifest[1]["ok"] is False and "error" in manifest[1]
    assert manifest[2]["ok"] is True
    # 成功两张落了预设（NN 01、02），失败那张没有
    assert (presets_dir / "01-g1.json").exists()
    assert (presets_dir / "02-g2.json").exists()
    assert not any(presets_dir.glob("*-bad*.json"))


def test_main_skips_when_validation_fails(tmp_path, monkeypatch):
    """校验/试渲抛错 → 标红、不落预设，但原始输出仍存档、整批继续。"""
    img = tmp_path / "x.png"
    _make_image(img)
    out_dir = tmp_path / "_reports"
    presets_dir = tmp_path / "text_styles"

    monkeypatch.setattr(ets, "analyze_with_fallback", _StubAnalyze([_full_report(id="boom")]))

    def _boom(preset, preview_path, title):
        raise ValueError("render exploded")

    monkeypatch.setattr(ets, "_validate_and_preview", _boom)
    monkeypatch.setattr(
        ets.sys, "argv",
        ["extract_text_style", "--images", str(img),
         "--out", str(out_dir), "--presets-dir", str(presets_dir)],
    )

    rc = ets.main()
    assert rc == 0
    # 原始输出存档了，但预设没落
    assert (out_dir / "x.json").exists()
    assert not list(presets_dir.glob("*.json"))
    manifest = json.loads((out_dir / "_manifest.json").read_text(encoding="utf-8"))
    assert manifest[0]["ok"] is False
    assert "validate" in manifest[0]["error"]


def test_validate_and_preview_renders_real_png(tmp_path):
    """真渲一张：deserialize_style + add_headline_im 跑通，预览 PNG 落盘且非空。"""
    preset = ets._report_to_preset(_full_report())
    preset["id"] = "real_render"
    preview = tmp_path / "_preview" / "99-real_render.png"

    ets._validate_and_preview(preset, preview, "Sample Title")

    assert preview.exists()
    assert preview.stat().st_size > 0


def test_main_handles_missing_file(tmp_path, monkeypatch):
    """--images 指了个不存在的文件 → 记 error、不抛、rc 仍 0、不调 analyze_with_fallback。"""
    missing = tmp_path / "nope.png"
    out_dir = tmp_path / "_reports"
    presets_dir = tmp_path / "text_styles"

    stub = _StubAnalyze([])  # 不该被调用
    monkeypatch.setattr(ets, "analyze_with_fallback", stub)
    monkeypatch.setattr(
        ets.sys, "argv",
        ["extract_text_style", "--images", str(missing),
         "--out", str(out_dir), "--presets-dir", str(presets_dir)],
    )

    rc = ets.main()
    assert rc == 0
    manifest = json.loads((out_dir / "_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 1
    assert manifest[0]["ok"] is False
    assert manifest[0]["error"] == "file not found"
    assert stub.calls == 0


# ---------- 图片发现：排除下划线产物目录与 .DS_Store ----------

def test_discover_images_filters_products_and_dotfiles(tmp_path):
    (tmp_path / "keep1.png").write_bytes(b"x")
    (tmp_path / "keep2.JPG").write_bytes(b"x")
    (tmp_path / ".DS_Store").write_bytes(b"x")
    (tmp_path / "_skip.png").write_bytes(b"x")  # 下划线开头视为产物
    (tmp_path / "note.txt").write_bytes(b"x")   # 非图片后缀
    (tmp_path / "_reports").mkdir()             # 产物目录

    found = {p.name for p in ets._discover_images(tmp_path)}
    assert found == {"keep1.png", "keep2.JPG"}


def test_discover_images_missing_dir_returns_empty(tmp_path):
    assert ets._discover_images(tmp_path / "nope") == []


# ---------- 无图可分析时早退、不调 client ----------

def test_main_no_images_returns_error(tmp_path, monkeypatch):
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    monkeypatch.setattr(ets, "_DEFAULT_INPUT_DIR", empty_dir)

    def _boom(*a, **kw):
        raise AssertionError("无图时不应调用 analyze_with_fallback")

    monkeypatch.setattr(ets, "analyze_with_fallback", _boom)
    monkeypatch.setattr(ets.sys, "argv", ["extract_text_style"])

    rc = ets.main()
    assert rc == 1
