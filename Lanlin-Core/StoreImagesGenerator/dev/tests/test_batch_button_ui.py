from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STYLE = ROOT / "static" / "style.css"


def _css_block(selector: str) -> str:
    css = STYLE.read_text(encoding="utf-8")
    start = css.index(selector)
    end = css.index("}", start) + 1
    return css[start:end]


def test_batch_button_stays_inside_sidebar_and_list_reserves_bottom_space():
    button = _css_block("#batch-generate-btn")
    product_list = _css_block(".product-list")

    assert "bottom: 0" in button
    assert "bottom: -20px" not in button
    assert "padding-bottom:" in product_list
