from core.android_content import normalize_chat_copy, normalize_title_candidates


def test_normalize_chat_copy_keeps_three_to_four_messages_and_safe_sides():
    result = normalize_chat_copy({"messages": [{"side": "left", "text": "Hello"}]})
    assert len(result["messages"]) == 3
    assert {item["side"] for item in result["messages"]} <= {"left", "right"}


def test_normalize_title_candidates_returns_short_english_titles():
    result = normalize_title_candidates(["Meet New People", "A very long title with many words"])
    assert result[0]["text"] == "Meet New People"
    assert all(2 <= len(item["text"].split()) <= 4 for item in result)

