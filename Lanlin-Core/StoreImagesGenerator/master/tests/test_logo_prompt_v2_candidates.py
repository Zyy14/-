import pytest

from core.logo_prompt_v2.candidates import CandidateBatchService
from core.logo_prompt_v2.store import PromptDataStore


def test_update_prunes_old_versions_beyond_keep_limit(tmp_path):
    """每个 batch 的 versions/ 只保留最近 30 个，current.json 不受影响（仓库资源治理）。"""
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"dimensions": []}, [])
    batch_id = batch["batch_id"]
    version = batch["version"]
    for _ in range(40):
        result = service.update(batch_id, version, [])
        version = result["version"]

    versions_dir = tmp_path / "candidate-batches" / batch_id / "versions"
    files = sorted(int(p.stem) for p in versions_dir.glob("*.json"))

    assert len(files) == 30
    assert files == list(range(version - 29, version + 1))
    assert service.get(batch_id)["version"] == version


def test_candidate_update_does_not_change_active_package(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "analysis_one", "dimensions": [{"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "old", "source": "analysis_one"}]}, ["seed_one"])
    updated = service.update(batch["batch_id"], batch["version"], [{"op": "replace_fragment", "dimension_id": "text_form", "prompt_fragment": "new"}])
    assert updated["version"] == 2
    assert updated["dimensions"][0]["prompt_fragment"] == "new"


def test_candidate_restore_and_promote_to_draft_are_versioned(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "analysis_one", "dimensions": [{"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "old", "source": "analysis_one"}]}, [])
    updated = service.update(batch["batch_id"], 1, [{"op": "replace_fragment", "dimension_id": "text_form", "prompt_fragment": "new"}])
    restored = service.restore_dimensions(batch["batch_id"], updated["version"], 1, ["text_form"])
    assert restored["version"] == 3
    assert restored["dimensions"][0]["prompt_fragment"] == "old"
    promoted = service.promote_to_draft(restored["batch_id"], ["text_form"])
    assert promoted["theme"] == "word"
    assert promoted["dimensions"][0]["options"][0]["prompt_fragment"] == "old"


def test_candidate_update_rejects_stale_version(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"dimensions": []}, [])
    service.update(batch["batch_id"], 1, [])
    try:
        service.update(batch["batch_id"], 1, [])
    except ValueError as exc:
        assert str(exc) == "version_conflict"
    else:
        raise AssertionError("stale candidate update was accepted")


def test_add_option_preserves_original_prompt_fragment_as_selectable_option(tmp_path):
    # 回归测试：新增备选表达之前，维度只有 prompt_fragment（没有 options）。新增后，
    # 原表达必须被物化成一个真实 option，不能在 promote_to_draft 时静默消失。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original wording", "sources": []},
    ]}, [])

    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "name_zh": "备选一", "prompt_fragment": "alternative wording"},
    ])

    options = updated["dimensions"][0]["options"]
    fragments = {option["prompt_fragment"] for option in options}
    assert fragments == {"original wording", "alternative wording"}
    # 原表达物化后的 id 必须是「维度专属默认 id」，不是字面 "default"（那是死代码遗留）。
    default_option = next(o for o in options if o["prompt_fragment"] == "original wording")
    assert default_option["id"] == "text_form-default"

    package = service.promote_to_draft(batch["batch_id"], [])
    promoted_fragments = {o["prompt_fragment"] for o in package["dimensions"][0]["options"]}
    assert promoted_fragments == {"original wording", "alternative wording"}


def test_add_option_second_time_does_not_re_materialize_default(tmp_path):
    # 第二次 add_option 时维度已经有 options 了，不应该再重复物化默认项。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original wording", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "prompt_fragment": "alt one"},
    ])
    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-2", "prompt_fragment": "alt two"},
    ])
    default_options = [o for o in updated["dimensions"][0]["options"] if o["id"] == "text_form-default"]
    assert len(default_options) == 1


