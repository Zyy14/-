"""飞书 docx 正文解析纯函数 doc_parser.extract 的单测。"""

from core.feishu_import.doc_parser import extract


def _text_run(content, **style):
    """构造一个带样式的 text_run element（样式应被解析忽略）。"""
    run = {"content": content}
    if style:
        run["text_element_style"] = style
    return {"text_run": run}


def _heading_block(*runs, level=1):
    """构造标题块：block_type 3 = heading1。"""
    return {
        "block_type": 2 + level,  # 3 => heading1
        f"heading{level}": {"elements": list(runs)},
    }


def _text_block(*runs):
    """构造文本/段落块：block_type 2 = text。"""
    return {"block_type": 2, "text": {"elements": list(runs)}}


def test_normal_extracts_name_and_joins_all_qualifying_paragraphs():
    blocks = [
        _heading_block(_text_run("PixPin 截图工具")),
        _text_block(_text_run("一款好用的截图与贴图工具。")),
        _text_block(_text_run("支持长截图、贴图与文字识别功能。")),
    ]
    result = extract(blocks)
    assert result["name"] == "PixPin"
    # 全部达标中文段按文档顺序换行拼接
    assert result["description"] == (
        "一款好用的截图与贴图工具。\n支持长截图、贴图与文字识别功能。"
    )


def test_missing_heading_name_empty_description_still_first_paragraph():
    blocks = [
        _text_block(_text_run("没有标题，但有正文。")),
        _text_block(_text_run("第二段。")),
    ]
    result = extract(blocks)
    assert result["name"] == ""
    assert result["description"] == "没有标题，但有正文。"


def test_missing_body_description_empty():
    blocks = [
        _heading_block(_text_run("OnlyTitle here")),
    ]
    result = extract(blocks)
    assert result["name"] == "OnlyTitle"
    assert result["description"] == ""


def test_rich_text_runs_concatenated_styles_stripped():
    # 标题由多个 text_run 拼成，且带样式；description 同理。
    blocks = [
        _heading_block(
            _text_run("Pix", bold=True),
            _text_run("Pin", italic=True),
            _text_run(" 截图工具", text_color=2),
        ),
        _text_block(
            _text_run("一款", bold=True),
            _text_run("好用的", underline=True),
            _text_run("工具。"),
        ),
    ]
    result = extract(blocks)
    # 首词应是拼接后的 "PixPin"
    assert result["name"] == "PixPin"
    assert result["description"] == "一款好用的工具。"


def test_first_nonempty_paragraph_skips_blank_blocks():
    blocks = [
        _heading_block(_text_run("Hello world")),
        _text_block(_text_run("   ")),  # 空白段，应跳过
        _text_block(),  # 无 elements，应跳过
        _text_block(_text_run("真正的首段。")),
    ]
    result = extract(blocks)
    assert result["name"] == "Hello"
    assert result["description"] == "真正的首段。"


def test_malformed_inputs_do_not_raise():
    # 各类非法结构均应回落空串而不抛
    assert extract(None) == {"name": "", "description": ""}
    assert extract([]) == {"name": "", "description": ""}
    assert extract(["not a dict", 123, None]) == {"name": "", "description": ""}
    assert extract([{"block_type": 999}]) == {"name": "", "description": ""}
    assert extract([{"block_type": 2, "text": {}}]) == {"name": "", "description": ""}
    assert extract([{"block_type": 2, "text": {"elements": "bad"}}]) == {
        "name": "",
        "description": "",
    }


def test_higher_level_heading_also_recognized():
    # heading3 (block_type 5) 也应被识别为标题
    blocks = [
        _heading_block(_text_run("Notion 笔记"), level=3),
        _text_block(_text_run("多合一工作空间。")),
    ]
    result = extract(blocks)
    assert result["name"] == "Notion"
    assert result["description"] == "多合一工作空间。"


def test_description_skips_short_label_and_english_columns():
    # 还原真实 docx 结构：短中文标签行「产品概述」+ 英文栏目名，
    # description 应跳过它们，收全部达标中文正段并换行拼接。
    blocks = [
        _text_block(_text_run("产品概述")),          # 4 字标签，应跳过
        _text_block(_text_run(
            "Nailux 是一款适用于 iOS 的私密美甲设计照片记录工具，"
            "专注于捕捉和整理美甲照片、管理沙龙预约卡。"
        )),
        _text_block(_text_run("App Store Listing")),  # 英文栏目，非中文正文
        _text_block(_text_run("所有数据均由用户生成并存储在本地设备上。")),
    ]
    result = extract(blocks)
    assert result["description"].startswith("Nailux 是一款")
    # 第二个达标中文段也应被收进来
    assert result["description"].endswith("存储在本地设备上。")
    assert "\n" in result["description"]
    # 短标签与英文栏目不进描述
    assert "产品概述" not in result["description"]
    assert "App Store Listing" not in result["description"]


def test_description_falls_back_to_first_paragraph_when_no_long_cjk():
    # 通篇无达阈值中文段（全是短句 / 英文），回落首个非空文本块。
    blocks = [
        _text_block(_text_run("简介")),   # 2 字，未达阈值但是首个非空段
        _text_block(_text_run("Short")),
    ]
    result = extract(blocks)
    assert result["description"] == "简介"
