from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor, Emu

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
MD_PATH = DOCS / "系统逻辑说明.md"
DOCX_PATH = DOCS / "系统逻辑说明.docx"

PINE = RGBColor(0x17, 0x3F, 0x35)
PINE_HEX = "173F35"
INK = RGBColor(0x17, 0x20, 0x1B)
INK_HEX = "17201B"
SOFT = RGBColor(0x46, 0x50, 0x49)
MUTED = RGBColor(0x6A, 0x72, 0x6B)
LINE_HEX = "DFDDD2"
GREEN = RGBColor(0x2F, 0x72, 0x52)
GREEN_HEX = "2F7252"
LIGHT_GREEN_HEX = "F0F6ED"
CREAM_HEX = "F3F2EC"
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GRAY = RGBColor(0x7D, 0x85, 0x7F)

CN_BODY = "Microsoft YaHei"
CN_SERIF = "SimSun"
LATIN_BODY = "Aptos"
LATIN_HEAD = "Georgia"
CODE_FONT = "Consolas"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=110, bottom=80, end=110) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_borders(table, color=LINE_HEX, size="4") -> None:
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), size)
        node.set(qn("w:space"), "0")
        node.set(qn("w:color"), color)


def remove_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "nil")


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def set_paragraph_shading(paragraph, fill: str) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    shd = p_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        p_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_paragraph_border(paragraph, edge="bottom", color=LINE_HEX, size="8") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.first_child_found_in("w:pBdr")
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    node = OxmlElement(f"w:{edge}")
    node.set(qn("w:val"), "single")
    node.set(qn("w:sz"), size)
    node.set(qn("w:space"), "4")
    node.set(qn("w:color"), color)
    p_bdr.append(node)


def set_run_font(run, latin=LATIN_BODY, east_asia=CN_BODY, size=None, bold=None, color=None):
    run.font.name = latin
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), east_asia)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), latin)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), latin)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color


def add_field(paragraph, field_name: str) -> None:
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(placeholder)
    run._r.append(fld_end)
    set_run_font(run, size=8.5, color=MUTED)


