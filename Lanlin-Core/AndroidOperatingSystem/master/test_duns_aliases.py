import unittest

from duns_fields import canonicalize_company, flag_is_yes, is_master_table, usable_ok


class DunsMasterAliasTests(unittest.TestCase):
    def test_maps_master_columns(self):
        row = {
            "公司名称": "十堰平俊科技有限公司",
            "英文名称": "Shiyan Pingjun",
            "公司住址街道": "No.1 Beijing Road, Maojian District",
            "公司住址城市": "Shiyan",
            "公司住址省份": "Hubei",
            "公司住址邮编": "442000",
            "是否有效": "是",
            "异常备注": "",
        }
        out = canonicalize_company(row)
        self.assertEqual(out["公司中文名"], "十堰平俊科技有限公司")
        self.assertEqual(out["公司英文名"], "Shiyan Pingjun")
        self.assertEqual(out["公司地址"], "No.1 Beijing Road, Maojian District")
        self.assertEqual(out["城市"], "Shiyan")
        self.assertEqual(out["省份"], "Hubei")
        self.assertEqual(out["邮政编码"], "442000")

    def test_detects_master_and_skips_unusable(self):
        self.assertTrue(is_master_table(["姓名", "公司名称", "是否有效", "异常备注"]))
        self.assertTrue(is_master_table(["姓名", "公司名称", "是否可用", "异常备注"]))
        self.assertTrue(usable_ok({"是否有效": "是"}))
        self.assertTrue(usable_ok({"是否可用": "可用"}))
        self.assertTrue(flag_is_yes("是"))
        self.assertFalse(usable_ok({"是否有效": "否"}))
        self.assertFalse(usable_ok({"是否可用": "不可用"}))
        self.assertFalse(usable_ok({"是否有效": "待人工排查"}))


if __name__ == "__main__":
    unittest.main()
