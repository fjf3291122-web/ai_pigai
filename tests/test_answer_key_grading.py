"""参考答案传入批改上下文（英语作文仍支持；数学/语文已切换为 xueke_ch_math 逻辑，不含参考答案后缀）。"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from english_essay import _teacher_context_suffix_english


class AnswerKeyGradingTests(unittest.TestCase):
    def test_english_suffix_includes_answer_key(self):
        s = _teacher_context_suffix_english("", "", "", answer_key="范文要点：环保")
        self.assertIn("参考答案", s)
        self.assertIn("环保", s)


if __name__ == "__main__":
    unittest.main()
