import shutil
import tempfile
import unittest
from pathlib import Path

from compressor import (
    format_zip_name,
    organize_person_folder,
    person_folder_label,
    sanitize_zip_person_name,
)


class SanitizeZipPersonNameTests(unittest.TestCase):
    def test_strips_whitespace_and_illegal_chars(self):
        self.assertEqual(sanitize_zip_person_name(" 余速彬   虾皮 "), "余速彬虾皮")
        self.assertEqual(sanitize_zip_person_name('张三/李四:?*'), "张三李四")

    def test_empty_and_blank(self):
        self.assertEqual(sanitize_zip_person_name(""), "")
        self.assertEqual(sanitize_zip_person_name("   "), "")


class PersonFolderLabelTests(unittest.TestCase):
    def test_uses_ocr_name(self):
        self.assertEqual(person_folder_label("严俊"), "严俊")

    def test_missing_name_when_ocr_empty(self):
        self.assertEqual(person_folder_label(""), "缺名")
        self.assertEqual(person_folder_label("   "), "缺名")
        self.assertEqual(person_folder_label(None), "缺名")


class FormatZipNameTests(unittest.TestCase):
    def test_ggt_with_person_name(self):
        self.assertEqual(
            format_zip_name("T", 0, 0, 760, person_name="严俊"),
            "GGT-760-严俊",
        )

    def test_gg_without_name_keeps_old_form(self):
        self.assertEqual(format_zip_name("", 0, 0, 69), "GG-69")

    def test_falls_back_when_name_empty(self):
        self.assertEqual(format_zip_name("T", 0, 0, 760, person_name=""), "GGT-760")

    def test_缺名_suffix(self):
        self.assertEqual(
            format_zip_name("T", 0, 0, 1410, person_name=person_folder_label("")),
            "GGT-1410-缺名",
        )

    def test_padded_number_with_name(self):
        self.assertEqual(
            format_zip_name("", 3, 1, 1, person_name="张三"),
            "GG-002-张三",
        )


class OrganizePersonFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_flattens_images_renames_and_drops_non_images(self):
        person = self.tmp / "张三"
        nested = person / "证件"
        nested.mkdir(parents=True)
        img1 = nested / "front.jpg"
        img2 = nested / "back.PNG"
        img1.write_bytes(b"FRONT-BYTES")
        img2.write_bytes(b"BACK-BYTES")
        (nested / "note.txt").write_text("keep-out", encoding="utf-8")
        (person / "readme.md").write_text("nope", encoding="utf-8")
        (person / "__MACOSX").mkdir()
        (person / "__MACOSX" / "x.jpg").write_bytes(b"skip")

        new_path = organize_person_folder(person, "GGT-1410-严俊")

        self.assertEqual(new_path.name, "GGT-1410-严俊")
        self.assertTrue(new_path.is_dir())
        self.assertFalse(person.exists())
        names = sorted(p.name for p in new_path.iterdir() if p.is_file())
        self.assertEqual(names, ["back.PNG", "front.jpg"])
        self.assertEqual((new_path / "front.jpg").read_bytes(), b"FRONT-BYTES")
        self.assertEqual((new_path / "back.PNG").read_bytes(), b"BACK-BYTES")
        self.assertFalse(any(p.is_dir() for p in new_path.iterdir()))

    def test_conflict_appends_suffix(self):
        taken = self.tmp / "GGT-1410-缺名"
        taken.mkdir()
        person = self.tmp / "无人脸"
        person.mkdir()
        (person / "a.jpg").write_bytes(b"a")

        new_path = organize_person_folder(person, "GGT-1410-缺名")
        self.assertEqual(new_path.name, "GGT-1410-缺名_01")
        self.assertTrue(taken.is_dir())

    def test_already_named_only_flattens(self):
        person = self.tmp / "GGT-1411-李四"
        nested = person / "sub"
        nested.mkdir(parents=True)
        (nested / "x.jpg").write_bytes(b"x")

        new_path = organize_person_folder(person, "GGT-1411-李四")
        self.assertEqual(new_path.name, "GGT-1411-李四")
        self.assertTrue((new_path / "x.jpg").is_file())
        self.assertFalse((new_path / "sub").exists())


if __name__ == "__main__":
    unittest.main()