def setup_document() -> Document:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.15)
    section.bottom_margin = Cm(1.9)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.header_distance = Cm(0.9)
    section.footer_distance = Cm(0.9)
    section.different_first_page_header_footer = True

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = LATIN_BODY
    normal.font.size = Pt(10)
    normal.font.color.rgb = INK
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), CN_BODY)
    normal.paragraph_format.line_spacing = 1.35
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.space_before = Pt(0)

    h1 = styles["Heading 1"]
    h1.font.name = LATIN_HEAD
    h1._element.rPr.rFonts.set(qn("w:eastAsia"), CN_SERIF)
    h1.font.size = Pt(21)
    h1.font.bold = False
    h1.font.color.rgb = PINE
    h1.paragraph_format.space_before = Pt(8)
    h1.paragraph_format.space_after = Pt(11)
    h1.paragraph_format.keep_with_next = True
    h1.paragraph_format.page_break_before = False

    h2 = styles["Heading 2"]
    h2.font.name = LATIN_BODY
    h2._element.rPr.rFonts.set(qn("w:eastAsia"), CN_BODY)
    h2.font.size = Pt(14)
    h2.font.bold = True
    h2.font.color.rgb = PINE
    h2.paragraph_format.space_before = Pt(15)
    h2.paragraph_format.space_after = Pt(5)
    h2.paragraph_format.keep_with_next = True

    h3 = styles["Heading 3"]
    h3.font.name = LATIN_BODY
    h3._element.rPr.rFonts.set(qn("w:eastAsia"), CN_BODY)
    h3.font.size = Pt(11.2)
    h3.font.bold = True
    h3.font.color.rgb = GREEN
    h3.paragraph_format.space_before = Pt(11)
    h3.paragraph_format.space_after = Pt(3)
    h3.paragraph_format.keep_with_next = True

    for style_name in ("List Bullet", "List Number"):
        style = styles[style_name]
        style.font.name = LATIN_BODY
        style._element.rPr.rFonts.set(qn("w:eastAsia"), CN_BODY)
        style.font.size = Pt(10)
        style.font.color.rgb = INK
        style.paragraph_format.space_after = Pt(3)
        style.paragraph_format.line_spacing = 1.3

    caption = styles.add_style("Atlas Caption", 1)
    caption.base_style = styles["Normal"]
    caption.font.name = LATIN_BODY
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), CN_BODY)
    caption.font.size = Pt(8.5)
    caption.font.italic = True
    caption.font.color.rgb = MUTED
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_after = Pt(10)

    doc.core_properties.title = "Atlas 运营数据台 · 系统逻辑说明"
    doc.core_properties.subject = "系统架构、数据口径、筛选逻辑与部署说明"
    doc.core_properties.author = "Atlas 项目组"
    doc.core_properties.category = "系统文档"
    doc.core_properties.comments = "v1.0.0 · 2026-10-30"

    # Header / footer for pages after the cover.
    header = section.header
    header.is_linked_to_previous = False
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    left = hp.add_run("ATLAS  /  OPERATIONS CONSOLE")
    set_run_font(left, size=8, bold=True, color=GREEN)
    hp.add_run("\t")
    right = hp.add_run("系统逻辑说明  ·  v1.0.0")
    set_run_font(right, size=8, color=MUTED)
    set_paragraph_border(hp, "bottom", LINE_HEX, "4")

    footer = section.footer
    footer.is_linked_to_previous = False
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    left = fp.add_run("内部资料  ·  请勿公开分发")
    set_run_font(left, size=8, color=MUTED)
    fp.add_run("\t\t")
    pn = fp.add_run("第 ")
    set_run_font(pn, size=8.5, color=MUTED)
    add_field(fp, "PAGE")
    of = fp.add_run(" 页 / 共 ")
    set_run_font(of, size=8.5, color=MUTED)
    add_field(fp, "NUMPAGES")
    end = fp.add_run(" 页")
    set_run_font(end, size=8.5, color=MUTED)
    fp.paragraph_format.tab_stops.add_tab_stop(Cm(15.8), alignment=2)
    set_paragraph_border(fp, "top", LINE_HEX, "4")
    return doc


def add_inline(paragraph, text: str, size=10, color=INK) -> None:
    pattern = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")
    position = 0
    for match in pattern.finditer(text):
        if match.start() > position:
            run = paragraph.add_run(text[position : match.start()])
            set_run_font(run, size=size, color=color)
        token = match.group(0)
        if token.startswith("**") and token.endswith("**"):
            run = paragraph.add_run(token[2:-2])
            set_run_font(run, size=size, bold=True, color=color)
        elif token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            set_run_font(run, latin=CODE_FONT, east_asia=CN_BODY, size=size - 1.2, color=GREEN)
        else:
            label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", token).groups()
            run = paragraph.add_run(label)
            set_run_font(run, size=size, color=GREEN)
            if url and not url.startswith("assets/"):
                run2 = paragraph.add_run(f"  ({url})")
                set_run_font(run2, size=max(size - 1.5, 7), color=MUTED)
        position = match.end()
    if position < len(text):
        run = paragraph.add_run(text[position:])
        set_run_font(run, size=size, color=color)


def add_callout(doc: Document, text: str, tone="green") -> None:
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    cell = table.cell(0, 0)
    set_cell_shading(cell, LIGHT_GREEN_HEX if tone == "green" else "FCF4F1")
    set_cell_margins(cell, top=120, start=180, bottom=120, end=180)
    set_table_borders(table, color="DCE8DD" if tone == "green" else "EED8D3", size="4")
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    add_inline(p, text, size=9.2, color=INK)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_code_block(doc: Document, lines: list[str]) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table, color="E2DFD4", size="4")
    prevent_row_split(table.rows[0])
    cell = table.cell(0, 0)
    set_cell_shading(cell, "F7F5ED")
    set_cell_margins(cell, top=110, start=160, bottom=110, end=160)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.16
    for idx, line in enumerate(lines):
        run = p.add_run(line)
        set_run_font(run, latin=CODE_FONT, east_asia=CN_BODY, size=8.3, color=INK)
        if idx < len(lines) - 1:
            run.add_break()
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def add_picture(doc: Document, image_path: Path, caption: str) -> None:
    if not image_path.exists():
        return
    width = 15.2 if image_path.name.startswith("preview-") else 16.2
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(image_path), width=Cm(width))
    cap = doc.add_paragraph(style="Atlas Caption")
    cap.add_run(caption)


