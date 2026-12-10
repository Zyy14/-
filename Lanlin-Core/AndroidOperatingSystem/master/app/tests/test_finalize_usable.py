from pathlib import Path

from openpyxl import Workbook, load_workbook

from finalize_usable import finalize_usable_flags


def _write(path: Path, rows: list[tuple]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(
        [
            "公司名称",
            "是否有效",
            "DUNS编码",
            "邓白氏状态",
            "邓白氏备注",
            "异常备注",
        ]
    )
    for r in rows:
        ws.append(list(r))
    wb.save(path)
    wb.close()


def test_finalize_marks_duns_fail_as_invalid(tmp_path: Path):
    excel = tmp_path / "t.xlsx"
    _write(
        excel,
        [
            ("有码公司", "是", "123456789", "已获编码", "123456789", ""),
            ("相似异常公司", "是", "", "相似异常", "Local无精确", "风险备注(可试用): x"),
            ("未找到公司", "是", "", "未找到组织", "not found", ""),
            ("还没跑", "是", "", "", "", ""),
            ("企查查已否", "否", "", "", "", "注销"),
        ],
    )
    out = finalize_usable_flags(excel)
    assert out["to_no"] == 2
    assert out["to_yes"] == 0  # 有码行原本已是「是」

    wb = load_workbook(excel, data_only=True)
    ws = wb.active
    # row2 有码 → 是
    assert ws.cell(2, 2).value == "是"
    # row3 相似异常 → 否 + 备注含未获邓白氏
    assert ws.cell(3, 2).value == "否"
    assert "未获邓白氏" in str(ws.cell(3, 6).value or "")
    # row4 未找到 → 否
    assert ws.cell(4, 2).value == "否"
    # row5 未跑 → 仍是（中间态，留给申请）
    assert ws.cell(5, 2).value == "是"
    # row6 原本否 → 否
    assert ws.cell(6, 2).value == "否"
    wb.close()


def test_finalize_sets_yes_when_code_present(tmp_path: Path):
    excel = tmp_path / "t.xlsx"
    _write(
        excel,
        [
            ("手填后", "否", "987654321", "已获编码", "987654321", "未获邓白氏(相似异常)，最终无效"),
        ],
    )
    out = finalize_usable_flags(excel)
    assert out["to_yes"] == 1
    wb = load_workbook(excel, data_only=True)
    assert wb.active.cell(2, 2).value == "是"
    wb.close()


def test_finalize_submitted_and_manual_are_not_final_yes(tmp_path: Path):
    excel = tmp_path / "t.xlsx"
    _write(
        excel,
        [
            ("已提交等邮件", "是", "", "已提交", "等待回信", ""),
            ("待人工", "是", "", "待人工检查", "需手填", ""),
        ],
    )
    out = finalize_usable_flags(excel)
    assert out["to_no"] == 2
    wb = load_workbook(excel, data_only=True)
    assert wb.active.cell(2, 2).value == "否"
    assert wb.active.cell(3, 2).value == "否"
    wb.close()
