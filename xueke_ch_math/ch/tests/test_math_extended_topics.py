"""有理数性质、分式、三角函数等扩展题型的本地上下文检测回归。"""
import unittest

from math_correct import (
    FRACTION_LESSON_FIXED_CORRECTIONS,
    build_correct_steps,
    detect_invalid_equal_steps,
    force_fraction_lesson_correction,
    has_effective_handwritten_content,
    is_algebraic_fraction_context,
    is_extended_symbolic_context,
    is_rational_number_advanced_context,
    is_trigonometry_context,
    lacks_effective_student_response,
    apply_answer_only_grading,
    apply_fraction_lesson_guard,
    infer_question_type,
    local_fraction_lesson_verdict,
    normalize_question,
    reason_claims_answer_fully_correct,
    reason_claims_answer_partially_correct,
    reason_describes_student_handwriting,
    uses_non_arithmetic_grading,
    validate_daoxue3_combined_fill,
)


class TestExtendedTopicContext(unittest.TestCase):
    def test_trigonometry_detection(self):
        self.assertTrue(is_trigonometry_context("sin 60° 的值", ""))
        self.assertTrue(is_trigonometry_context("解直角三角形应用", "北偏东60°"))
        self.assertFalse(is_trigonometry_context("21×(60-55)", ""))

    def test_algebraic_fraction_detection(self):
        self.assertTrue(is_algebraic_fraction_context("约分: (x^2-1)/(x^2-9)", ""))
        self.assertTrue(is_algebraic_fraction_context("", "最简公分母 12x^2y^3z"))
        self.assertFalse(is_algebraic_fraction_context("(52-7)×6", ""))

    def test_rational_number_advanced_detection(self):
        self.assertTrue(is_rational_number_advanced_context("若|x|=7，求x的倒数", ""))
        self.assertTrue(is_rational_number_advanced_context("", "数轴上 a<-1<0<b"))
        self.assertTrue(is_rational_number_advanced_context("(-xy)^2023", "xy互为倒数"))

    def test_uses_non_arithmetic_includes_extended(self):
        expr = "化简 (x^2+6x+9)/(x^2-9)"
        self.assertTrue(uses_non_arithmetic_grading(expr, ""))
        self.assertTrue(is_extended_symbolic_context(expr, ""))

    def test_no_invalid_equal_steps_on_fraction(self):
        expr = "通分 1/(3x) 与 y/(5x^2)"
        work = "LCD=15x^2, 得 5y/(15x^2)"
        self.assertEqual(detect_invalid_equal_steps(work, expr, work), [])

    def test_build_correct_steps_hint_for_trig(self):
        hint = build_correct_steps("求 sin30°", "")
        self.assertIn("sin", hint.lower() or hint)
        self.assertIn("角度", hint)

    def test_algebraic_answer_counts_as_answered(self):
        self.assertTrue(has_effective_handwritten_content("", "12x^2y^3z", "求最简公分母"))
        self.assertTrue(has_effective_handwritten_content("(x+3)/(x-3)", "", "约分"))
        self.assertFalse(lacks_effective_student_response("约分", "", "12x^2y^3z"))

    def test_reason_handwriting_rescue_from_blank_fields(self):
        q = normalize_question(
            {
                "expr": "约分 (x^2+6x+9)/(x^2-9)",
                "student_work": "",
                "student_answer": "",
                "expected_answer": "(x+3)/(x-3)",
                "status": "错误",
                "process_score": 3,
                "result_score": 0,
                "structure_score": 0,
                "reason": "学生化简得 (x+3)/(x-2)，分母因式分解后约分错误。",
            }
        )
        self.assertNotEqual(q["status"], "未作答")
        self.assertTrue(reason_describes_student_handwriting(q["reason"]))

    def test_choice_no_process_score(self):
        q = normalize_question(
            {
                "id": 2,
                "question_type": "choice",
                "expr": "下列各分式中，是最简分式的是",
                "student_work": "",
                "student_answer": "A",
                "expected_answer": "A",
                "status": "过程不规范",
                "process_score": 4,
                "result_score": 3,
                "structure_score": 1,
                "reason": "选项正确但未写推导过程。",
            }
        )
        self.assertEqual(q["status"], "正确")
        self.assertEqual(q["process_score"], 0)
        self.assertEqual(q["result_score"], 10)
        self.assertEqual(q["total_score"], 10)

    def test_infer_concept_fill(self):
        self.assertEqual(
            infer_question_type("自主导学：约分要把分子分母同除以____", "", "因式分解"),
            "concept_fill",
        )
        self.assertEqual(
            infer_question_type("若分子和分母中至少有一个是多项式，则先____，再____", "", ""),
            "concept_fill",
        )
        self.assertEqual(
            infer_question_type("确定最简公分母：①如果各分母的系数都是整数", "", ""),
            "concept_fill",
        )

    def test_chinese_concept_counts_as_answered(self):
        self.assertTrue(has_effective_handwritten_content("", "因式分解", "若分子和分母"))
        self.assertFalse(
            lacks_effective_student_response(
                "若分子和分母中至少有一个是多项式，则先____，再____",
                "",
                "因式分解",
            )
        )

    def test_concept_fill_wrong_answer_scoring(self):
        q = normalize_question(
            {
                "expr": "若分子和分母中至少有一个是多项式，则先____，再____",
                "student_work": "",
                "student_answer": "因式分解,约分",
                "expected_answer": "因式分解,约分",
                "status": "正确",
                "process_score": 6,
                "result_score": 3,
                "structure_score": 1,
                "reason": "填空正确。",
            }
        )
        self.assertEqual(q["question_type"], "concept_fill")
        self.assertEqual(q["process_score"], 0)
        self.assertEqual(q["result_score"], 10)
        self.assertEqual(q["total_score"], 10)

    def test_fully_correct_reason_overrides_error_status(self):
        q = normalize_question(
            {
                "expr": "若分子和分母中至少有一个是多项式，则先____，再____",
                "student_work": "",
                "student_answer": "因式分解,约分",
                "expected_answer": "因式分解,约分",
                "status": "错误",
                "process_score": 0,
                "result_score": 0,
                "structure_score": 0,
                "reason": "学生填「因式分解」「约分」，完全正确，是标准步骤。",
            }
        )
        self.assertEqual(q["status"], "正确")
        self.assertEqual(q["total_score"], 10)
        self.assertEqual(q["process_score"], 0)

    def test_partial_concept_fill_scoring(self):
        q = normalize_question(
            {
                "expr": "确定最简公分母：①系数取____",
                "student_answer": "最小公倍数",
                "expected_answer": "最小公倍数,所有,最高",
                "status": "错误",
                "reason": "第一空基本正确，后两空也正确。",
            }
        )
        self.assertGreater(q["total_score"], 0)
        self.assertEqual(q["process_score"], 0)