def test_replace_fragment_after_add_option_syncs_materialized_default(tmp_path):
    # 回归测试：add_option 会把原表达物化成一个真实 option（id={dimension_id}-default）。
    # 之后用户如果通过 replace_fragment 改顶部 textarea 的表达，promote_to_draft 只读
    # options（非空时不再看顶层 prompt_fragment），materialize 出来的默认 option 必须
    # 跟着同步更新，否则预览/发布结果会用物化时的旧文案，和 UI 上刚保存的新文案不一致。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original wording", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "prompt_fragment": "alt wording"},
    ])
    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "replace_fragment", "dimension_id": "text_form", "prompt_fragment": "EDITED wording"},
    ])
    default_option = next(o for o in updated["dimensions"][0]["options"] if o["id"] == "text_form-default")
    assert default_option["prompt_fragment"] == "EDITED wording"

    package = service.promote_to_draft(batch["batch_id"], [])
    promoted_default = next(o for o in package["dimensions"][0]["options"] if o["id"] == "text_form-default")
    assert promoted_default["prompt_fragment"] == "EDITED wording"


def test_add_dimension_rejects_duplicate_id(tmp_path):
    # 回归测试：维度 ID 与已有维度冲突时，旧实现会静默忽略这次 add_dimension（不追加、
    # 不报错），但依然把 version+1 并落盘，前端据此显示"已保存"——用户看不到新维度，
    # 却拿到"成功"提示，体感就是"点击新增无效"。这里必须显式报错，不能悄悄吞掉。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "x", "sources": []},
    ]}, [])

    with pytest.raises(ValueError):
        service.update(batch["batch_id"], 1, [
            {"op": "add_dimension", "dimension_id": "text_form", "name_zh": "重复维度"},
        ])

    # 失败的操作不应该产生新版本、也不应该污染 current.json
    reloaded = service.get(batch["batch_id"])
    assert reloaded["version"] == 1
    assert len(reloaded["dimensions"]) == 1


def test_rename_dimension_updates_name_zh(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "旧名字", "prompt_fragment": "x", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "rename_dimension", "dimension_id": "text_form", "name_zh": "新名字"},
    ])
    assert updated["dimensions"][0]["name_zh"] == "新名字"


def test_delete_option_removes_it(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "prompt_fragment": "alt"},
    ])
    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "delete_option", "dimension_id": "text_form", "option_id": "alt-1"},
    ])
    ids = [o["id"] for o in updated["dimensions"][0]["options"]]
    assert "alt-1" not in ids
    assert "text_form-default" in ids


def test_set_option_enabled_disables_only_that_option(tmp_path):
    # 独立开关：禁用一个子项不能连坐同维度其它子项（回归 keep_variant 的误伤）。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "prompt_fragment": "alt"},
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-2", "prompt_fragment": "alt2"},
    ])
    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "set_option_enabled", "dimension_id": "text_form", "option_id": "alt-1", "enabled": False},
    ])
    options = {o["id"]: o["enabled"] for o in updated["dimensions"][0]["options"]}
    assert options["alt-1"] is False
    assert options["text_form-default"] is True
    assert options["alt-2"] is True


def test_set_option_enabled_re_enables_disabled_option(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original", "sources": [],
         "options": [
             {"id": "alt-1", "name_zh": "备选", "prompt_fragment": "alt", "enabled": False, "sources": []},
         ]},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "set_option_enabled", "dimension_id": "text_form", "option_id": "alt-1", "enabled": True},
    ])
    option = next(o for o in updated["dimensions"][0]["options"] if o["id"] == "alt-1")
    assert option["enabled"] is True


def test_update_option_edits_name_and_fragment(tmp_path):
    # 子项编辑：update_option 必须能原地改一个已有子项的中文名和英文片段，
    # 不需要先删除再新增（那样会丢失 option_id，且发布/预览引用旧 id 会失效）。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "name_zh": "备选一", "prompt_fragment": "alt wording"},
    ])

    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "update_option", "dimension_id": "text_form", "option_id": "alt-1", "name_zh": "备选一改", "prompt_fragment": "edited wording"},
    ])

    option = next(o for o in updated["dimensions"][0]["options"] if o["id"] == "alt-1")
    assert option["name_zh"] == "备选一改"
    assert option["prompt_fragment"] == "edited wording"


def test_update_option_on_default_option_syncs_dimension_fragment(tmp_path):
    # 默认子项（text_form-default）是维度顶层 prompt_fragment 的镜像。编辑它时必须
    # 反向同步维度顶层字段，否则 Step 2 顶部 textarea 和这条子项会一直显示不一致的文案
    # （对称于 replace_fragment 编辑顶层字段时同步默认子项的现有逻辑）。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original wording", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "prompt_fragment": "alt wording"},
    ])

    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "update_option", "dimension_id": "text_form", "option_id": "text_form-default", "name_zh": "原始表达", "prompt_fragment": "edited default wording"},
    ])

    assert updated["dimensions"][0]["prompt_fragment"] == "edited default wording"
    default_option = next(o for o in updated["dimensions"][0]["options"] if o["id"] == "text_form-default")
    assert default_option["prompt_fragment"] == "edited default wording"


