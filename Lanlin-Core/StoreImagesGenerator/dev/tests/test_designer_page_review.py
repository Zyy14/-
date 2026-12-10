"""单页质检：不合格再出一张，留分高的；评分失败不挡已经出好的图。"""
from __future__ import annotations

from PIL import Image

from core.designer.page_review import judge, keep_best, review_prompt


def _image(color):
    return Image.new("RGBA", (4, 4), color)


def _report(score, passed, hint="fix the hand"):
    return {
        "score": score,
        "passed": passed,
        "hard_fail": not passed,
        "summary": "",
        "issues": [],
        "retry_hint": hint,
        "dimensions": {"person_anatomy": score},
    }


def test_prompt_tells_face_swap_apart_from_redrawn_screenshot():
    text = review_prompt(check_screenshot=True)
    assert "只换掉屏幕里人物的脸，不算改截图" in text
    assert "图 3" in text
    assert "图 3" not in review_prompt(check_screenshot=False)


def test_low_screenshot_score_fails_even_if_model_says_passed():
    judged = judge(
        {
            "passed": True,
            "hard_fail": False,
            "summary": "看起来没问题",
            "issues": [],
            "retry_hint": "restore the screenshot UI",
            "dimensions": {"person_anatomy": 90, "screenshot_fidelity": 20},
        },
        check_screenshot=True,
    )
    assert judged["passed"] is False
    assert judged["score"] == 55


def test_keep_best_stops_when_the_first_image_passes():
    calls = []

    def produce(_hint):
        calls.append("again")
        return _image((0, 255, 0, 255))

    image, selection = keep_best(_image((255, 0, 0, 255)), produce, lambda _img: _report(90, True))
    assert calls == []
    assert image.getpixel((0, 0))[0] == 255
    assert selection["selected_attempt"] == 1
    assert selection["passed"] is True


def test_keep_best_retries_once_and_picks_the_higher_score():
    calls = []

    def produce(hint):
        calls.append(hint)
        return _image((0, 255, 0, 255))

    image, selection = keep_best(
        _image((255, 0, 0, 255)),
        produce,
        lambda img: _report(40, False) if img.getpixel((0, 0))[0] == 255 else _report(80, True),
    )
    assert calls == ["fix the hand"]
    assert image.getpixel((0, 0))[1] == 255
    assert selection["selected_attempt"] == 2


def test_keep_best_keeps_the_first_when_the_retry_scores_lower():
    image, selection = keep_best(
        _image((255, 0, 0, 255)),
        lambda _hint: _image((0, 0, 255, 255)),
        lambda img: _report(70, False) if img.getpixel((0, 0))[0] == 255 else _report(30, False),
    )
    assert image.getpixel((0, 0))[0] == 255
    assert selection["selected_attempt"] == 1


def test_keep_best_uses_the_existing_image_when_review_fails():
    calls = []

    def produce(_hint):
        calls.append("again")
        return _image((0, 255, 0, 255))

    image, selection = keep_best(_image((255, 0, 0, 255)), produce, lambda _img: None)
    assert calls == []
    assert image.getpixel((0, 0))[0] == 255
    assert selection["selected_score"] is None
