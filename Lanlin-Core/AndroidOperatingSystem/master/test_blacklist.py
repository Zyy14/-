import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from blacklist import Blacklist, _record_key


def _person(**kwargs):
    defaults = dict(
        name="",
        id_number="",
        address="",
        credit_code="",
        company_name="",
        legal_person="",
        folder_name="",
        source_dir="",
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


class CompanyNameDuplicateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "bl.json"
        self.bl = Blacklist(self.path)
        self.bl.load()

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_company_as_old_gg_t_without_id_is_severe(self):
        self.bl.history.append(
            {
                "name": "伍永鑫",
                "id_number": "",
                "credit_code": "",
                "company_name": "乡城县蔚隆品电子商务有限公司",
                "folder_name": "GG-T262",
                "source_dir": "七月第二批次",
            }
        )
        current = _person(
            name="伍永鑫",
            id_number="510123198812084059",
            credit_code="91513336MAETMAT944",
            company_name="乡城县蔚隆品电子商务有限公司",
        )
        hits = self.bl.check(current)
        self.assertTrue(any("严重重复" in h and "公司名称" in h for h in hits), hits)

    def test_fullwidth_and_halfwidth_parentheses_match(self):
        self.bl.history.append(
            {
                "name": "岳万萍",
                "company_name": "株洲芽泮商贸店（个人独资）",
                "folder_name": "GG-T205",
                "source_dir": "六月第一批次",
            }
        )
        current = _person(
            name="岳万萍",
            id_number="430181199001011234",
            company_name="株洲芽泮商贸店(个人独资)",
        )
        hits = self.bl.check(current)
        self.assertTrue(any("严重重复" in h for h in hits), hits)

    def test_same_name_different_company_without_id_is_not_duplicate(self):
        self.bl.history.append(
            {
                "name": "方文武",
                "company_name": "甘肃文武传媒有限公司",
                "folder_name": "GG-T225",
                "source_dir": "六月第一批次",
            }
        )
        current = _person(
            name="方文武",
            id_number="330381198801011234",
            company_name="龙港市阿扎二手车销售有限公司",
        )
        hits = self.bl.check(current)
        self.assertEqual(hits, [])


class HistoryKeyTests(unittest.TestCase):
    def test_company_fallback_key_lets_gg_t_records_persist(self):
        rec = {
            "name": "伍永鑫",
            "id_number": "",
            "credit_code": "",
            "company_name": "乡城县蔚隆品电子商务有限公司",
        }
        self.assertTrue(_record_key(rec).startswith("CO|"))

        tmp = tempfile.TemporaryDirectory()
        path = Path(tmp.name) / "bl.json"
        bl = Blacklist(path)
        bl.load()
        bl.batch.append(rec)
        bl.save()
        bl2 = Blacklist(path)
        bl2.load()
        self.assertEqual(len(bl2.history), 1)
        self.assertEqual(bl2.history[0]["company_name"], rec["company_name"])
        tmp.cleanup()


class RocketImportTests(unittest.TestCase):
    def test_uses_chinese_company_when_name_column_is_gg_code(self):
        from blacklist import records_from_rocket_rows

        rows = [
            {
                "公司名称": "GG-T150",
                "公司中文名称": "禹州市圳楂商贸有限公司",
                "人员信息": "候中州",
                "映射谷歌账号": "GG-T150",
                "料子批次": "五月第一批次",
            }
        ]
        recs = records_from_rocket_rows(rows)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["company_name"], "禹州市圳楂商贸有限公司")
        self.assertEqual(recs[0]["name"], "候中州")
        self.assertEqual(recs[0]["folder_name"], "GG-T150")
        self.assertEqual(recs[0]["source_dir"], "五月第一批次")

    def test_parses_name_from_id_card_dump(self):
        from blacklist import records_from_rocket_rows

        rows = [
            {
                "公司名称": "贵州臻麦颜传媒工作室",
                "人员信息": "姓名 黄福财\n性别男民族汉\n出生\n2005年7月27日",
                "映射谷歌账号": "GG-T50",
                "料子批次": "未知",
            }
        ]
        recs = records_from_rocket_rows(rows)
        self.assertEqual(recs[0]["name"], "黄福财")


if __name__ == "__main__":
    unittest.main()
