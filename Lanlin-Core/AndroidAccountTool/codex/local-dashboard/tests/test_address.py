from address_cleaner.address import generate_candidates, normalize_address


def test_generate_candidates_from_house_to_district() -> None:
    candidates = generate_candidates(" 山东省 潍坊市寒亭区开元街道张金杨孟村93号 ")

    assert [(item.address, item.level) for item in candidates] == [
        ("山东省潍坊市寒亭区开元街道张金杨孟村93号", "house_number"),
        ("山东省潍坊市寒亭区开元街道张金杨孟村", "village"),
        ("山东省潍坊市寒亭区开元街道", "street"),
        ("山东省潍坊市寒亭区", "district"),
    ]


def test_generate_road_candidate() -> None:
    candidates = generate_candidates("某省某市某区幸福路18号")

    assert [item.address for item in candidates] == [
        "某省某市某区幸福路18号",
        "某省某市某区幸福路",
        "某省某市某区",
    ]


def test_normalize_empty_value() -> None:
    assert normalize_address(None) == ""

