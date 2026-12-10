from pathlib import Path

from address_cleaner.tabular import read_rows, write_rows


def test_csv_round_trip_preserves_chinese(tmp_path: Path) -> None:
    path = tmp_path / "result.csv"
    rows = [{"地址": "山东省潍坊市寒亭区", "是否完整识别": "是"}]

    write_rows(path, rows)

    assert read_rows(path) == rows
