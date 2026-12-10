from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from android_account.operations.introduction_generation import (
    OpenAIIntroductionClient,
    diversity_profile,
    generate_distinct_introduction,
)
from android_account.operations.introductions import (
    IntroductionTarget,
    append_cache_entry,
    assess_similarity,
    assess_opening_similarity,
    cached_content,
    existing_introductions,
    extract_unique_name,
    load_introduction_cache,
    save_introduction_cache,
    select_introduction_targets,
    validate_generated_content,
)


def registration(source_id: str, account: str, user_info: Any) -> dict:
    return {
        "record_id": f"registration-{source_id}",
        "fields": {
            "账号": [{"text": account}],
            "关联": [{"record_ids": [source_id]}],
            "用户信息": user_info,
        },
    }


def account(source_id: str, account_series: str, introduction: str = "") -> dict:
    return {
        "record_id": f"account-{source_id}",
        "fields": {
            "谷歌账号系列": account_series,
            "关联账号": [{"record_id": source_id}],
            "申请开发者时候的介绍": introduction,
        },
    }


def material(source_id: str, user_info: Any) -> dict:
    return {
        "record_id": f"material-{source_id}",
        "fields": {
            "映射谷歌账号": [{"record_id": source_id}],
            "人员信息": user_info,
        },
    }


def test_extract_unique_name_is_strict() -> None:
    assert extract_unique_name([{"text": "张三"}]) == ("张三", None)
    assert extract_unique_name([{"text": "John Smith"}]) == ("John Smith", None)
    assert extract_unique_name([{"text": "张三 男 1990年 其他资料"}]) == ("张三", None)
    assert extract_unique_name([{"text": "张三"}, {"text": "李四"}])[0] is None
    assert extract_unique_name(None)[0] is None


def test_select_targets_skips_existing_and_multiple_names() -> None:
    registrations = [
        registration("source-1", "GG-1", [{"text": "张三"}]),
        registration("source-2", "GG-2", [{"text": "John Smith"}]),
        registration("source-3", "GG-3", [{"text": "张三"}, {"text": "李四"}]),
        registration("source-4", "GG-4", [{"text": "王五"}]),
    ]
    accounts = [
        account("source-1", "GG-1"),
        account("source-2", "GG-2"),
        account("source-3", "GG-3"),
        account("source-4", "GG-4", "已有介绍"),
    ]

    selection = select_introduction_targets(registrations, accounts)

    assert [(item.account_series, item.language) for item in selection.targets] == [
        ("GG-1", "zh"),
        ("GG-2", "en"),
    ]
    assert {item.reason for item in selection.skipped} == {
        "人员信息包含多个姓名",
        "已有开发者介绍",
    }


def test_select_targets_reads_names_from_material_records() -> None:
    registrations = [
        registration("source-1", "GG-1", [{"text": "注册进度中的旧姓名"}]),
        registration("source-2", "GG-2", [{"text": "Ignored Name"}]),
        registration("source-3", "GG-3", [{"text": "Ignored Name"}]),
    ]
    accounts = [
        account("source-1", "GG-1"),
        account("source-2", "GG-2"),
        account("source-3", "GG-3"),
    ]
    materials = [
        material("source-1", [{"text": "张三"}]),
        material("source-2", None),
        material("source-3", [{"text": "John Smith"}, {"text": "Jane Doe"}]),
    ]

    selection = select_introduction_targets(registrations, accounts, materials)

    assert [
        (item.account_series, item.developer_name, item.language)
        for item in selection.targets
    ] == [("GG-1", "张三", "zh")]
    assert {item.reason for item in selection.skipped} == {
        "人员信息中未识别到姓名",
        "人员信息包含多个姓名",
    }