class TestFractionLessonVerdict(unittest.TestCase):
    def test_daoxue1_wrong_answer(self):
        v = local_fraction_lesson_verdict(
            {
                "expr": "约分：把分子分母同除以____",
                "student_answer": "一个数式式子",
            },
            "concept_fill",
        )
        self.assertIsNotNone(v)
        self.assertEqual(v["expected"], "公因式")
        self.assertEqual(v["score"], 0.0)

    def test_daoxue3_blank2_wrong(self):
        v = local_fraction_lesson_verdict(
            {
                "expr": "确定最简公分母：取各分母中所有字母的____",
                "student_answer": "相同",
            },
            "concept_fill",
        )
        self.assertIsNotNone(v)
        self.assertEqual(v["expected"], "所有字母")

    def test_daoxue3_blank3_wrong(self):
        v = local_fraction_lesson_verdict(
            {
                "expr": "再取它们的____作为公分母中字母的指数",
                "student_answer": "最小次",
            },
            "concept_fill",
        )
        self.assertIsNotNone(v)
        self.assertEqual(v["expected"], "最高次幂")

    def test_pitfall_incomplete(self):
        v = local_fraction_lesson_verdict(
            {
                "expr": "易错点睛：已知 x/y=3，求 (x^2+xy)/(x^2-y^2)",
                "student_work": "x=3k, y=k",
                "student_answer": "",
            },
            "worked_example",
        )
        self.assertIsNotNone(v)
        self.assertEqual(v["expected"], "3/2")
        self.assertEqual(v["score"], 0.0)

    def test_q5_2_wrong_x(self):
        v = local_fraction_lesson_verdict(
            {
                "expr": "5(2) 化简 (x-1)/(x^2-1)",
                "student_answer": "x",
            },
            "calculation",
        )
        self.assertIsNotNone(v)
        self.assertEqual(v["expected"], "1/(x+1)")
        self.assertEqual(v["score"], 7.0)
        self.assertEqual(v["reason"], FRACTION_LESSON_FIXED_CORRECTIONS["5(2)"])

    def test_fixed_correction_text_daoxue1(self):
        q = force_fraction_lesson_correction(
            {
                "expr": "约分：把分子分母同除以____",
                "student_answer": "一个数式式子",
                "status": "过程不规范",
                "reason": "第一空错误。约分必须除以公因式...",
            },
            "concept_fill",
            daoxue_worksheet=True,
        )
        self.assertTrue(q.get("fixed_correction"))
        self.assertEqual(q["lesson_label"], "1(1)")
        self.assertEqual(q["reason"], FRACTION_LESSON_FIXED_CORRECTIONS["1(1)"])
        self.assertEqual(q["total_score"], 0)

    def test_q5_2_correct(self):
        v = local_fraction_lesson_verdict(
            {
                "expr": "(x-1)/(x^2-1)",
                "student_answer": "1/(x+1)",
            },
            "calculation",
        )
        self.assertIsNotNone(v)
        self.assertEqual(v["score"], 10.0)

    def test_guard_overrides_fully_correct_reason(self):
        q = normalize_question(
            {
                "expr": "约分：分子分母同除以____",
                "student_answer": "一个数或式子",
                "status": "正确",
                "reason": "完全正确。",
            }
        )
        self.assertEqual(q["status"], "错误")
        self.assertEqual(q["total_score"], 0)
        self.assertEqual(q["reason"], FRACTION_LESSON_FIXED_CORRECTIONS["1(1)"])

    def test_daoxue3_combined_wrong(self):
        v = validate_daoxue3_combined_fill(
            "确定最简公分母：①系数取____，②字母取____，③次数取____",
            "最小公倍数,相同,最小次",
        )
        self.assertIsNotNone(v)
        self.assertEqual(v["status"], "过程不规范")
        self.assertLess(v["score"], 10.0)
        self.assertEqual(v["reason"], FRACTION_LESSON_FIXED_CORRECTIONS["3(2)"])

    def test_daoxue3_coefficient_only_wrong(self):
        q = normalize_question(
            {
                "expr": "确定最简公分母：①如果各分母的系数都是整数，通常取它们系数的____",
                "student_answer": "相同",
                "status": "正确",
                "reason": "完全正确。",
            }
        )
        self.assertEqual(q["status"], "错误")
        self.assertEqual(q["total_score"], 0)

    def test_fully_correct_reason_no_override_when_wrong(self):
        q = normalize_question(
            {
                "expr": "确定最简公分母：取各分母中所有字母的____",
                "student_answer": "相同",
                "expected_answer": "所有字母",
                "status": "正确",
                "reason": "完全正确。",
            }
        )
        self.assertEqual(q["status"], "错误")
        self.assertEqual(q["total_score"], 0)
        self.assertEqual(q["reason"], FRACTION_LESSON_FIXED_CORRECTIONS["3(2)"])


    def test_expand_merged_daoxue1_3(self):
        from math_correct import expand_merged_daoxue_questions

        merged = {
            "id": "导学1-3",
            "expr": "确定最简公分母：①如果各分母的系数都是整数，通常取它们系数的____…",
            "student_answer": "最小公倍数,相同,最小次",
            "status": "正确",
            "total_score": 10,
        }
        out = expand_merged_daoxue_questions([merged])
        ids = [str(q["id"]) for q in out]
        self.assertIn("3(1)", ids)
        self.assertIn("3(2)", ids)
        self.assertIn("3(3)", ids)
        by_id = {str(q["id"]): q for q in out}
        self.assertEqual(by_id["3(2)"]["student_answer"], "相同")
        self.assertEqual(by_id["3(3)"]["student_answer"], "最小次")

    def test_expand_daoxue3_only(self):
        from math_correct import expand_merged_daoxue_questions

        merged = {
            "id": "导学3",
            "expr": "确定最简公分母：①系数____，②字母____，③次数____",
            "student_answer": "最小公倍数,相同,最小次",
        }
        out = expand_merged_daoxue_questions([merged])
        self.assertEqual(len([q for q in out if str(q["id"]).startswith("3(")]), 3)


    def test_remap_daoxue2_from_wrong_id(self):
        from math_correct import normalize_daoxue_question_shapes

        merged = {
            "id": "1(2)",
            "expr": "若分子和分母中至少有一个是多项式，则先____，再____",
            "student_answer": "因式分解,约分",
        }
        out = normalize_daoxue_question_shapes([merged])
        ids = [str(q["id"]) for q in out]
        self.assertIn("2(1)", ids)
        self.assertIn("2(2)", ids)

    def test_daoxue3_2_same_wrong(self):
        q = normalize_question(
            {
                "id": "3(2)",
                "expr": "②字母取____",
                "student_answer": "相同",
                "status": "正确",
                "reason": "完全正确。",
            }
        )
        self.assertEqual(q["status"], "错误")
        self.assertEqual(q["total_score"], 0)
        self.assertEqual(q["reason"], FRACTION_LESSON_FIXED_CORRECTIONS["3(2)"])

    def test_ensure_missing_1_1(self):
        from math_correct import ensure_daoxue_canonical_slots

        out = ensure_daoxue_canonical_slots(
            [
                {
                    "id": "3(1)",
                    "expr": "确定最简公分母：①系数____",
                    "student_answer": "最小公倍数",
                },
                {"id": "易错点睛", "expr": "易错点睛", "student_answer": ""},
            ]
        )
        ids = [str(q["id"]) for q in out]
        self.assertIn("1(1)", ids)
        self.assertIn("2(1)", ids)
        self.assertEqual(ids.index("1(1)"), 0)


    def test_daoxue2_split_and_grade(self):
        from math_correct import _enrich_daoxue_combined_answers, normalize_math_result

        data = normalize_math_result(
            {
                "questions": [
                    {
                        "id": "2(1)",
                        "expr": "若分子和分母中至少有一个是多项式，则先____，再____",
                        "student_answer": "因式分解,约分",
                        "status": "过程不规范",
                        "reason": "部分正确",
                    },
                    {
                        "id": "2(2)",
                        "expr": "若分子和分母中至少有一个是多项式，则先____，再____",
                        "student_answer": "",
                        "status": "未作答",
                    },
                    {
                        "id": "3(1)",
                        "expr": "确定最简公分母：①系数____",
                        "student_answer": "最小公倍数",
                    },
                ],
                "overall_result": "部分正确",
            }
        )
        by_id = {str(q["id"]): q for q in data["questions"]}
        self.assertEqual(by_id["2(1)"]["student_answer"], "因式分解")
        self.assertEqual(by_id["2(2)"]["student_answer"], "约分")
        self.assertEqual(by_id["2(1)"]["status"], "正确")
        self.assertEqual(by_id["2(2)"]["status"], "正确")
        self.assertEqual(by_id["2(1)"]["total_score"], 10)
        self.assertEqual(by_id["2(2)"]["total_score"], 10)

    def test_daoxue2_wrong_single(self):
        q = normalize_question(
            {
                "id": "2(2)",
                "expr": "若分子和分母中至少有一个是多项式，则先____，再____",
                "student_answer": "通分",
                "status": "正确",
            }
        )
        self.assertEqual(q["status"], "错误")
        self.assertEqual(q["total_score"], 0)


