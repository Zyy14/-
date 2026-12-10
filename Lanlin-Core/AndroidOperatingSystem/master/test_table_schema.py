import unittest

from exporter import COLUMNS


class MasterTableColumnsTests(unittest.TestCase):
    def test_home_english_fields_follow_ocr_address(self):
        names = [c[0] for c in COLUMNS]
        home = names.index("家庭住址")
        self.assertEqual(
            names[home : home + 5],
            ["家庭住址", "家庭住址街道", "家庭住址城市", "家庭住址省份", "家庭住址邮编"],
        )

    def test_company_english_fields_follow_ocr_address(self):
        names = [c[0] for c in COLUMNS]
        co = names.index("公司住所")
        self.assertEqual(
            names[co : co + 5],
            ["公司住所", "公司住址街道", "公司住址城市", "公司住址省份", "公司住址邮编"],
        )

    def test_duns_status_columns_exist(self):
        names = [c[0] for c in COLUMNS]
        for col in ("DUNS编码", "邓白氏状态", "邓白氏提交时间", "邓白氏备注"):
            self.assertIn(col, names)
        self.assertLess(names.index("是否有效"), names.index("DUNS编码"))
