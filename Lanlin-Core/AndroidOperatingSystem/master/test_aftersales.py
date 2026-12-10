import unittest

from export_aftersales import classify


class AftersalesClassifyTests(unittest.TestCase):
    def _row(self, **kwargs):
        base = {
            "是否有效": "否",
            "异常备注": "",
            "邓白氏状态": "",
            "邓白氏备注": "",
            "DUNS编码": "",
            "是否过期": "否",
        }
        base.update(kwargs)
        return base

    def test_missing_docs_go_to_aftersales(self):
        hit = classify(self._row(异常备注="料子不全：缺少身份证正面"))
        self.assertIsNotNone(hit)
        self.assertEqual(hit[0], "证件异常")

    def test_empty_folder(self):
        hit = classify(self._row(异常备注="空文件夹：未找到任何图片"))
        self.assertEqual(hit[0], "证件异常")

    def test_pending_manual_excluded(self):
        self.assertIsNone(
            classify(self._row(是否有效="待人工排查", 异常备注="企查查工商信息未匹配到 → 待人工排查"))
        )

    def test_usable_with_duns_excluded(self):
        self.assertIsNone(
            classify(self._row(是否有效="是", DUNS编码="123456789"))
        )

    def test_usable_not_yet_applied_excluded(self):
        self.assertIsNone(classify(self._row(是否有效="是")))

    def test_legacy_usable_still_works(self):
        self.assertIsNone(
            classify(self._row(是否有效="", 是否可用="可用", DUNS编码="123456789"))
        )


if __name__ == "__main__":
    unittest.main()