class TestEasyErrorBank(unittest.TestCase):
    def test_load_harkwork_117(self):
        from core.easy_error_bank import load_bank_entries

        entries = load_bank_entries()
        ids = {e.worksheet_id for e in entries}
        self.assertIn("harkwork_117", ids)

    def test_bank_applies_fixed_correction_for_3_2(self):
        from core.easy_error_bank import BankEntry, BankMatchResult, BankQuestion, apply_bank_to_grading_result

        entry = BankEntry(
            worksheet_id="test",
            topic="fraction",
            keywords=["约分", "字母"],
            questions=[
                BankQuestion(
                    id="3(2)",
                    lesson_label="3(2)",
                    expected_answer="所有字母",
                    common_wrong=["相同"],
                )
            ],
            fixed_corrections={"3(2)": "[填空错误]学生填写「相同」，标准答案为「所有字母」"},
        )
        match = BankMatchResult(entry=entry, distance=5, matched_image="t.jpg", confidence="high")
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "3(2)",
                        "expr": "②字母取____",
                        "student_answer": "相同",
                        "status": "正确",
                        "total_score": 10,
                    }
                ],
                "overall_result": "全部正确",
            },
            match,
        )
        q = data["questions"][0]
        self.assertEqual(q["status"], "错误")
        self.assertEqual(q["total_score"], 0)
        self.assertEqual(data["reference_worksheet_id"], "test")

    def test_bank_accepts_equivalent_simplified_5_2(self):
        from core.easy_error_bank import BankEntry, BankMatchResult, BankQuestion, apply_bank_to_grading_result

        entry = BankEntry(
            worksheet_id="test",
            topic="fraction",
            keywords=["约分", "x-1"],
            questions=[
                BankQuestion(
                    id="5(2)",
                    lesson_label="5(2)",
                    expected_answer="1/(x+1)",
                    question_type="fill_blank",
                )
            ],
        )
        match = BankMatchResult(entry=entry, distance=5, matched_image="t.jpg", confidence="high")
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "5(2)",
                        "expr": "(x-1)/(x^2-1)",
                        "student_answer": "1/(x+1)",
                        "status": "错误",
                        "total_score": 0,
                    }
                ],
                "overall_result": "全部错误",
            },
            match,
        )
        q = data["questions"][0]
        self.assertEqual(q["status"], "正确")
        self.assertEqual(q["total_score"], 10)


