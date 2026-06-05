"""语文批改 JSON 解析容错。"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ch_correct import parse_ch_json_from_llm


class ChJsonParseTests(unittest.TestCase):
    def test_parse_with_markdown_fence(self):
        text = """```json
{
  "detected_bank_id": "page_42",
  "overall_result": "部分正确",
  "questions": [
    {"id": "7", "student_answer": "D", "status": "错误", "total_score": 0}
  ],
  "personal_comment": "测试",
  "weak_points": []
}
```"""
        data = parse_ch_json_from_llm(text)
        self.assertEqual(data["detected_bank_id"], "page_42")
        self.assertEqual(len(data["questions"]), 1)

    def test_parse_with_inner_quotes_in_reason(self):
        text = """
{
  "detected_bank_id": "page_42",
  "overall_result": "部分正确",
  "questions": [
    {
      "id": "5",
      "question_type": "fill_blank",
      "expr": "选文②～⑥段从候鸟迁徙的原因",
      "student_answer": "路线、过程、困难",
      "status": "过程不规范",
      "process_score": 4,
      "result_score": 2,
      "structure_score": 1,
      "total_score": 7,
      "reason": "将"35°以内"误记为"以外"导致填空不完整"
    }
  ],
  "personal_comment": "测试",
  "weak_points": []
}
"""
        data = parse_ch_json_from_llm(text)
        self.assertEqual(data["questions"][0]["id"], "5")
        self.assertIn("35", data["questions"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
