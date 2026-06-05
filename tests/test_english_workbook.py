"""英语练习册批改：正确题须满分，避免规范分误扣。"""
from english_workbook import normalize_workbook_result


def test_correct_status_always_full_marks():
    raw = {
        "questions": [
            {
                "id": 1,
                "expr": "名词 标志",
                "student_answer": "sign",
                "status": "正确",
                "process_score": 6,
                "result_score": 3,
                "structure_score": 0,
                "total_score": 9,
            }
        ]
    }
    out = normalize_workbook_result(raw)
    q = out["questions"][0]
    assert q["status"] == "正确"
    assert q["structure_score"] == 1.0
    assert q["total_score"] == 10.0


def test_sentence_completion_partial_only_how_is_wrong():
    raw = {
        "questions": [
            {
                "id": "8-1",
                "expr": "句式: 你感觉她的音乐怎么样？ → ___ do you ___ ___ her music?",
                "expected_answer": "How do you feel about her music?",
                "student_answer": "How",
                "student_work": "",
                "status": "正确",
            }
        ]
    }
    out = normalize_workbook_result(raw)
    q = out["questions"][0]
    assert q["status"] == "错误"
    assert q["total_score"] < 10
    head = q["reason"].split("完整句式")[0]
    assert "2 空未填" in head
    assert "feel" in head and "about" in head
    assert "do you" not in head.lower()
    assert "三个" not in head


def test_required_fill_tokens_excludes_printed_do_you():
    from english_workbook import _required_fill_tokens

    req = _required_fill_tokens(
        "句式 → ___ do you ___ ___ her music?",
        "How do you feel about her music?",
    )
    assert req == ["how", "feel", "about"]


def test_phonetic_thing_thank_theta_correct():
    raw = {
        "questions": [
            {
                "id": 1,
                "expr": "音标: thing, thank 画线 th",
                "expected_answer": "/θ/",
                "student_answer": "/θ/",
                "status": "错误",
                "reason": "误写成 /ŋ/",
            }
        ]
    }
    out = normalize_workbook_result(raw)
    q = out["questions"][0]
    assert q["status"] == "正确"
    assert q["total_score"] == 10.0


def test_phonetic_model_ng_misread_on_th_question():
    """模型把 th 题误录为 /ŋ/ 时，按教材纠正为 /θ/ 正确。"""
    raw = {
        "questions": [
            {
                "id": 1,
                "expr": "写出 thing, thank 画线部分音标",
                "expected_answer": "/θ/",
                "student_answer": "/ŋ/",
                "status": "错误",
                "reason": "thing 词尾 ng 发 /ŋ/",
            }
        ]
    }
    out = normalize_workbook_result(raw)
    q = out["questions"][0]
    assert q["status"] == "正确"
    assert "th" in q["reason"] or "/θ/" in q["reason"]


def test_dialogue_option_letter_only_is_correct():
    raw = {
        "questions": [
            {
                "id": 1,
                "expr": "补全对话 空1 选句",
                "expected_answer": "C. Happy birthday!",
                "student_answer": "C",
                "status": "错误",
                "reason": "还有空未填 happy birthday",
            }
        ]
    }
    out = normalize_workbook_result(raw)
    q = out["questions"][0]
    assert q["status"] == "正确"
    assert q["total_score"] == 10.0


def test_single_word_birthday_fill_ok():
    raw = {
        "questions": [
            {
                "id": 1,
                "expr": "对话填空 When is her ___?",
                "expected_answer": "When is her birthday?",
                "student_answer": "birthday",
                "status": "错误",
                "reason": "缺少 When is",
            }
        ]
    }
    out = normalize_workbook_result(raw)
    q = out["questions"][0]
    assert q["status"] == "正确"


def test_sentence_completion_full_answer_stays_correct():
    raw = {
        "questions": [
            {
                "id": 21,
                "expr": "句式: 你感觉她的音乐怎么样？ → ___ do you ___ ___ her music?",
                "expected_answer": "How do you feel about her music?",
                "student_answer": "How feel about",
                "status": "正确",
            }
        ]
    }
    out = normalize_workbook_result(raw)
    q = out["questions"][0]
    assert q["status"] == "正确"
    assert q["total_score"] == 10.0
