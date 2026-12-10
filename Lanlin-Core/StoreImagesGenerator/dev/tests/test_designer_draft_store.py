"""草稿落盘必须整文件替换。原地截断再写时，进程被热重载杀掉会留下 0 字节文件。"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from core.designer import draft_store


def test_save_draft_keeps_previous_bytes_until_replace(tmp_path, monkeypatch):
    monkeypatch.setattr(draft_store, "_DRAFTS_ROOT", tmp_path)
    draft = draft_store.create_draft("原标题")
    path = draft_store._draft_path(draft["id"])
    before = path.read_text(encoding="utf-8")

    seen: list[str] = []
    real_replace = os.replace

    def spy_replace(src, dst):
        seen.append(Path(dst).read_text(encoding="utf-8"))
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy_replace)

    draft["name"] = "新标题"
    result = draft_store.save_draft(draft["id"], draft, draft["version"])

    assert result == {"ok": True, "version": 2}
    assert seen == [before]
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["name"] == "新标题"
    assert saved["version"] == 2


def test_list_drafts_reports_archive_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(draft_store, "_DRAFTS_ROOT", tmp_path)
    published = draft_store.create_draft("已发布")
    published["status"] = "published"
    draft_store.save_draft(published["id"], published, published["version"])

    taken_out = draft_store.create_draft("已取出")
    taken_out["status"] = "published"
    taken_out["archived"] = False
    draft_store.save_draft(taken_out["id"], taken_out, taken_out["version"])

    manual = draft_store.create_draft("手档")
    manual["archived"] = True
    draft_store.save_draft(manual["id"], manual, manual["version"])

    rows = {row["name"]: row for row in draft_store.list_drafts()}
    assert rows["已发布"]["archived"] is None
    assert rows["已取出"]["archived"] is False
    assert rows["手档"]["archived"] is True


def test_replace_failure_keeps_previous_draft_and_removes_temp(tmp_path, monkeypatch):
    monkeypatch.setattr(draft_store, "_DRAFTS_ROOT", tmp_path)
    draft = draft_store.create_draft("原标题")
    path = draft_store._draft_path(draft["id"])
    before = path.read_bytes()

    def boom(src, dst):
        raise OSError("killed")

    monkeypatch.setattr(os, "replace", boom)
    draft["name"] = "新标题"
    with pytest.raises(OSError, match="killed"):
        draft_store.save_draft(draft["id"], draft, draft["version"])

    assert path.read_bytes() == before
    assert list(tmp_path.glob(".*.tmp")) == []