def test_similarity_uses_multiple_dimensions() -> None:
    history = [
        "我叫张三，希望申请成为Android开发者。我关注应用稳定性和用户体验，"
        "会使用Google Play管理中心上传AAB并观察崩溃率和ANR，发布前检查隐私政策和权限说明。"
    ]
    copied = (
        "我叫李四，希望申请成为Android开发者。我关注应用稳定性和用户体验，"
        "会使用Google Play管理中心上传AAB并观察崩溃率和ANR，发布前检查隐私政策和权限说明。"
    )
    different = (
        "李四计划从数据安全披露与权限最小化开始整理发布资料。测试阶段会先核对商店页面，"
        "再通过测试轨道验证AAB兼容性；上线后结合用户反馈、崩溃和ANR数据安排修复与复盘。"
    )

    copied_result = assess_similarity(copied, history)
    different_result = assess_similarity(different, history)

    assert not copied_result.accepted
    assert copied_result.reasons
    assert copied_result.score > different_result.score


def test_similarity_rejects_match_against_any_history_entry() -> None:
    candidate = (
        "我叫李四，希望申请成为Android开发者。我关注应用稳定性和用户体验，"
        "会使用Google Play管理中心上传AAB并观察崩溃率和ANR，发布前检查隐私政策和权限说明。"
    )
    copied_history = candidate.replace("李四", "张三")
    unrelated_but_structurally_close = (
        "发布流程需要结合质量管理、用户体验、合规检查、运行监控和后续维护，"
        "我会按照计划逐项推进并持续复盘。"
    )

    result = assess_similarity(candidate, [copied_history, unrelated_but_structurally_close])

    assert not result.accepted
    assert "全文措辞高度相似" in result.reasons


def test_opening_similarity_is_a_separate_batch_constraint() -> None:
    first = "您好，感谢您阅读我的开发者申请说明。我是张三，希望申请成为Android开发者。"
    second = "您好，感谢您阅读我的开发者申请说明。我是李四，希望申请成为Android开发者。"
    different = "尊敬的Google Play审核团队，您好。我叫王五，希望申请成为Android开发者。"

    repeated = assess_opening_similarity(second, [first])
    distinct = assess_opening_similarity(different, [first])

    assert not repeated.accepted
    assert repeated.score >= 0.82
    assert distinct.accepted


def test_existing_introductions_normalizes_feishu_text_shapes() -> None:
    records = [
        {"fields": {"申请开发者时候的介绍": "第一份介绍"}},
        {
            "fields": {
                "申请开发者时候的介绍": [
                    {"text": "第二份介绍"},
                    {"text": "第二段"},
                ]
            }
        },
        {"fields": {"申请开发者时候的介绍": None}},
    ]

    assert existing_introductions(records) == ["第一份介绍", "第二份介绍\n第二段"]


def generation_config() -> dict:
    return {
        "prompt_version": "v4",
        "model": "test-model",
        "candidate_count": 3,
        "max_attempts": 2,
        "base_instructions": "test",
        "perspectives": ["p1", "p2"],
        "primary_focuses": ["f1", "f2"],
        "topic_orders": [["android", "quality"], ["play", "release"]],
        "styles": ["s1", "s2"],
        "opening_modes": ["o1", "o2"],
    }


def test_generation_config_has_multiple_opening_families() -> None:
    from android_account.operations.introduction_generation import load_generation_config

    config = load_generation_config()
    assert len(config["opening_modes"]) >= 12


def valid_chinese_content(name: str) -> str:
    core = (
        f"我叫{name}，希望以认真务实的态度参与Android客户端开发。"
        "我关注应用稳定性、设备兼容和用户体验，并会在Google Play管理中心规范完成应用创建。"
        "发布前，我会核对商店详情页、隐私政策、权限说明和数据安全披露，使用AAB上传到测试轨道，"
        "经过验证后再安排正式发布和分阶段放量。上线后，我会持续观察Play Console中的崩溃率和ANR，"
        "结合用户反馈定位问题、完成修复并复盘版本过程。"
    )
    return core + "我会保持谨慎、清晰和负责的工作方式，持续改善应用质量。" * 8 + "感谢阅读，期待获得开发者机会。"


