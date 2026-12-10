import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import feishu_report  # noqa: E402


def row(name, state, app="", app_state="", reason=""):
    return {"窗口名字": name, "当前状态": state, "白包编号": app, "白包状态": app_state, "失败原因": reason}


def test_new_ban_counts_as_change():
    before = [
        row("GG-T1", "未过审", "a.b", "审核中"),
        row("GG-T2", "封号", "", "封号"),
        row("GG-T3", "未过审", "c.d", "审核中"),
        row("GG-T3", "失败"),
    ]
    rows = [
        row("GG-T1", "封号", "", "封号", "账号封号：关联账号违规"),
        row("GG-T2", "封号", "", "封号", "账号封号：关联账号违规"),
        row("GG-T3", "封号", "", "封号"),
        row("GG-T4", "封号", "", "封号"),
    ]
    changes = feishu_report.summarize(rows, before)["changes"]
    assert changes["新增封号"] == 2


def test_ban_after_failed_query_compares_last_known_state():
    before = [row("GG-T1", "封号", "", "封号"), row("GG-T1", "失败")]
    rows = [row("GG-T1", "封号", "", "封号")]
    assert feishu_report.summarize(rows, before)["changes"]["新增封号"] == 0


def test_change_line_shows_new_ban():
    before = [row("GG-T1", "未过审", "a.b", "审核中")]
    rows = [row("GG-T1", "封号", "", "封号", "账号封号：关联账号违规")]
    text = feishu_report.card_text(feishu_report.build_card(rows, before, "t", "f"))
    assert "新增封号 1" in text
    assert "无变化" not in text


def test_bans_grouped_by_reason_with_removed_time():
    before = [row("GG-T1", "未过审", "a.b", "审核中"), row("GG-T2", "封号", "", "封号")]
    rows = [
        {**row("GG-T1", "封号", "", "封号", "账号封号：虚假资料"), "下架时间": "2026-11-19 17:42"},
        {**row("GG-T2", "封号", "", "封号", "账号封号：关联账号违规"), "下架时间": "2026-11-18 17:38"},
        row("GG-T3", "未过审", "c.d", "已下架"),
    ]
    s = feishu_report.summarize(rows, before)
    assert s["changes"]["新增封号"] == 1
    assert s["removed"] == ["GG-T3"]
    text = feishu_report.card_text(feishu_report.build_card(rows, before, "t", "f"))
    assert "**封号 2 个**\n**虚假资料 1 个**\nGG-T1：11-19 17:42\n**关联账号违规 1 个**\nGG-T2：11-18 17:38" in text