def parse_table(lines: list[str], start: int):
    raw: list[str] = []
    idx = start
    while idx < len(lines) and lines[idx].strip().startswith("|"):
        raw.append(lines[idx].strip())
        idx += 1
    def cells(line: str):
        return [part.strip() for part in line.strip().strip("|").split("|")]
    header = cells(raw[0])
    alignments = []
    body_start = 1
    if len(raw) > 1 and re.match(r"^\|?\s*:?-{3,}", raw[1]):
        align_row = cells(raw[1])
        for part in align_row:
            if part.endswith(":") and part.startswith(":"):
                alignments.append(WD_ALIGN_PARAGRAPH.CENTER)
            elif part.endswith(":"):
                alignments.append(WD_ALIGN_PARAGRAPH.RIGHT)
            else:
                alignments.append(WD_ALIGN_PARAGRAPH.LEFT)
        body_start = 2
    else:
        alignments = [WD_ALIGN_PARAGRAPH.LEFT] * len(header)
    rows = [cells(line) for line in raw[body_start:]]
    return header, rows, alignments, idx


def add_markdown_table(doc: Document, header, rows, alignments) -> None:
    table = doc.add_table(rows=1, cols=len(header))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    set_table_borders(table, color=LINE_HEX, size="4")
    header_row = table.rows[0]
    set_repeat_table_header(header_row)
    prevent_row_split(header_row)
    for idx, label in enumerate(header):
        cell = header_row.cells[idx]
        set_cell_shading(cell, PINE_HEX)
        set_cell_margins(cell, top=90, start=90, bottom=90, end=90)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if idx == 0 else alignments[idx]
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(label)
        set_run_font(run, size=8.2, bold=True, color=WHITE)
    for row_index, row in enumerate(rows):
        cells = table.add_row().cells
        prevent_row_split(table.rows[-1])
        for idx, value in enumerate(row):
            cell = cells[idx]
            set_cell_margins(cell, top=80, start=90, bottom=80, end=90)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if row_index % 2 == 1:
                set_cell_shading(cell, "FAF8F2")
            p = cell.paragraphs[0]
            p.alignment = alignments[idx] if idx < len(alignments) else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.22
            add_inline(p, value, size=8.2, color=INK)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def add_cover(doc: Document, toc_titles: list[str]) -> None:
    # Brand band.
    band = doc.add_table(rows=1, cols=1)
    band.alignment = WD_TABLE_ALIGNMENT.CENTER
    band.autofit = False
    band.columns[0].width = Cm(16.4)
    remove_table_borders(band)
    cell = band.cell(0, 0)
    cell.width = Cm(16.4)
    set_cell_shading(cell, PINE_HEX)
    set_cell_margins(cell, top=230, start=260, bottom=230, end=260)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run("ATLAS  /  OPERATIONS CONSOLE")
    set_run_font(run, latin="Georgia", east_asia=CN_SERIF, size=11, bold=True, color=WHITE)
    p2 = cell.add_paragraph()
    p2.paragraph_format.space_after = Pt(0)
    run = p2.add_run("INTERNAL DATA OPERATIONS  ·  LOGIC DOCUMENT")
    set_run_font(run, size=7.6, color=RGBColor(0xD8, 0xEB, 0x8D))

    for _ in range(4):
        doc.add_paragraph()

    label = doc.add_paragraph()
    label.paragraph_format.space_after = Pt(12)
    run = label.add_run("SYSTEM LOGIC  /  V1.0.0")
    set_run_font(run, latin="Georgia", east_asia=CN_SERIF, size=9, bold=True, color=GREEN)

    title = doc.add_paragraph()
    title.paragraph_format.space_after = Pt(3)
    run = title.add_run("Atlas 运营数据台")
    set_run_font(run, latin="Georgia", east_asia=CN_SERIF, size=28, color=INK)

    title2 = doc.add_paragraph()
    title2.paragraph_format.space_after = Pt(17)
    run = title2.add_run("系统逻辑说明")
    set_run_font(run, latin="Georgia", east_asia=CN_SERIF, size=39, color=PINE)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(18)
    run = p.add_run("飞书多维表格驱动的开发者运营数据台")
    set_run_font(run, size=12, color=SOFT)
    run2 = p.add_run("   ·   数据口径与交互逻辑")
    set_run_font(run2, size=12, color=MUTED)

    # Accent rule.
    rule = doc.add_paragraph()
    rule.paragraph_format.space_after = Pt(22)
    set_paragraph_border(rule, "bottom", GREEN_HEX, "10")
    run = rule.add_run(" ")
    set_run_font(run, size=1)

    quote = doc.add_table(rows=1, cols=1)
    quote.alignment = WD_TABLE_ALIGNMENT.LEFT
    quote.autofit = False
    quote.columns[0].width = Cm(12.8)
    remove_table_borders(quote)
    cell = quote.cell(0, 0)
    set_cell_shading(cell, "F0F4EA")
    set_cell_margins(cell, top=150, start=220, bottom=150, end=220)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    add_inline(p, "将飞书中的运营数据转化为可筛选、可核对、可追踪的本地数据资产。", size=10, color=INK)

    for _ in range(5):
        doc.add_paragraph()

    meta = doc.add_table(rows=1, cols=3)
    meta.alignment = WD_TABLE_ALIGNMENT.LEFT
    meta.autofit = False
    for width in (5.4, 5.4, 5.4):
        meta.columns[0].width = Cm(width)
    remove_table_borders(meta)
    cells = meta.rows[0].cells
    values = [
        ("文档版本", "v1.0.0"),
        ("生成日期", "2026-10-30"),
        ("数据快照", "2026-10-29 18:47"),
    ]
    for cell, (label_text, value_text) in zip(cells, values):
        set_cell_margins(cell, top=0, start=0, bottom=0, end=140)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(label_text)
        set_run_font(run, size=7.5, color=MUTED)
        p2 = cell.add_paragraph()
        p2.paragraph_format.space_after = Pt(0)
        run = p2.add_run(value_text)
        set_run_font(run, size=9.5, color=INK, bold=True)

    note = doc.add_paragraph()
    note.paragraph_format.space_before = Pt(28)
    note.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = note.add_run("内部资料  ·  请勿公开分发")
    set_run_font(run, size=8, color=MUTED)

    doc.add_page_break()

    # Document info / manual contents
    h = doc.add_paragraph()
    h.paragraph_format.space_after = Pt(5)
    run = h.add_run("文档说明")
    set_run_font(run, latin="Georgia", east_asia=CN_SERIF, size=24, color=PINE)
    sub = doc.add_paragraph()
    sub.paragraph_format.space_after = Pt(18)
    run = sub.add_run("Document control & reading guide")
    set_run_font(run, size=9, color=MUTED)

    info = [
        ("文档名称", "Atlas 运营数据台 · 系统逻辑说明"),
        ("版本", "v1.0.0"),
        ("生成日期", "2026-10-30"),
        ("适用系统", "Atlas 运营数据台（本仓库）"),
        ("数据快照", "2026-10-29 18:47（Asia/Shanghai）"),
        ("文档范围", "系统架构、同步、筛选、指标口径、API、数据库、前端逻辑、部署与核对记录"),
    ]
    table = doc.add_table(rows=0, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Cm(3.6)
    table.columns[1].width = Cm(12.8)
    set_table_borders(table, color=LINE_HEX, size="4")
    for label_text, value_text in info:
        row = table.add_row()
        set_cell_margins(row.cells[0], top=100, start=120, bottom=100, end=120)
        set_cell_margins(row.cells[1], top=100, start=120, bottom=100, end=120)
        set_cell_shading(row.cells[0], "F5F3EC")
        p = row.cells[0].paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(label_text)
        set_run_font(run, size=8.5, color=MUTED)
        p = row.cells[1].paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(value_text)
        set_run_font(run, size=9, color=INK)

    doc.add_paragraph()
    add_callout(
        doc,
        "阅读提示：本文件说明当前版本已实现的逻辑。飞书字段、视图和数据会持续变化；涉及具体运营数字时，以页面右上角「最近同步」时间和飞书源表为准。",
    )

    contents_title = doc.add_paragraph()
    contents_title.paragraph_format.space_before = Pt(10)
    contents_title.paragraph_format.space_after = Pt(7)
    run = contents_title.add_run("目录")
    set_run_font(run, latin="Georgia", east_asia=CN_SERIF, size=17, color=PINE)

    half = (len(toc_titles) + 1) // 2
    toc_table = doc.add_table(rows=half, cols=2)
    toc_table.alignment = WD_TABLE_ALIGNMENT.LEFT
    toc_table.autofit = False
    toc_table.columns[0].width = Cm(7.9)
    toc_table.columns[1].width = Cm(7.9)
    remove_table_borders(toc_table)
    for idx, title_text in enumerate(toc_titles):
        row = idx % half
        col = 0 if idx < half else 1
        cell = toc_table.cell(row, col)
        set_cell_margins(cell, top=20, start=0, bottom=20, end=80)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.15
        run = p.add_run(title_text)
        set_run_font(run, size=9.2, color=SOFT)

    doc.add_page_break()


def main() -> None:
    markdown = MD_PATH.read_text(encoding="utf-8")
    lines = markdown.splitlines()
    # Collect top-level section titles for the contents page.
    toc_titles = [
        line[3:].strip()
        for line in lines
        if line.startswith("## ") and not line.startswith("## 文档导航")
    ]

    doc = setup_document()
    add_cover(doc, toc_titles)

    # Start at the first numbered section.
    body_start = next(i for i, line in enumerate(lines) if line.startswith("## 1. "))
    i = body_start
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped == "---":
            i += 1
            continue
        if stripped.startswith("#### "):
            p = doc.add_paragraph(style="Heading 3")
            add_inline(p, stripped[5:], size=11.2, color=GREEN)
            i += 1
            continue
        if stripped.startswith("### "):
            p = doc.add_paragraph(style="Heading 2")
            add_inline(p, stripped[4:], size=14, color=PINE)
            i += 1
            continue
        if stripped.startswith("## "):
            p = doc.add_paragraph(style="Heading 1")
            add_inline(p, stripped[3:], size=21, color=PINE)
            set_paragraph_border(p, "bottom", "C9D9CD", "8")
            i += 1
            continue
        if stripped.startswith("!["):
            match = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", stripped)
            if match:
                alt, rel_path = match.groups()
                add_picture(doc, DOCS / rel_path, alt)
            i += 1
            continue
        if stripped.startswith("```"):
            i += 1
            code_lines = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            add_code_block(doc, code_lines)
            continue
        if stripped.startswith("|"):
            header, rows, alignments, i = parse_table(lines, i)
            add_markdown_table(doc, header, rows, alignments)
            continue
        if stripped.startswith("> "):
            quote_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip()[1:].strip())
                i += 1
            add_callout(doc, " ".join(quote_lines))
            continue
        if re.match(r"^\d+\.\s", stripped):
            text = re.sub(r"^\d+\.\s+", "", stripped)
            p = doc.add_paragraph(style="List Number")
            add_inline(p, text)
            i += 1
            continue
        if stripped.startswith("- "):
            text = stripped[2:].strip()
            p = doc.add_paragraph(style="List Bullet")
            add_inline(p, text)
            i += 1
            continue
        # Normal paragraph: collect until next structural line or blank.
        para_lines = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt or nxt.startswith(("#", "|", "```", "![")) or nxt == "---" or nxt.startswith("- ") or re.match(r"^\d+\.\s", nxt):
                break
            para_lines.append(nxt)
            i += 1
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(7)
        add_inline(p, " ".join(para_lines), size=10, color=INK)

    doc.save(str(DOCX_PATH))
    print(f"wrote {DOCX_PATH} ({DOCX_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
