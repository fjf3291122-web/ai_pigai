"""网页端批改适配层：数学 / 语文 / 英语练习册。"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

try:
    from math_correct import call_ai_math
except ImportError:
    call_ai_math = None

try:
    from ch_correct import call_ai_chinese
except ImportError:
    call_ai_chinese = None


def _llm_error_detail() -> str:
    try:
        from core.llm_client import get_last_llm_error

        return get_last_llm_error() or ""
    except ImportError:
        return ""


def _empty_questions_error(data: dict | None, *, pdf_hint: bool = False) -> dict:
    detail = _llm_error_detail()
    if not detail and isinstance(data, dict) and not data.get("questions"):
        detail = (
            "模型未识别到有效题目，请检查图片/PDF 是否清晰、完整，或稍后重试。"
            if pdf_hint
            else "模型未识别到有效题目，请检查图片是否清晰、完整，或稍后重试。"
        )
    comments = detail or "批改失败，请检查图片清晰度、网络或 API 配置后重试。"
    return {
        "error": True,
        "score": "—",
        "comments": comments,
        "weak_points": [],
        "questions": [],
        "details": [],
    }


def _finalize_subject_result(data: dict) -> dict:
    questions = data.get("questions") or []
    try:
        avg_score = round(sum(float(q.get("total_score", 0) or 0) for q in questions) / len(questions), 1) if questions else 0
        score_pct = round(avg_score * 10)
    except (TypeError, ValueError):
        avg_score = 0
        score_pct = 0

    data["error"] = False
    data["score"] = f"{avg_score}/10"
    data["score_pct"] = max(0, min(100, score_pct))
    data["process_score_avg"] = max(0, min(100, score_pct))
    data["comments"] = data.get("personal_comment", "")
    data.setdefault("weak_points", [])
    data.setdefault("details", [])
    return data


def math_process(
    image_path: str,
    *,
    grade_level: str = "",
    teacher_note: str = "",
    **_: object,
) -> dict:
    if not image_path:
        return {
            "error": True,
            "score": "—",
            "comments": "未收到图片路径",
            "weak_points": [],
            "questions": [],
            "details": [],
        }
    if call_ai_math is None:
        return {
            "error": True,
            "score": "—",
            "comments": "数学批改模块加载失败，请检查 math_correct.py 是否存在。",
            "weak_points": [],
            "questions": [],
            "details": [],
        }

    try:
        data = call_ai_math(image_path, grade_level=grade_level, teacher_note=teacher_note)
        if data and data.get("questions"):
            try:
                from math_correct import normalize_math_result

                data = normalize_math_result(data)
            except Exception:
                logger.exception("normalize_math_result failed")
    except Exception as e:
        logger.exception("math_process failed")
        return {
            "error": True,
            "score": "—",
            "comments": f"批改过程异常：{e}。请查看服务端日志或联系管理员。",
            "weak_points": [],
            "questions": [],
            "details": [],
        }

    if not data or not (data.get("questions") if isinstance(data, dict) else False):
        return _empty_questions_error(data if isinstance(data, dict) else None)

    return _finalize_subject_result(data)


def chinese_process(
    image_path: str,
    *,
    grade_level: str = "",
    teacher_note: str = "",
    **_: object,
) -> dict:
    if not image_path:
        return {
            "error": True,
            "score": "—",
            "comments": "未收到文件路径",
            "weak_points": [],
            "questions": [],
            "details": [],
        }
    if call_ai_chinese is None:
        return {
            "error": True,
            "score": "—",
            "comments": "语文批改模块加载失败，请检查 ch_correct.py 是否存在。",
            "weak_points": [],
            "questions": [],
            "details": [],
        }

    try:
        data = call_ai_chinese(image_path, grade_level=grade_level, teacher_note=teacher_note)
        if data and data.get("questions"):
            try:
                from ch_correct import normalize_ch_result

                data = normalize_ch_result(data, bank_worksheet_id=str(data.get("detected_bank_id") or ""))
            except Exception:
                logger.exception("normalize_ch_result failed")
    except Exception as e:
        logger.exception("chinese_process failed")
        return {
            "error": True,
            "score": "—",
            "comments": f"批改过程异常：{e}。请查看服务端日志或联系管理员。",
            "weak_points": [],
            "questions": [],
            "details": [],
        }

    if not data or not (data.get("questions") if isinstance(data, dict) else False):
        return _empty_questions_error(data if isinstance(data, dict) else None, pdf_hint=True)

    return _finalize_subject_result(data)


def english_workbook_process(
    image_path: str,
    *,
    grade_level: str = "",
    teacher_note: str = "",
    **_: object,
) -> dict:
    if not image_path:
        return {
            "error": True,
            "score": "—",
            "comments": "未收到图片路径",
            "weak_points": [],
            "questions": [],
            "details": [],
            "english_mode": "workbook",
        }
    try:
        from english_workbook import process_image as workbook_process
    except ImportError:
        return {
            "error": True,
            "score": "—",
            "comments": "英语练习册批改模块加载失败，请检查 english_workbook.py 是否存在。",
            "weak_points": [],
            "questions": [],
            "details": [],
            "english_mode": "workbook",
        }
    try:
        return workbook_process(image_path, grade_level=grade_level, teacher_note=teacher_note)
    except Exception as e:
        logger.exception("english_workbook_process failed")
        return {
            "error": True,
            "score": "—",
            "comments": f"批改过程异常：{e}。请查看服务端日志或联系管理员。",
            "weak_points": [],
            "questions": [],
            "details": [],
            "english_mode": "workbook",
        }
