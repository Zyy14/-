import sys
from pathlib import Path

import openpyxl
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import batch_white_package as batch  # noqa: E402

TASK = {"seq": "1", "name": "GG-T1"}


def test_failure_reason_is_short():
    raw = "Page.goto: net::ERR_SOCKS_CONNECTION_FAILED at https://play.google.com/console/\nCall log: ..."
    (row,) = batch.observation_rows(TASK, None, 2, raw)
    assert row["失败原因"] == "窗口代理连接失败"
    assert row["异常截图"] == ""


def test_ban_and_removed_rows_carry_screenshot():
    banned = {"account_status": "封号", "note": "账号封号：关联账号违规", "screenshot": "异常截图/GG-T1_封号.png", "apps": []}
    (row,) = batch.observation_rows(TASK, banned, 0)
    assert row["失败原因"] == "账号封号：关联账号违规"
    assert row["异常截图"] == "异常截图/GG-T1_封号.png"

    record = {"account_status": "正常", "note": "", "apps": [
        {"package": "a.b", "verdict": "已下架", "screenshot": "异常截图/GG-T1_下架.png"},
        {"package": "c.d", "verdict": "审核中"},
    ]}
    rows = batch.observation_rows(TASK, record, 0)
    assert [r["异常截图"] for r in rows] == ["异常截图/GG-T1_下架.png", ""]


def test_screenshot_column_after_reason_and_linked(tmp_path, monkeypatch):
    assert batch.COLUMNS.index("异常截图") == batch.COLUMNS.index("失败原因") + 1
    assert batch.DAILY_COLUMNS.index("异常截图") == batch.DAILY_COLUMNS.index("失败原因") + 1
    ledger = tmp_path / "台帐.xlsx"
    monkeypatch.setattr(batch, "LEDGER_XLSX", ledger)
    row = batch.make_row(TASK, "成功", "", "封号", "账号封号", "2026-11-20 10:00:00", 0, "异常截图/x.png")
    batch.save_ledger([row], [{"查询日期": "2026-11-20", "查询标记": "已查询", **row}])
    book = openpyxl.load_workbook(ledger)
    for name, columns in ((batch.HISTORY_SHEET, batch.COLUMNS), (batch.DAILY_SHEET, batch.DAILY_COLUMNS)):
        cell = book[name].cell(row=2, column=columns.index("异常截图") + 1)
        assert cell.value == "异常截图/x.png"
        assert cell.hyperlink.target == "异常截图/x.png"


def test_screenshot_embedded_in_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, "BASE_DIR", tmp_path)
    ledger = tmp_path / "台帐.xlsx"
    monkeypatch.setattr(batch, "LEDGER_XLSX", ledger)
    shot = tmp_path / "异常截图" / "2026-11-20" / "GG-T1_封号_100000.png"
    shot.parent.mkdir(parents=True)
    Image.new("RGB", (1024, 2000), "white").save(shot)
    rel = "异常截图/2026-11-20/GG-T1_封号_100000.png"
    row = batch.make_row(TASK, "成功", "", "封号", "账号封号", "2026-11-20 10:00:00", 0, rel)
    batch.save_ledger([row], [])
    sheet = openpyxl.load_workbook(ledger)[batch.HISTORY_SHEET]
    (image,) = sheet._images
    col = batch.COLUMNS.index("异常截图")
    assert image.anchor._from.col == col and image.anchor._from.row == 1
    assert max(image.width, image.height) <= max(batch.THUMB_SIZE)
    assert sheet.cell(row=2, column=col + 1).hyperlink.target == rel


def test_shot_path_uses_date_folder(tmp_path, monkeypatch):
    import check_play_console as cpc
    monkeypatch.setattr(cpc, "SHOT_DIR", tmp_path / "异常截图")
    path = cpc.shot_path("GG-T1", "封号")
    assert path.parent.parent == tmp_path / "异常截图"
    assert len(path.parent.name) == 10 and path.parent.name[4] == "-"
    assert path.name.startswith("GG-T1_封号_")


def test_trim_blank_keeps_content_at_original_size(tmp_path):
    import check_play_console as cpc
    path = tmp_path / "shot.png"
    img = Image.new("RGB", (1900, 1600), "white")
    img.paste(Image.new("RGB", (680, 1070), "black"), (300, 30))
    img.save(path)
    cpc.trim_blank(path)
    assert Image.open(path).size == (680 + 16, 1070 + 16)


def test_ban_row_has_removed_time():
    record = {"account_status": "封号", "note": "账号封号：虚假资料", "removed_at": "2026-11-19 17:42",
              "screenshot": "异常截图/2026-11-20/GG-T1_封号_1.png", "apps": []}
    (row,) = batch.observation_rows(TASK, record, 0)
    assert (row["当前状态"], row["白包状态"], row["失败原因"]) == ("封号", "封号", "账号封号：虚假资料")
    assert row["下架时间"] == "2026-11-19 17:42"
    assert batch.COLUMNS.index("下架时间") == batch.COLUMNS.index("当前状态") + 1


def test_removed_time_normalized():
    import check_play_console as cpc
    assert cpc.normalize_removed_time("Nov 19, 2026, 5:42\u202fPM") == "2026-11-19 17:42"
    assert cpc.normalize_removed_time("2026年11月19日 下午5:42") == "2026-11-19 17:42"
    assert cpc.FALSE_INFO_RE.search("法定名称和地址") and not cpc.FALSE_INFO_RE.search("关联账号违规")


def test_merge_daily_only_marks_due_windows_pending():
    fresh = [batch.make_row(TASK, "成功", "a.b", "审核中", "", "2026-11-20 10:00:00", 0)]
    daily = batch.merge_daily([], {"GG-T1", "GG-T2"}, fresh)
    marks = {r["窗口名字"]: r["查询标记"] for r in daily}
    assert marks == {"GG-T1": "已查询", "GG-T2": "未查询"}


class FakePage:
    def __init__(self, routes):
        self.routes, self.url, self.visited = routes, "about:blank", []

    def goto(self, url, **kwargs):
        self.visited.append(url)
        self.url = self.routes[url]

    def evaluate(self, expression):
        return "/developers/" in self.url

    def inner_text(self, selector):
        return ""

    @property
    def frames(self):
        return []


def test_open_console_skips_non_developer_index(tmp_path, monkeypatch):
    import check_play_console as cpc
    monkeypatch.setattr(cpc, "CONSOLE_INDEX_FILE", tmp_path / "idx.json")
    page = FakePage({
        cpc.console_url(0): "https://business.google.play/zh-CN/",
        cpc.console_url(1): "https://play.google.com/console/u/1/developers/123/app-list",
    })
    cpc.open_console(page, "GG-T1")
    assert page.visited == [cpc.console_url(0), cpc.console_url(1)]
    assert cpc.load_console_index() == {"GG-T1": 1}

    page = FakePage({cpc.console_url(1): "https://play.google.com/console/u/1/developers/123/app-list"})
    cpc.open_console(page, "GG-T1")
    assert page.visited == [cpc.console_url(1)]


def test_off_console():
    import check_play_console as cpc
    assert cpc.off_console("https://business.google.play/zh-CN/")
    assert cpc.off_console("https://play.google.com/console/about/")
    assert not cpc.off_console("https://play.google.com/console/u/1/developers/")
    assert not cpc.off_console("https://accounts.google.com/v3/signin/identifier")