class TestBankGradingAccuracy(unittest.TestCase):
    def test_comparison_symbol_is_handwritten(self):
        from math_correct import has_effective_handwritten_content

        self.assertTrue(has_effective_handwritten_content("", "<", "a<0 时比较"))
        self.assertTrue(has_effective_handwritten_content("", ">", "abc 符号"))

    def test_bank_marks_wrong_when_not_matching(self):
        from core.easy_error_bank import BankEntry, BankMatchResult, BankQuestion, apply_bank_to_grading_result

        entry = BankEntry(
            worksheet_id="courselearn_21",
            topic="generic",
            keywords=["有理数"],
            questions=[
                BankQuestion(id="4", expected_answer="0,1", question_type="fill_blank"),
                BankQuestion(id="12(1)", expected_answer="<", question_type="fill_blank"),
            ],
        )
        match = BankMatchResult(entry=entry, distance=0, matched_image="t.jpg", confidence="high")
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "4",
                        "student_answer": "1,1",
                        "status": "正确",
                        "total_score": 10,
                    },
                    {
                        "id": "12(1)",
                        "student_answer": "<",
                        "status": "未作答",
                        "total_score": 0,
                    },
                ],
            },
            match,
        )
        by_id = {q["id"]: q for q in data["questions"]}
        self.assertEqual(by_id["4"]["status"], "错误")
        self.assertEqual(by_id["4"]["total_score"], 0)
        self.assertEqual(by_id["12(1)"]["status"], "正确")
        self.assertEqual(by_id["12(1)"]["total_score"], 10)

    def test_bank_marks_harkwork_wrong_final(self):
        from core.easy_error_bank import BankEntry, BankMatchResult, BankQuestion, apply_bank_to_grading_result

        entry = BankEntry(
            worksheet_id="harkwork_127",
            topic="fraction",
            keywords=["分式"],
            questions=[
                BankQuestion(id="7", expected_answer="18", question_type="calculation"),
            ],
        )
        match = BankMatchResult(entry=entry, distance=0, matched_image="t.jpg", confidence="high")
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "7",
                        "expr": "已知 1/x+1/y=3",
                        "student_answer": "12",
                        "status": "正确",
                        "total_score": 10,
                    },
                ],
            },
            match,
        )
        q = data["questions"][0]
        self.assertEqual(q["status"], "错误")
        self.assertEqual(q["total_score"], 0)


