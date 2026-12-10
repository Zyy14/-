from core.android_page_planner import plan_android_pages


def test_planner_assigns_call_and_chat_without_duplicate_sources():
    result = plan_android_pages(
        [
            {"source_page": 1, "role": "gallery", "confidence": 0.8},
            {"source_page": 2, "role": "profile", "confidence": 0.9},
            {"source_page": 3, "role": "call", "confidence": 0.95},
            {"source_page": 4, "role": "chat", "confidence": 0.92},
            {"source_page": 5, "role": "chat_list", "confidence": 0.7},
        ],
        seed=7,
    )
    assert len(result.pages) == 5
    assert {page.role for page in result.pages} >= {"call", "chat"}
    assert len({page.source_page for page in result.pages}) == 5
    assert result.pages[2].layout_profile == "large_call"


def test_planner_is_deterministic_and_falls_back_for_low_confidence():
    candidates = [{"source_page": 1, "role": "unknown", "confidence": 0.1}]
    first = plan_android_pages(candidates, seed=11)
    second = plan_android_pages(candidates, seed=11)
    assert first.to_dict() == second.to_dict()
    assert all(page.role == "showcase" for page in first.pages)
    assert any("low_confidence" in warning["code"] for warning in first.warnings)