def test_update_option_partial_payload_only_changes_provided_fields(tmp_path):
    # 只传 prompt_fragment、不传 name_zh 时不应该把已有中文名清空。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "name_zh": "备选一", "prompt_fragment": "alt wording"},
    ])

    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "update_option", "dimension_id": "text_form", "option_id": "alt-1", "prompt_fragment": "only fragment changed"},
    ])

    option = next(o for o in updated["dimensions"][0]["options"] if o["id"] == "alt-1")
    assert option["name_zh"] == "备选一"
    assert option["prompt_fragment"] == "only fragment changed"


def test_delete_default_option_clears_dimension_fragment_when_no_options_remain(tmp_path):
    # 回归测试：默认子项是维度顶层 prompt_fragment 物化出来的。如果只删子项列表里的条目、
    # 不清空顶层字段，下一次 add_option 或 promote_to_draft 会重新从顶层字段物化出一个
    # 新的默认子项，删除操作等于白删（体感就是"删了又自己长回来"）。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original wording", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "prompt_fragment": "alt wording"},
    ])
    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "delete_option", "dimension_id": "text_form", "option_id": "alt-1"},
    ])
    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "delete_option", "dimension_id": "text_form", "option_id": "text_form-default"},
    ])

    assert updated["dimensions"][0]["options"] == []
    assert updated["dimensions"][0]["prompt_fragment"] == ""

    package = service.promote_to_draft(batch["batch_id"], [])
    assert package["dimensions"][0]["options"] == []


def test_delete_default_option_keeps_dimension_fragment_when_other_options_remain(tmp_path):
    # 删默认子项时如果维度还有别的子项存在，不应该清空顶层字段——那个字段此时已经
    # 不再被 promote_to_draft 读取（options 非空），清不清都不影响发布结果，但保留
    # 更符合"只清空真正需要清空的场景"的最小改动原则。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "original wording", "sources": []},
    ]}, [])
    updated = service.update(batch["batch_id"], 1, [
        {"op": "add_option", "dimension_id": "text_form", "option_id": "alt-1", "prompt_fragment": "alt wording"},
    ])

    updated = service.update(batch["batch_id"], updated["version"], [
        {"op": "delete_option", "dimension_id": "text_form", "option_id": "text_form-default"},
    ])

    ids = [o["id"] for o in updated["dimensions"][0]["options"]]
    assert ids == ["alt-1"]
    assert updated["dimensions"][0]["prompt_fragment"] == "original wording"


def test_promote_to_draft_gives_each_untouched_dimension_a_unique_default_option_id(tmp_path):
    # 回归测试：两个以上未手动编辑过的维度（都没有 options，只有 prompt_fragment）
    # 一起 promote 时，旧实现把合成的默认项都叫 "default"，导致 validate_package
    # 的整包级 option id 去重报 "duplicate option id"，发布必然失败。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "analysis_two", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "rounded lettering", "sources": []},
        {"id": "background_style", "name_zh": "背景风格", "prompt_fragment": "soft gradient background", "sources": []},
    ]}, [])

    package = service.promote_to_draft(batch["batch_id"], [])

    option_ids = [option["id"] for dimension in package["dimensions"] for option in dimension["options"]]
    assert len(option_ids) == len(set(option_ids)), f"option ids must be globally unique, got {option_ids}"
    from core.logo_prompt_v2.schema import validate_package
    validate_package(package)  # 不应该抛 "duplicate option id"


def test_promote_to_draft_includes_negative_constraints_against_rounded_corners(tmp_path):
    # 回归测试：图片模型看到 "app icon" 措辞（以及部分维度文案里字面写的 "rounded square
    # app icon frame"）会按视觉惯例自动画圆角。编译模板此前完全没有任何"不要圆角"的防护
    # 说明，是"生成的 Logo 自带圆角"的根因。promote_to_draft 必须显式声明方角约束，并把
    # 它加入 template，否则 compile_prompt 不会把这段文案拼进最终 prompt。
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("word", {"analysis_id": "a1", "dimensions": [
        {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "bold lettering", "sources": []},
    ]}, [])

    package = service.promote_to_draft(batch["batch_id"], [])

    assert "negative_constraints" in package["template"]
    assert "rounded" in package["negative_constraints"].lower()

    from core.logo_prompt_v2.compiler import compile_prompt
    result = compile_prompt(package, {}, {})
    assert "no rounded corners" in result.prompt.lower()


