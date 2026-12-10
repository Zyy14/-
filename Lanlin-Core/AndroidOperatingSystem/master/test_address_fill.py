import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook, load_workbook

from address_fill import fill_english_addresses, format_postal, write_postal
from exporter import COLUMNS, export_to_excel
from processor import PersonData


class PostalFormatTests(unittest.TestCase):
    def test_keeps_leading_zero(self):
        self.assertEqual(format_postal("010000"), "010000")
        self.assertEqual(format_postal(10000), "010000")
        self.assertEqual(format_postal("430000"), "430000")
        self.assertEqual(format_postal(""), "")


class FillEnglishAddressTests(unittest.TestCase):
    def test_fills_home_and_company_with_rules(self):
        wb = Workbook()
        ws = wb.active
        headers = [
            "家庭住址", "公司住所", "企查查企业地址",
        ]
        for i, h in enumerate(headers, 1):
            ws.cell(1, i, h)
        ws.cell(2, 1, "湖北省武汉市洪山区珞喻路1037号")
        ws.cell(2, 2, "执照上的旧地址")
        ws.cell(2, 3, "广东省广州市天河区天河路1号")

        stats = fill_english_addresses(ws, use_llm=False)
        self.assertGreaterEqual(stats["home"], 1)
        self.assertGreaterEqual(stats["company"], 1)

        col = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
        self.assertEqual(ws.cell(2, 1).value, "湖北省武汉市洪山区珞喻路1037号")
        self.assertEqual(ws.cell(2, 2).value, "执照上的旧地址")
        home_prov = str(ws.cell(2, col["家庭住址省份"]).value or "")
        co_prov = str(ws.cell(2, col["公司住址省份"]).value or "")
        self.assertTrue(home_prov.isascii() and home_prov)
        self.assertTrue(co_prov.isascii() and co_prov)
        self.assertIn(home_prov, ("Hubei", "Hubei Province"))
        postal = ws.cell(2, col["家庭住址邮编"])
        self.assertEqual(postal.number_format, "@")
        self.assertEqual(len(str(postal.value or "")), 6)

    def test_overwrite_replaces_existing_english(self):
        wb = Workbook()
        ws = wb.active
        ws.cell(1, 1, "家庭住址")
        ws.cell(1, 2, "家庭住址街道")
        ws.cell(1, 3, "家庭住址城市")
        ws.cell(1, 4, "家庭住址省份")
        ws.cell(1, 5, "家庭住址邮编")
        ws.cell(2, 1, "湖北省武汉市洪山区珞喻路1037号")
        ws.cell(2, 2, "OLD-STREET")
        stats = fill_english_addresses(ws, use_llm=False, overwrite=True)
        self.assertGreaterEqual(stats["home"], 1)
        col = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
        self.assertNotEqual(ws.cell(2, col["家庭住址街道"]).value, "OLD-STREET")
        self.assertEqual(ws.cell(2, col["家庭住址省份"]).value, "Hubei")

    def test_export_then_fill_roundtrip(self):
        data = PersonData(
            folder_name="严俊",
            source_dir="8月第三批次料子",
            folder_path="/tmp/严俊",
            name="严俊",
            address="湖北省十堰市茅箭区北京路1号",
            company_name="十堰平俊科技有限公司",
            company_address="湖北省十堰市茅箭区北京路1号",
            zip_name="GGT-760-严俊.zip",
        )
        with TemporaryDirectory() as td:
            path = Path(td) / "证件信息.xlsx"
            export_to_excel([data], str(path))
            wb = load_workbook(path)
            ws = wb.active
            names = [c[0] for c in COLUMNS]
            self.assertEqual([ws.cell(1, i).value for i in range(1, len(names) + 1)], names)
            fill_english_addresses(ws, use_llm=False)
            col = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
            self.assertEqual(ws.cell(2, col["家庭住址"]).value, data.address)
            self.assertTrue(str(ws.cell(2, col["公司住址省份"]).value or "").isascii())
            self.assertEqual(ws.cell(2, col["压缩包"]).value, "GGT-760-严俊")
            wb.close()
