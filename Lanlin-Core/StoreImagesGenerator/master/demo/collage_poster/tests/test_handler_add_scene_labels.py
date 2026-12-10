from PIL import Image

from demo.collage_poster.handlers.add_scene_labels import handle_add_scene_labels


def test_add_scene_labels_draws_four_theme_caption_pills():
    base = Image.new("RGBA", (600, 900), (0, 0, 0, 0))
    theme = {"primary_color": "#5A704A", "title_text_color": "#20251E", "hero_scene_labels": "Track daily | Eat smarter | See progress | Feel stronger"}
    out = handle_add_scene_labels(None, [base, theme], {"centers": [[.2,.2],[.8,.2],[.2,.8],[.8,.8]], "font_size_frac": .03})
    assert out.size == base.size
    for x, y in ((120,180),(480,180),(120,720),(480,720)):
        assert out.getpixel((x, y))[3] > 0


def test_add_scene_labels_has_nonempty_fallback_captions():
    base = Image.new("RGBA", (400, 600), (0, 0, 0, 0))
    theme = {"primary_color": "#5A704A", "title_text_color": "#20251E"}
    out = handle_add_scene_labels(None, [base, theme], {})
    assert out.getbbox() is not None