def test_preview_compiles_without_persisting_draft(tmp_path):
    store = PromptDataStore(tmp_path)
    candidates = CandidateBatchService(store)
    analysis = {"analysis_id": "analysis_1", "dimensions": [{
        "id": "text_form", "name_zh": "文字造型", "prompt_fragment": "rounded lettering",
        "sources": [],
    }]}
    batch = candidates.create("word", analysis, [])

    package = candidates.promote_to_draft(batch["batch_id"], ["default"])
    from core.logo_prompt_v2.compiler import compile_prompt
    result = compile_prompt(package, {"app_name": "Momo"}, {})

    assert "rounded lettering" in result.prompt
    assert "Momo" not in "".join(str(p) for p in store.root.glob("**/*"))  # 未落盘任何以 Momo 命名的文件
    with pytest.raises(FileNotFoundError):
        store.read_json(("packages", "word", "draft.json"))


_CUSTOM_DIMS = [{
    "id": "letterform-structure",
    "name_zh": "字形骨架",
    "prompt_fragment": "custom skeleton",
    "options": [],
}]
_TEMPLATE_DIMS = [{
    "id": "style_direction",
    "name_zh": "风格方向",
    "options": [{"id": "gradient_fill", "name_zh": "渐变填充", "prompt_fragment": "smooth gradient"}],
}]


def test_ensure_workspace_restores_current_from_versions_instead_of_reseeding_templates(tmp_path):
    """current.json 丢失时必须从 versions/ 恢复，不能静默用预设模板新建工作区。"""
    service = CandidateBatchService(PromptDataStore(tmp_path))
    original = service.ensure_workspace("word", published_dims=_CUSTOM_DIMS)
    (tmp_path / "candidate-batches" / original["batch_id"] / "current.json").unlink()

    recovered = service.ensure_workspace("word", template_dims=_TEMPLATE_DIMS)

    assert recovered["batch_id"] == original["batch_id"]
    assert [d["id"] for d in recovered["dimensions"]] == ["letterform-structure"]
    assert (tmp_path / "candidate-batches" / original["batch_id"] / "current.json").is_file()


def test_ensure_workspace_reuses_existing_batch_when_workspace_pointer_is_missing(tmp_path):
    """workspaces/<theme>.json 丢失时，应复用磁盘上同主题已有 batch，不能另起一套模板。"""
    service = CandidateBatchService(PromptDataStore(tmp_path))
    original = service.ensure_workspace("word", published_dims=_CUSTOM_DIMS)
    (tmp_path / "workspaces" / "word.json").unlink()

    recovered = service.ensure_workspace("word", template_dims=_TEMPLATE_DIMS)

    assert recovered["batch_id"] == original["batch_id"]
    assert [d["id"] for d in recovered["dimensions"]] == ["letterform-structure"]


def test_reset_workspace_still_creates_a_fresh_batch_from_published_dims(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    original = service.ensure_workspace("word", published_dims=_CUSTOM_DIMS)

    reset = service.reset_workspace("word", published_dims=[{
        "id": "style_direction", "name_zh": "风格方向", "options": [],
    }])

    assert reset["batch_id"] != original["batch_id"]
    assert [d["id"] for d in reset["dimensions"]] == ["style_direction"]
    assert reset["version"] == 1


def test_set_fair_draw_toggles_dimension_flag(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("cartoon", {"dimensions": [{
        "id": "subject-action", "name_zh": "主体与动作",
        "prompt_fragment": "blob", "options": [],
    }]}, [])
    updated = service.update(batch["batch_id"], batch["version"], [{
        "op": "set_fair_draw", "dimension_id": "subject-action", "fair_draw": True,
    }])
    assert updated["dimensions"][0]["fair_draw"] is True


def test_promote_to_draft_keeps_fair_draw_flag(tmp_path):
    service = CandidateBatchService(PromptDataStore(tmp_path))
    batch = service.create("cartoon", {"dimensions": [{
        "id": "subject-action", "name_zh": "主体与动作",
        "prompt_fragment": "blob", "fair_draw": True, "options": [],
    }]}, [])
    package = service.promote_to_draft(batch["batch_id"], [])
    assert package["dimensions"][0]["fair_draw"] is True
