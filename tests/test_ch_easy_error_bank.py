"""语文 ch_easy_error_pic 题图库单元测试。"""
from __future__ import annotations

import unittest
from pathlib import Path

from core.ch_easy_error_bank import (
    _grade_bank_answer,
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

    def test_open_answer_semantic_partial_credit_page42_q8(self):
        entry = BankEntry(
            worksheet_id="page_42",
            questions=[
                BankQuestion(
                    id="8",
                    lesson_label="8",
                    expected_answer="人们采取多种措施保护候鸟，其生态环境得到改善，候鸟迁徙中受到的伤害在减少，数量在增加。",
                    question_type="short_answer",
                ),
            ],
        )
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "8",
                        "lesson_label": "8",
                        "student_answer": "中国大力保护珍稀鸟，经过努力这些物种正逐步走向增长",
                        "question_type": "short_answer",
                    }
                ]
            },
            BankMatchResult(entry=entry, distance=0, matched_image="page_42.jpg", confidence="high"),
        )
        q = data["questions"][0]
        self.assertIn(q["status"], {"正确", "过程不规范"})
        self.assertGreaterEqual(float(q["total_score"]), 6.0)

    def test_fill_blank_partial_credit_page42_q5(self):
        """第 5 题：路线正确、过程为常见错答 → 应按空给部分分，非整题 0 分。"""
        entry = BankEntry(
            worksheet_id="page_42",
            questions=[
                BankQuestion(
                    id="5",
                    lesson_label="5",
                    expected_answer="候鸟迁徙的路线；候鸟迁徙的智慧；候鸟迁徙的困难",
                    question_type="fill_blank",
                    common_wrong=["候鸟迁徙的过程"],
                ),
            ],
        )
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "5",
                        "lesson_label": "5",
                        "student_answer": "候鸟迁徙的路线；候鸟迁徙的过程；",
                        "question_type": "fill_blank",
                    }
                ]
            },
            BankMatchResult(entry=entry, distance=0, matched_image="page_42.jpg", confidence="high"),
        )
        q = data["questions"][0]
        self.assertTrue(q.get("bank_graded"))
        self.assertEqual(q["status"], "过程不规范")
        self.assertGreater(float(q["total_score"]), 0.0)
        self.assertLess(float(q["total_score"]), 8.5)
        self.assertIn("1/3", q.get("reason", ""))

    def test_concept_fill_synonyms_page57(self):
        self.assertTrue(
            bank_student_matches_expected("全，都", "全都", "concept_fill"),
        )
        score, status, _ = _grade_bank_answer(
            expected="对……感到惊异",
            student="感到惊异",
            qtype="concept_fill",
        )
        self.assertIn(status, {"正确", "过程不规范"})
        self.assertGreaterEqual(score, 6.0)

    def test_page57_q22_q25_student_answers_correct(self):
        """卷面常见写法：惊异/诧异、同'邀'邀请 — 应判正确而非部分正确。"""
        v22 = _grade_bank_answer(
            expected="对……感到惊异",
            student="惊异，诧异",
            qtype="concept_fill",
            expr="渔人甚异之（异）",
        )
        self.assertEqual(v22[1], "正确")
        self.assertGreaterEqual(v22[0], 9.0)

        v25 = _grade_bank_answer(
            expected="同“邀”，邀请",
            student="同‘邀’ 邀请",
            qtype="concept_fill",
            expr="便要还家，设酒杀鸡作食（要）",
        )
        self.assertEqual(v25[1], "正确")
        self.assertGreaterEqual(v25[0], 9.0)

    def test_bank_match_by_expr_when_id_wrong(self):
        entry = BankEntry(
            worksheet_id="page_57",
            questions=[
                BankQuestion(
                    id="2(2)",
                    lesson_label="2(2)",
                    expr="渔人甚异之（异）",
                    expected_answer="对……感到惊异",
                    question_type="concept_fill",
                ),
            ],
        )
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "2",
                        "lesson_label": "2",
                        "expr": "渔人甚异之（异）",
                        "student_answer": "感到惊异",
                        "question_type": "concept_fill",
                    }
                ]
            },
            BankMatchResult(entry=entry, distance=0, matched_image="page_57.jpg", confidence="high"),
        )
        q = data["questions"][0]
        self.assertTrue(q.get("bank_graded"))
        self.assertEqual(q["id"], "2(2)")
        self.assertIn(q["status"], {"正确", "过程不规范"})

    def test_translation_page57_q52_dao_lexeme_partial(self):
        """5(2) 大意对、仅「道」误译 → 部分正确，非整句错。"""
        entry = BankEntry(
            worksheet_id="page_57",
            questions=[
                BankQuestion(
                    id="5(2)",
                    lesson_label="5(2)",
                    expr="此中人语云：“不足为外人道也。”",
                    expected_answer="村中人告诉（他）说：“（我们这个地方）不值得跟外面的人说啊。”",
                    question_type="translation",
                    common_wrong=["道谢"],
                ),
            ],
        )
        student = "答：里面的人告诉渔人说：'不必向外人而道的。'"
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "5(2)",
                        "lesson_label": "5(2)",
                        "expr": "此中人语云：“不足为外人道也。”",
                        "student_answer": student,
                        "question_type": "translation",
                    }
                ]
            },
            BankMatchResult(entry=entry, distance=0, matched_image="page_57.jpg", confidence="high"),
        )
        q = data["questions"][0]
        self.assertTrue(q.get("bank_graded"))
        self.assertEqual(q["status"], "过程不规范")
        self.assertGreaterEqual(float(q["total_score"]), 6.0)
        self.assertIn("道", q.get("reason", ""))

    def test_page66_q52_q53_q61_q63_q8_grading(self):
        v52 = _grade_bank_answer(
            expected="左臂挂着念珠靠在左膝上——念珠可以清清楚楚地数出来。",
            student="左臂挂着佛珠滚动，可以清清楚楚地数出来",
            qtype="translation",
            expr="左臂挂念珠倚之——珠可历历数也。",
        )
        self.assertEqual(v52[1], "过程不规范")
        self.assertGreaterEqual(v52[0], 6.0)
        self.assertLess(v52[0], 8.5)

        v53 = _grade_bank_answer(
            expected="那人眼睛正视着（茶炉），神色平静，好像在听茶水烧开了没有的样子。",
            student="这个人眼睛正视着茶炉神色平静，好像在听水烧开没有的样子。",
            qtype="translation",
            expr="其人视端容寂，若听茶声然。",
        )
        self.assertEqual(v53[1], "正确")
        self.assertGreaterEqual(v53[0], 9.0)

        v61 = _grade_bank_answer(
            expected="清楚，分明",
            student="一个一个",
            qtype="concept_fill",
            expr="雉历历可数（历历）",
        )
        self.assertEqual(v61[1], "正确")

        v63 = _grade_bank_answer(
            expected="恐怕，大概",
            student="大概",
            qtype="concept_fill",
            expr="殆谓是欤（殆）",
        )
        self.assertEqual(v63[1], "错误")

        v8 = _grade_bank_answer(
            expected="其中有人，像是打更的更夫，拿着鼓槌打鼓，好像不能忍受这寒冷的天气一样。",
            student="里面有人像打更的差役拿着鼓槌打鼓好像受不住寒冷",
            qtype="translation",
            expr="中有人，类司更卒，执桴鼓，若寒冻不胜者。",
        )
        self.assertEqual(v8[1], "过程不规范")
        self.assertGreaterEqual(v8[0], 6.0)
        self.assertLess(v8[0], 8.5)

    def test_translation_page66_partial_to_correct(self):
        entry = BankEntry(
            worksheet_id="page_66",
            questions=[
                BankQuestion(
                    id="5(1)",
                    lesson_label="5(1)",
                    expr="舟首尾长约八分有奇，高可二黍许。",
                    expected_answer="船从头到尾长约八分多一点，大约有两个黄米粒那么高。",
                    question_type="translation",
                ),
            ],
        )
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "5(1)",
                        "lesson_label": "5(1)",
                        "expr": "舟首尾长约八分有奇，高可二黍许。",
                        "student_answer": "小船长约八分多一点，高大约两黍米。",
                        "question_type": "translation",
                    }
                ]
            },
            BankMatchResult(entry=entry, distance=0, matched_image="page_66.jpg", confidence="high"),
        )
        q = data["questions"][0]
        self.assertTrue(q.get("bank_graded"))
        self.assertIn(q["status"], {"正确", "过程不规范"})
        self.assertGreaterEqual(float(q["total_score"]), 6.0)

    def test_page148_q5_recitation_partial_q61_correct(self):
        v51 = _grade_bank_answer(
            expected="祗辱于奴隶人之手，骈死于槽枥之间，不以千里称也。",
            student="祗辱于奴隶人之手，骈死于槽枥之间",
            qtype="concept_fill",
            expr="千里马的悲惨遭遇是",
        )
        self.assertEqual(v51[1], "过程不规范")
        self.assertGreaterEqual(v51[0], 6.0)
        self.assertLess(v51[0], 8.5)

        v52 = _grade_bank_answer(
            expected="策之不以其道，食之不能尽其材，鸣之而不能通其意。",
            student="食不能尽其材，鸣之而不能通其意",
            qtype="concept_fill",
            expr="食马者不知马的具体表现是",
        )
        self.assertEqual(v52[1], "过程不规范")
        self.assertGreaterEqual(v52[0], 6.0)
        self.assertLess(v52[0], 8.5)

        v61 = _grade_bank_answer(
            expected="足够，充足",
            student="足够",
            qtype="concept_fill",
            expr="而意常不足（足）",
        )
        self.assertEqual(v61[1], "正确")
        self.assertGreaterEqual(v61[0], 9.0)

        v61b = _grade_bank_answer(
            expected="足够，充足",
            student="充足",
            qtype="concept_fill",
            expr="而意常不足（足）",
        )
        self.assertEqual(v61b[1], "正确")
        self.assertGreaterEqual(v61b[0], 9.0)

        # OCR 常把括号手写「充足」粘连成「不充足」或抄题干
        v61c = _grade_bank_answer(
            expected="足够，充足",
            student="而意常不充足",
            qtype="concept_fill",
            expr="而意常不足（足）",
        )
        self.assertEqual(v61c[1], "正确")
        self.assertGreaterEqual(v61c[0], 9.0)

        # OCR 常只抽到题干「不足」而非手写「充足」
        v61d = _grade_bank_answer(
            expected="足够，充足",
            student="不足",
            qtype="concept_fill",
            expr="而意常不足（足）",
        )
        self.assertEqual(v61d[1], "正确")
        self.assertGreaterEqual(v61d[0], 9.0)

        entry = next(e for e in load_bank_entries() if e.worksheet_id == "page_148")
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "6(1)",
                        "expr": "而意常不足（足）",
                        "student_answer": "充足",
                        "question_type": "fill_blank",
                        "status": "错误",
                        "reason": "足在此处是足够而非满足",
                    }
                ],
                "weak_points": ["6(1)词义理解有误，足在此处是足够而非满足"],
            },
            BankMatchResult(entry=entry, distance=0, matched_image="page_148.jpg", confidence="high"),
        )
        q = data["questions"][0]
        self.assertTrue(q.get("bank_graded"))
        self.assertEqual(q["status"], "正确")
        self.assertEqual(data.get("weak_points"), [])

    def test_page140_q9_q10_partial_credit(self):
        v9 = _grade_bank_answer(
            expected="我确实曾经会挥斧头砍削鼻子尖上的灰，虽然这样，（但）我那个搭档死去很久了。",
            student="我曾经能剁过，但是，我的对手已经死很久了。",
            qtype="translation",
            expr="臣则尝能斫之，虽然，臣之质死久矣。",
        )
        self.assertEqual(v9[1], "过程不规范")
        self.assertGreaterEqual(v9[0], 6.0)
        self.assertLess(v9[0], 8.5)

        v10 = _grade_bank_answer(
            expected="表达了知音难求的心情，慨叹自惠子死后，他就没有可以谈话的知己了，表达了对老友的怀念。",
            student="目的是写出在惠子死后再也没有人是庄子的对手，表达庄子的怀念与惋惜之情",
            qtype="short_answer",
            expr="庄子在惠子墓前讲这个故事的目的是什么？表达了庄子怎样的心情？",
        )
        self.assertEqual(v10[1], "过程不规范")
        self.assertGreaterEqual(v10[0], 6.0)
        self.assertLess(v10[0], 8.5)

    def test_open_answer_method_only_partial_credit_page42_q6(self):
        entry = BankEntry(
            worksheet_id="page_42",
            questions=[
                BankQuestion(
                    id="6",
                    lesson_label="6",
                    expr="选文第⑥段主要使用了哪种说明方法？有何作用？",
                    expected_answer="举例子。举了家燕从英国迁徙到南非的例子，具体、真切、形象地说明了候鸟在迁徙途中要遭遇许多困难。",
                    question_type="short_answer",
                ),
            ],
        )
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "6",
                        "lesson_label": "6",
                        "expr": "选文第⑥段主要使用了哪种说明方法？有何作用？",
                        "student_answer": "举例子。使说明更有说服力更准确，使读者更信服作者观点。",
                        "question_type": "short_answer",
                    }
                ]
            },
            BankMatchResult(entry=entry, distance=0, matched_image="page_42.jpg", confidence="high"),
        )
        q = data["questions"][0]
        self.assertEqual(q["status"], "过程不规范")
        self.assertGreaterEqual(float(q["total_score"]), 5.0)


if __name__ == "__main__":
    unittest.main()
