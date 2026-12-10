"""scripts/feishu_import.list_rows_from_sheet 列位解析单测。

飞书表新增了 B 列「是否使用模板生成」+ C 列「指定模板名称」，原 C/D/E 列
（截图/包名/级别）整体右移一位。本测试用真实观察到的表头 + 一行数据，验证
list_rows_from_sheet 按新列位取值，防止列位漂移导致截图/包名/级别读串行
（回归用例）。

全程不打真实飞书网络：monkeypatch feishu_import.feishu_client 各方法。
"""
from __future__ import annotations

from scripts import feishu_import

# 实测表头（2026-09-17 从生产表拉取，C 列当时表头尚为空，见对话记录）。
_HEADER = [
    "APP 文档", "是否使用模板生成（是/否，为空则默认否）", None, "APP截图",
    "包名", "图片级别（8/7/6/5 --- 为空默认8）", "应用名", "添加人", "添加时间",
]


def _stub_client(monkeypatch, values: list[list]) -> None:
    monkeypatch.setattr(feishu_import.feishu_client, "parse_wiki_url", lambda url: "node1")
    monkeypatch.setattr(feishu_import.feishu_client, "resolve_wiki_node",
                        lambda token: ("sheet", "sheet_tok"))
    monkeypatch.setattr(feishu_import.feishu_client, "list_sheets",
                        lambda token: [{"sheet_id": "s1"}])
    monkeypatch.setattr(feishu_import.feishu_client, "read_sheet_values",
                        lambda token, sid: values)


def test_list_rows_from_sheet_reads_shifted_columns(monkeypatch):
    """新列位：A 文档 / B 是否模板 / C 指定模板名称 / D 截图 / E 包名 / F 级别，
    其余（G/H/I）忽略。"""
    data_row = [
        [{"link": "https://x.feishu.cn/wiki/tok1", "text": "App1", "type": "mention"}],
        "是",
        "pink-journal",
        [{"type": "attachment", "fileToken": "zip1", "text": "s.zip"}],
        "com.a.b",
        7,
        "App1 Full Name", "某人", "2026.9.10",
    ]
    _stub_client(monkeypatch, [_HEADER, data_row])

    rows = feishu_import.list_rows_from_sheet()
    assert len(rows) == 1
    row = rows[0]
    assert row["docx_url"] == "https://x.feishu.cn/wiki/tok1"
    assert row["use_template"] is True
    assert row["template_name"] == "pink-journal"
    assert row["zip_token"] == "zip1"
    assert row["package_name"] == "com.a.b"
    assert row["grade"] == "7"


def test_list_rows_from_sheet_template_name_blank_defaults_empty(monkeypatch):
    """C 列（指定模板名称）为空 / None 时 template_name 回落空串，且不影响
    右移后的 D/E/F 列（截图/包名/级别）读取。"""
    data_row = [
        [{"link": "https://x.feishu.cn/wiki/tok9", "text": "App9", "type": "mention"}],
        "是",
        None,
        [{"type": "attachment", "fileToken": "zip9", "text": "s9.zip"}],
        "com.i.j",
        8,
    ]
    _stub_client(monkeypatch, [_HEADER, data_row])

    rows = feishu_import.list_rows_from_sheet()
    assert len(rows) == 1
    row = rows[0]
    assert row["template_name"] == ""
    assert row["zip_token"] == "zip9"
    assert row["package_name"] == "com.i.j"
    assert row["grade"] == "8"


def test_list_rows_from_sheet_use_template_defaults_false(monkeypatch):
    """B 列为空 / "否" 时 use_template 回落 False。"""
    row_no = [
        [{"link": "https://x.feishu.cn/wiki/tok2", "text": "App2", "type": "mention"}],
        "否",
        None,
        [{"type": "attachment", "fileToken": "zip2", "text": "s2.zip"}],
        "com.c.d", 8,
    ]
    row_blank = [
        [{"link": "https://x.feishu.cn/wiki/tok3", "text": "App3", "type": "mention"}],
        None,
        None,
        [{"type": "attachment", "fileToken": "zip3", "text": "s3.zip"}],
        "com.e.f", 8,
    ]
    _stub_client(monkeypatch, [_HEADER, row_no, row_blank])

    rows = feishu_import.list_rows_from_sheet()
    assert len(rows) == 2
    assert rows[0]["use_template"] is False
    assert rows[1]["use_template"] is False
