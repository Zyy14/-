"""core.feishu_import.sheet_source 纯函数单测（无网络、无文件 IO）。

覆盖 A 列富文本链接三变体 + URL-decode、B 列附件提取、单元格文本、
zip 截图解包（过滤 macOS 垃圾 + 自然序排序）。
"""
import io
import zipfile

from core.feishu_import import sheet_source


# ── A 列：文档链接提取 ────────────────────────────────────────────────────────
def test_extract_cell_link_mention_plain():
    cell = [[
        {"type": "mention", "link": "https://x.feishu.cn/wiki/AAA", "text": "甲产品",
         "token": "AAA"},
        {"type": "text", "text": " "},
    ]]
    assert sheet_source.extract_cell_link(cell) == "https://x.feishu.cn/wiki/AAA"


def test_extract_cell_link_url_type():
    cell = [[{"type": "url", "link": "https://x.feishu.cn/wiki/BBB", "text": "乙"}]]
    assert sheet_source.extract_cell_link(cell) == "https://x.feishu.cn/wiki/BBB"


def test_extract_cell_link_url_encoded():
    cell = [{
        "type": "mention",
        "link": "https%3A%2F%2Fx.feishu.cn%2Fwiki%2FCCC%3Ffrom%3Dcopy",
        "text": "丙",
    }]
    assert sheet_source.extract_cell_link(cell) == "https://x.feishu.cn/wiki/CCC?from=copy"


def test_extract_cell_link_missing():
    assert sheet_source.extract_cell_link(None) == ""
    assert sheet_source.extract_cell_link("纯文本") == ""
    assert sheet_source.extract_cell_link([{"type": "text", "text": "无链接"}]) == ""


# ── A 列：可见文本（产品名候选）──────────────────────────────────────────────
def test_cell_plain_text_joins_segments():
    cell = [[
        {"type": "mention", "link": "x", "text": "「Pennye」省钱工具"},
        {"type": "text", "text": " "},
    ]]
    assert sheet_source.cell_plain_text(cell) == "「Pennye」省钱工具"


def test_cell_plain_text_str_cell():
    assert sheet_source.cell_plain_text("  Slimix  ") == "Slimix"


def test_cell_plain_text_empty():
    assert sheet_source.cell_plain_text(None) == ""


# ── A 列：产品名 = 第一个英文单词 ─────────────────────────────────────────────
def test_first_english_word_strips_chinese_wrap():
    # 「Pennye」省钱工具 → Pennye（剥掉中文书名号与说明）
    assert sheet_source.first_english_word("「Pennye」省钱工具") == "Pennye"


def test_first_english_word_space_separated():
    assert sheet_source.first_english_word("Slimix 减脂助手") == "Slimix"


def test_first_english_word_allows_trailing_digit():
    assert sheet_source.first_english_word("超级App2 上线") == "App2"


def test_first_english_word_none_when_no_ascii():
    assert sheet_source.first_english_word("省钱工具") == ""
    assert sheet_source.first_english_word("") == ""
    assert sheet_source.first_english_word(None) == ""


# ── C 列：包名提取 ────────────────────────────────────────────────────────────
def test_extract_cell_package_plain():
    assert sheet_source.extract_cell_package("com.lanlin.pennye") == "com.lanlin.pennye"


def test_extract_cell_package_strips_label_prefix():
    # 容错「包名：com.xxx」前缀（中英文冒号）
    assert sheet_source.extract_cell_package("包名：com.lanlin.slimix") == "com.lanlin.slimix"
    assert sheet_source.extract_cell_package("包名: com.a.b") == "com.a.b"


def test_extract_cell_package_richtext():
    cell = [[{"type": "text", "text": "com.lanlin.app"}]]
    assert sheet_source.extract_cell_package(cell) == "com.lanlin.app"


def test_extract_cell_package_empty():
    assert sheet_source.extract_cell_package(None) == ""
    assert sheet_source.extract_cell_package("   ") == ""