class FakeGenerationClient:
    model = "fake-model"

    def generate_candidates(self, target, config, profile, avoidance):
        return [
            {"content": valid_chinese_content(target.developer_name)},
            {"content": valid_chinese_content(target.developer_name) + "进一步学习。"},
            {"content": valid_chinese_content(target.developer_name) + "持续实践。"},
        ]


class OpeningAwareGenerationClient:
    model = "fake-model"

    def generate_candidates(self, target, config, profile, avoidance):
        repeated = valid_chinese_content(target.developer_name)
        distinct = repeated.replace(
            f"我叫{target.developer_name}，希望以认真务实的态度参与Android客户端开发。",
            "您好，感谢您阅读我的开发者申请说明。"
            f"我是{target.developer_name}，希望申请成为Android开发者。",
        )
        return [{"content": repeated}, {"content": distinct}, {"content": distinct}]


def test_generation_selects_valid_candidate_and_profile_is_stable() -> None:
    target = IntroductionTarget("record-1", "GG-1", "张三", "zh")
    config = generation_config()

    generated = generate_distinct_introduction(
        target, [], config, FakeGenerationClient()  # type: ignore[arg-type]
    )

    assert generated.content.startswith("我叫张三")
    assert generated.assessment.accepted
    assert diversity_profile(target, config, 0) == diversity_profile(target, config, 0)
    second_target = IntroductionTarget("record-2", "GG-2", "李四", "zh")
    assert diversity_profile(target, config, 0) != diversity_profile(
        second_target, config, 0
    )


def test_generation_rejects_opening_repeated_in_current_batch() -> None:
    target = IntroductionTarget("record-1", "GG-1", "张三", "zh")
    config = generation_config()
    prior = valid_chinese_content("李四")

    generated = generate_distinct_introduction(
        target,
        [],
        config,
        OpeningAwareGenerationClient(),  # type: ignore[arg-type]
        opening_history=[prior],
    )

    assert generated.content.startswith("您好，感谢您阅读")


def test_content_validation_allows_name_after_natural_opening() -> None:
    content = valid_chinese_content("张三").replace(
        "我叫张三，希望以认真务实的态度参与Android客户端开发。",
        "您好，感谢您阅读我的开发者申请说明。"
        "我是张三，在应用质量方面会保持认真务实的态度。",
    )

    assert validate_generated_content(content, "张三", "zh") == ()


def test_content_validation_allows_natural_opening_without_name() -> None:
    content = valid_chinese_content("张三").replace(
        "我叫张三，希望以认真务实的态度参与Android客户端开发。",
        "您好，感谢您阅读这份开发者申请说明。",
    )

    assert "张三" not in content
    assert validate_generated_content(content, "张三", "zh") == ()


def test_content_validation_rejects_awkward_name_and_missing_ending() -> None:
    awkward = valid_chinese_content("张三").replace(
        "我叫张三，希望以认真务实的态度参与Android客户端开发。",
        "我关注移动应用质量。作为申请人张三，希望参与Android客户端开发。",
    )
    missing_ending = valid_chinese_content("张三").replace(
        "感谢阅读，期待获得开发者机会。", "我会继续认真完成后续工作。"
    )

    assert "姓名与申请人身份衔接生硬" in validate_generated_content(
        awkward, "张三", "zh"
    )
    assert "中文结尾需自然表达感谢和期待" in validate_generated_content(
        missing_ending, "张三", "zh"
    )


def test_content_validation_rejects_abstract_openings() -> None:
    first = valid_chinese_content("张三").replace(
        "我叫张三，希望以认真务实的态度参与Android客户端开发。",
        "对Google Play发布流程的理解，应落实在每次检查中。"
        "我叫张三，希望参与Android客户端开发。",
    )
    second = valid_chinese_content("张三").replace(
        "我叫张三，希望以认真务实的态度参与Android客户端开发。",
        "希望通过申请Android开发者账号，建立完整的应用流程。"
        "我是张三，会认真参与Android客户端开发。",
    )

    assert "中文开头表达生硬或过于抽象" in validate_generated_content(
        first, "张三", "zh"
    )
    assert "中文开头表达生硬或过于抽象" in validate_generated_content(
        second, "张三", "zh"
    )


