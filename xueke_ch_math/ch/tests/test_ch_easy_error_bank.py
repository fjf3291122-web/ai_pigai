"""语文 ch_easy_error_pic 题图库单元测试。"""
from __future__ import annotations

import unittest
from pathlib import Path

from core.ch_easy_error_bank import (
    apply_bank_to_grading_result,
    bank_student_matches_expected,
    load_bank_entries,
    match_reference_worksheet,
)
from core.easy_error_bank import BankEntry, BankMatchResult, BankQuestion


class ChEasyErrorBankTests(unittest.TestCase):
    def test_load_five_pages(self):
        entries = load_bank_entries()
        ids = {e.worksheet_id for e in entries}
        self.assertIn("page_42", ids)
        self.assertIn("page_57", ids)
        self.assertIn("page_66", ids)
        self.assertIn("page_140", ids)
        self.assertIn("page_148", ids)

    def test_reference_images_exist(self):
        for entry in load_bank_entries():
            self.assertTrue(entry.reference_images, msg=entry.worksheet_id)
            for img in entry.reference_images:
                self.assertTrue(img.is_file(), msg=str(img))

    def test_choice_match(self):
        self.assertTrue(bank_student_matches_expected("( B )", "B", "choice"))
        self.assertFalse(bank_student_matches_expected("( D )", "C", "choice"))

    def test_translation_fuzzy_match(self):
        exp = "土地平坦宽广，房屋整整齐齐，有肥沃的田地、美丽的池沼，桑树、竹林之类。"
        stu = "土地平坦宽广, 房屋整整齐齐, 有肥沃的田地、美丽的池沼、桑树、竹林之类。"
        self.assertTrue(bank_student_matches_expected(stu, exp, "translation"))

    def test_multi_blank_match(self):
        exp = "候鸟迁徙的路线；候鸟迁徙的智慧；候鸟迁徙的困难"
        stu = "候鸟迁徙的路线、候鸟迁徙的智慧、候鸟迁徙的困难"
        self.assertTrue(bank_student_matches_expected(stu, exp, "fill_blank"))

    def test_phash_self_match(self):
        root = Path(__file__).resolve().parent.parent / "ch_easy_error_pic"
        img = root / "page_57.jpg"
        if not img.is_file():
            self.skipTest("page_57.jpg 不存在")
        from core.easy_error_bank import _compute_dhash

        if not _compute_dhash(img):
            self.skipTest("Pillow 未安装或 dHash 不可用")
        matched = match_reference_worksheet(img)
        self.assertIsNotNone(matched)
        self.assertEqual(matched.entry.worksheet_id, "page_57")
        self.assertLessEqual(matched.distance, 8)

    def test_apply_bank_overrides_wrong_choice(self):
        entry = BankEntry(
            worksheet_id="page_42",
            questions=[
                BankQuestion(id="7", lesson_label="7", expected_answer="C", question_type="choice"),
            ],
        )
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "7",
                        "lesson_label": "7",
                        "student_answer": "D",
                        "question_type": "choice",
                    }
                ]
            },
            BankMatchResult(entry=entry, distance=0, matched_image="page_42.jpg", confidence="high"),
        )
        q = data["questions"][0]
        self.assertEqual(q["status"], "错误")
        self.assertTrue(q.get("bank_graded"))


if __name__ == "__main__":
    unittest.main()