# ── D 列：图片级别提取 ────────────────────────────────────────────────────────
def test_extract_cell_grade_int():
    assert sheet_source.extract_cell_grade(8) == "8"
    assert sheet_source.extract_cell_grade(5) == "5"


def test_extract_cell_grade_str_variants():
    assert sheet_source.extract_cell_grade("7") == "7"
    assert sheet_source.extract_cell_grade("6级") == "6"
    assert sheet_source.extract_cell_grade("  5 ") == "5"


def test_extract_cell_grade_richtext():
    cell = [[{"type": "text", "text": "7级图"}]]
    assert sheet_source.extract_cell_grade(cell) == "7"


def test_extract_cell_grade_empty_falls_back_to_blank():
    # 空 → 空串，由下游回落默认 8 级（本函数不替下游兜底）
    assert sheet_source.extract_cell_grade(None) == ""
    assert sheet_source.extract_cell_grade("") == ""
    assert sheet_source.extract_cell_grade("   ") == ""


def test_extract_cell_grade_illegal_returns_blank():
    # 越界 / 非法级别 → 空串（如 4 级、9 级不在合法集合）
    assert sheet_source.extract_cell_grade("4") == ""
    assert sheet_source.extract_cell_grade(9) == ""
    assert sheet_source.extract_cell_grade("无") == ""


# ── B 列：是否使用模板生成 ────────────────────────────────────────────────────
def test_extract_cell_use_template_yes():
    assert sheet_source.extract_cell_use_template("是") is True


def test_extract_cell_use_template_yes_with_whitespace():
    assert sheet_source.extract_cell_use_template("  是  ") is True


def test_extract_cell_use_template_no():
    assert sheet_source.extract_cell_use_template("否") is False


def test_extract_cell_use_template_empty_defaults_to_false():
    assert sheet_source.extract_cell_use_template(None) is False
    assert sheet_source.extract_cell_use_template("") is False
    assert sheet_source.extract_cell_use_template("   ") is False


def test_extract_cell_use_template_richtext():
    cell = [[{"type": "text", "text": "是"}]]
    assert sheet_source.extract_cell_use_template(cell) is True


# ── B 列：附件提取 ────────────────────────────────────────────────────────────
def test_extract_cell_attachments():
    cell = [[{
        "type": "attachment", "fileToken": "tok123",
        "mimeType": "application/zip", "text": "Pennye.zip", "size": 100,
    }]]
    atts = sheet_source.extract_cell_attachments(cell)
    assert atts == [{"file_token": "tok123", "name": "Pennye.zip", "mime": "application/zip"}]


def test_extract_cell_attachments_none():
    assert sheet_source.extract_cell_attachments(None) == []
    assert sheet_source.extract_cell_attachments([{"type": "text", "text": "x"}]) == []


# ── zip 截图解包 ──────────────────────────────────────────────────────────────
def _make_zip(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_unpack_filters_junk_and_sorts_naturally():
    zip_bytes = _make_zip({
        "Pennye/": b"",
        "__MACOSX/Pennye/._2.png": b"junk",
        "Pennye/.DS_Store": b"junk",
        "Pennye/10.png": b"ten",
        "Pennye/2.png": b"two",
        "Pennye/1.png": b"one",
        "Pennye/readme.txt": b"not image",
    })
    shots = sheet_source.unpack_screenshots_zip(zip_bytes)
    # 只保留 3 张图，按自然序 1 < 2 < 10
    assert shots == [b"one", b"two", b"ten"]


def test_unpack_bad_zip_returns_empty():
    assert sheet_source.unpack_screenshots_zip(b"not a zip") == []
    assert sheet_source.unpack_screenshots_zip(b"") == []


def test_unpack_no_images_returns_empty():
    zip_bytes = _make_zip({"Pennye/readme.txt": b"x", "Pennye/.DS_Store": b"y"})
    assert sheet_source.unpack_screenshots_zip(zip_bytes) == []