def test_content_validation_rejects_learning_as_application_focus() -> None:
    content = valid_chinese_content("张三").replace(
        "我叫张三，希望以认真务实的态度参与Android客户端开发。",
        "您好，感谢您阅读我的开发者申请说明。"
        "我正在学习Android开发，希望逐步积累完整的应用发布经验。",
    )

    assert "不应把学习或积累经验作为申请主线" in validate_generated_content(
        content, "张三", "zh"
    )


def test_content_validation_rejects_abrupt_openings() -> None:
    first = valid_chinese_content("张三").replace(
        "我叫张三，希望以认真务实的态度参与Android客户端开发。",
        "应用上线前，我最重视关键功能能否稳定运行。"
        "我是张三，希望申请成为Android开发者。",
    )
    second = valid_chinese_content("张三").replace(
        "我叫张三，希望以认真务实的态度参与Android客户端开发。",
        "我申请Android开发者账号，计划按规范完成应用发布。"
        "我是张三，会认真参与Android客户端开发。",
    )

    assert "中文开头缺少自然的申请语境" in validate_generated_content(
        first, "张三", "zh"
    )
    assert "中文开头缺少自然的申请语境" in validate_generated_content(
        second, "张三", "zh"
    )


class FakeResponse:
    def __init__(self, payload: dict):
        self.payload = payload

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_: object) -> None:
        return None


def test_openai_client_uses_structured_response() -> None:
    requests = []
    candidates = [
        {"content": "one", "focus": "f", "structure": ["a"], "style": "s"},
        {"content": "two", "focus": "f", "structure": ["b"], "style": "s"},
        {"content": "three", "focus": "f", "structure": ["c"], "style": "s"},
    ]

    def opener(request, **_: object):
        requests.append(request)
        return FakeResponse(
            {
                "output": [
                    {
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps({"candidates": candidates}),
                            }
                        ]
                    }
                ]
            }
        )

    client = OpenAIIntroductionClient(
        "test-key",
        model="test-model",
        base_url="https://gateway.example/v1",
        opener=opener,
    )
    target = IntroductionTarget("record-1", "GG-1", "张三", "zh")
    result = client.generate_candidates(
        target, generation_config(), diversity_profile(target, generation_config(), 0), []
    )

    assert result == candidates
    body = json.loads(requests[0].data.decode("utf-8"))
    assert requests[0].full_url == "https://gateway.example/v1/responses"
    assert body["text"]["format"]["type"] == "json_schema"
    assert "张三" in body["input"]
    assert "GG-1" not in body["input"]


def test_openai_client_normalizes_responses_url() -> None:
    assert OpenAIIntroductionClient(
        "test-key", model="test-model", base_url="https://gateway.example"
    ).responses_url == "https://gateway.example/v1/responses"
    assert OpenAIIntroductionClient(
        "test-key",
        model="test-model",
        base_url="https://gateway.example/openai/v1/responses/",
    ).responses_url == "https://gateway.example/openai/v1/responses"


def test_cache_round_trip(tmp_path: Path) -> None:
    target = IntroductionTarget("record-1", "GG-1", "张三", "zh")
    assessment = assess_similarity("不同的内容", [])
    cache = {"cache_version": 1, "entries": []}
    append_cache_entry(
        cache, target, "v1", "缓存内容", assessment, model="test-model"
    )
    path = tmp_path / "cache.json"

    save_introduction_cache(cache, path)
    loaded = load_introduction_cache(path)

    assert cached_content(loaded, target, "v1")["content"] == "缓存内容"  # type: ignore[index]