class TestEasyErrorBankMatching(unittest.TestCase):
    def test_no_single_entry_fallback(self):
        from core.easy_error_bank import load_bank_entries, match_reference_worksheet
        from pathlib import Path
        import tempfile

        entries = load_bank_entries()
        self.assertGreaterEqual(len(entries), 1)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            try:
                from PIL import Image
                Image.new("RGB", (64, 64), color=(255, 0, 0)).save(tmp.name)
            except ImportError:
                self.skipTest("Pillow 未安装")
            self.assertIsNone(match_reference_worksheet(tmp.name))

    def test_geometry_grading_skips_fraction_bank(self):
        from core.easy_error_bank import BankEntry, BankMatchResult, apply_bank_to_grading_result

        entry = BankEntry(
            worksheet_id="harkwork_117",
            title="约分和通分",
            topic="fraction",
            keywords=["约分", "通分"],
            questions=[],
        )
        match = BankMatchResult(entry=entry, distance=5, matched_image="t.jpg", confidence="high")
        data = apply_bank_to_grading_result(
            {
                "questions": [
                    {
                        "id": "1",
                        "expr": "一艘船在A处看见灯塔M在北偏东60°方向",
                        "student_answer": "50√3",
                        "status": "正确",
                    }
                ],
            },
            match,
        )
        self.assertTrue(data.get("reference_worksheet_skipped"))


class TestDaoxue2AndQ8Equivalence(unittest.TestCase):
    def test_daoxue2_duplicate_second_slot_fixed(self):
        from math_correct import _fix_daoxue2_second_slot, normalize_math_result

        data = normalize_math_result(
            {
                "questions": [
                    {
                        "id": "2(1)",
                        "expr": "若分子和分母中至少有一个是多项式，则先____，再____",
                        "student_answer": "分解因式",
                        "question_type": "concept_fill",
                    },
                    {
                        "id": "2(2)",
                        "expr": "若分子和分母中至少有一个是多项式，则先____，再____",
                        "student_answer": "分解因式",
                        "question_type": "concept_fill",
                        "status": "错误",
                        "reason": "【概念错误】多项式约分须再「约分」。",
                    },
                ],
                "overall_result": "部分正确",
            }
        )
        by_id = {str(q["id"]): q for q in data["questions"]}
        self.assertEqual(by_id["2(2)"]["student_answer"], "约分")
        self.assertEqual(by_id["2(2)"]["status"], "正确")
        self.assertEqual(by_id["2(2)"]["total_score"], 10)

    def test_q8_lcd_factored_equivalent(self):
        from math_correct import algebraic_expressions_equivalent, apply_answer_only_grading

        self.assertTrue(
            algebraic_expressions_equivalent("a(a+b)(a-b)", "a(a^2-b^2)")
        )
        self.assertTrue(
            algebraic_expressions_equivalent("a(a-b)(a+b)", "a(a^2-b^2)")
        )
        q = apply_answer_only_grading(
            {
                "id": "8",
                "expr": "求 1/(a^2-ab) 与 1/(a^2+ab) 的最简公分母",
                "student_answer": "a(a+b)(a-b)",
                "expected_answer": "a(a^2-b^2)",
                "status": "错误",
                "total_score": 0,
            },
            "fill_blank",
        )
        self.assertEqual(q["status"], "正确")
        self.assertEqual(q["total_score"], 10)


if __name__ == "__main__":
    unittest.main()
