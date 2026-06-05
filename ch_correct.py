"""语文作业批改：视觉识别 + ch_easy_error_pic 题图库复核。"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
from pathlib import Path

from math_correct import extract_json_safe, get_mime_type

logger = logging.getLogger(__name__)

CH_PROMPT = """
你是资深初中语文阅卷教师，负责批改「绩优学案 语文 八年级下册」类作业（文言文、现代文阅读、语言运用等）。

【识别要求】
1. 必须先完整找出图片中所有可辨认题号（含 1、2(1)、5(2) 等），逐题输出，禁止遗漏。
2. **大字/印刷体**为题号、题干、选项；**小字/手写**为横线填空、简答、翻译。**student_answer / student_work 只填手写内容**，禁止把印刷题干抄进学生答案。
2a. **释义填空**（如「而意常不足（足）」）：只填括号内或横线上的**词义**（如「充足」「足够」），勿抄题干里的「不足」「而意常不足」等印刷字。
3. 划改、涂改、叉号划掉的内容视为作废，只保留最终有效手写。
4. 选择题：识别括号内或选项旁的手写 A/B/C/D。
5. 文言文翻译题：允许语序、虚词表述略有差异，但核心义、关键词须准确。
6. 简答题：要点齐全即可，不必与参考答案字字相同。
7. 仅当答题区完全空白时才判【未作答】。

【评分权重，满分 10 分】
- process_score 理解/过程分 6 分
- result_score 要点/结果分 3 分
- structure_score 书写规范 1 分
- 【正确】9-10 分；【过程不规范】7-9 分（要点基本对、表述欠完整）；【错误】0-6 分；【未作答】0 分

【reason 书写规范】
用面向学生的中文短句说明对错，禁止出现「模型/AI/OCR」等字样；字段内容里不要使用英文双引号 `"`，以免破坏 JSON。

【输出要求】
仅输出标准 JSON，禁止 Markdown 代码块，禁止在 JSON 外包裹 ```json。

{
  "detected_bank_id": "题图库 worksheet_id 或 none（见题图库版面识别专节）",
  "overall_result": "全部正确/部分正确/全部错误/未作答",
  "questions": [
    {
      "id": "5",
      "question_type": "choice/fill_blank/concept_fill/translation/short_answer",
      "expr": "题干摘要（印刷体）",
      "student_work": "学生手写过程或填空，无则空字符串",
      "student_answer": "学生最终答案",
      "expected_answer": "标准答案（若已知）",
      "status": "正确/过程不规范/错误/未作答",
      "process_score": 0,
      "result_score": 0,
      "structure_score": 0,
      "total_score": 0,
      "reason": "简要说明"
    }
  ],
  "personal_comment": "约 80～120 字总评：对错分布、文言文/阅读/表达薄弱点、一条巩固建议",
  "weak_points": ["知识点1", "知识点2"]
}
"""


def parse_ch_json_from_llm(text: str) -> dict:
    from math_correct import _attach_detected_bank_id, _salvage_truncated_math_json

    raw = extract_json_safe(text)
    candidates: list[str] = [raw]
    relaxed = _relax_json_commas(raw)
    if relaxed != raw:
        candidates.append(relaxed)
    repaired = _repair_json_inner_quotes(raw)
    if repaired not in candidates:
        candidates.append(repaired)
    repaired_relaxed = _repair_json_inner_quotes(relaxed)
    if repaired_relaxed not in candidates:
        candidates.append(repaired_relaxed)

    last_err: json.JSONDecodeError | None = None
    for candidate in candidates:
        try:
            data = json.loads(candidate)
            if candidate != raw:
                logger.warning("语文批改 JSON 经修复后解析成功")
            return _attach_detected_bank_id(data, raw)
        except json.JSONDecodeError as err:
            last_err = err

    salvaged = _salvage_truncated_math_json(raw)
    if salvaged:
        logger.warning(
            "语文批改 JSON 解析失败后 salvage 恢复 %d 道题：%s",
            len(salvaged.get("questions") or []),
            last_err,
        )
        return _attach_detected_bank_id(salvaged, raw)

    if last_err:
        raise last_err
    raise ValueError("无法解析 JSON")


def _relax_json_commas(raw: str) -> str:
    """去掉 } / ] 前的尾随逗号。"""
    return re.sub(r",(\s*[}\]])", r"\1", raw)


def _repair_json_inner_quotes(raw: str) -> str:
    """转义 JSON 字符串值内部未转义的英文双引号（模型常见错误）。"""
    out: list[str] = []
    i = 0
    n = len(raw)
    in_string = False
    escape = False
    value_string = False

    while i < n:
        c = raw[i]
        if not in_string:
            out.append(c)
            if c == '"':
                in_string = True
                escape = False
                j = len(out) - 2
                while j >= 0 and out[j] in " \t\n\r":
                    j -= 1
                value_string = j >= 0 and out[j] == ":"
            i += 1
            continue

        if escape:
            out.append(c)
            escape = False
        elif c == "\\":
            out.append(c)
            escape = True
        elif c == '"':
            rest = raw[i + 1 :].lstrip()
            if not value_string or (rest and rest[0] in ",}]"):
                out.append(c)
                in_string = False
                value_string = False
            else:
                out.append('\\"')
        else:
            out.append(c)
        i += 1
    return "".join(out)


def _clamp_score(value, min_value=0, max_value=10) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0
    return max(min_value, min(max_value, value))


def normalize_ch_question(q: dict) -> dict:
    q = dict(q or {})
    status = str(q.get("status") or "未作答").strip()
    if status not in ("正确", "过程不规范", "错误", "未作答"):
        status = "未作答"
    q["status"] = status

    ps = _clamp_score(q.get("process_score", 0))
    rs = _clamp_score(q.get("result_score", 0))
    ss = _clamp_score(q.get("structure_score", 0))
    ts = q.get("total_score")
    if ts is None or ts == "":
        ts = ps + rs + ss
    ts = _clamp_score(ts)
    if status == "正确" and ts < 9:
        ts = max(ts, 9.0)
    elif status == "过程不规范" and ts < 7:
        ts = max(ts, 7.0)
    elif status == "错误" and ts > 6:
        ts = min(ts, 6.0)
    elif status == "未作答":
        ps = rs = ss = ts = 0.0

    q["process_score"] = round(ps, 1)
    q["result_score"] = round(rs, 1)
    q["structure_score"] = round(ss, 1)
    q["total_score"] = round(ts, 1)
    return q


def normalize_ch_result(data: dict, *, bank_worksheet_id: str = "") -> dict:
    if not data:
        return data
    questions = [normalize_ch_question(q) for q in (data.get("questions") or [])]
    data = dict(data)
    data["questions"] = questions
    if bank_worksheet_id:
        data["detected_bank_id"] = bank_worksheet_id

    statuses = [q.get("status") for q in questions]
    if not questions or all(s == "未作答" for s in statuses):
        data["overall_result"] = "未作答"
    elif all(s == "正确" for s in statuses):
        data["overall_result"] = "全部正确"
    elif all(s in ("错误", "未作答") for s in statuses):
        data["overall_result"] = "全部错误"
    else:
        data["overall_result"] = "部分正确"
    return data


def _teacher_context_suffix(grade_level: str, teacher_note: str) -> str:
    g = (grade_level or "").strip()
    n = (teacher_note or "").strip()
    if not g and not n:
        return ""
    parts = ["\n\n【任课教师补充说明】"]
    if g:
        parts.append(f"学生年级：{g}。请按该学段把握判分尺度。")
    if n:
        parts.append(f"老师备注：{n}")
    return "\n".join(parts)


def _vision_max_tokens() -> int:
    try:
        return max(8192, min(65536, int(os.getenv("MOONSHOT_MAX_TOKENS", "32768"))))
    except ValueError:
        return 32768


def _grade_single_image(image_path: str, *, grade_level: str = "", teacher_note: str = "") -> dict | None:
    from core.llm_client import call_vision_chat, resolve_llm_provider

    if resolve_llm_provider() == "dashscope":
        try:
            import dashscope  # noqa: F401
        except ImportError:
            logging.error("dashscope 未安装")
            return None

    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    image_uri = f"data:{get_mime_type(image_path)};base64,{b64}"

    ref_suffix = ""
    catalog_suffix = ""
    try:
        from core.ch_easy_error_bank import (
            apply_bank_to_grading_result,
            build_bank_catalog_prompt,
            build_reference_prompt_suffix,
            match_reference_worksheet,
            resolve_bank_match,
        )

        catalog_suffix = build_bank_catalog_prompt()
        pre_match = match_reference_worksheet(image_path)
        if pre_match:
            ref_suffix = build_reference_prompt_suffix(pre_match.entry)
    except Exception as bank_exc:
        logging.debug("语文题图库跳过：%s", bank_exc)
        apply_bank_to_grading_result = None  # type: ignore
        resolve_bank_match = None  # type: ignore

    suffix = catalog_suffix + ref_suffix + _teacher_context_suffix(grade_level, teacher_note)
    messages = [{"role": "user", "content": [{"image": image_uri}, {"text": CH_PROMPT + suffix}]}]
    max_tok = _vision_max_tokens()

    raw = call_vision_chat(messages, timeout=180, max_tokens=max_tok, temperature=0.05, top_p=0.3)
    if not raw:
        return None

    parse_err: Exception | None = None
    for attempt in range(2):
        try:
            parsed = parse_ch_json_from_llm(raw)
            bank_match = None
            if resolve_bank_match:
                bank_match = resolve_bank_match(image_path, parsed)
            bank_wid = ""
            if bank_match:
                bank_wid = bank_match.entry.worksheet_id
                parsed["detected_bank_id"] = bank_wid
            if bank_match and apply_bank_to_grading_result:
                parsed = apply_bank_to_grading_result(parsed, bank_match)
            parsed = normalize_ch_result(parsed, bank_worksheet_id=bank_wid)
            return parsed
        except Exception as err:
            parse_err = err
            if attempt == 0:
                logging.warning("语文批改 JSON 解析失败，重试：%s", err)
                raw = call_vision_chat(messages, timeout=180, max_tokens=max_tok, temperature=0.05, top_p=0.3)
                if not raw:
                    break
                continue
            logging.error("语文结果规范化失败：%s", parse_err, exc_info=True)

    try:
        from core.llm_client import _set_llm_error

        preview = (raw or "")[:160].replace("\n", " ")
        _set_llm_error(f"模型返回格式无法解析：{parse_err}。原始片段：{preview}…")
    except ImportError:
        pass
    return None


def merge_ch_page_results(pages: list[dict]) -> dict:
    if not pages:
        return {}
    if len(pages) == 1:
        return pages[0]

    merged_qs: list[dict] = []
    comments: list[str] = []
    weak: list[str] = []
    refs: list[str] = []
    for i, p in enumerate(pages):
        merged_qs.extend(p.get("questions") or [])
        c = str(p.get("personal_comment") or "").strip()
        if c:
            comments.append(f"第{i + 1}页：{c}")
        for w in p.get("weak_points") or []:
            if w and w not in weak:
                weak.append(str(w))
        rid = str(p.get("reference_worksheet_id") or "").strip()
        if rid and rid not in refs:
            refs.append(rid)

    statuses = [q.get("status") for q in merged_qs]
    if not merged_qs or all(s == "未作答" for s in statuses):
        overall = "未作答"
    elif all(s == "正确" for s in statuses):
        overall = "全部正确"
    elif all(s in ("错误", "未作答") for s in statuses):
        overall = "全部错误"
    else:
        overall = "部分正确"

    return {
        "overall_result": overall,
        "questions": merged_qs,
        "personal_comment": "\n".join(comments) if comments else pages[-1].get("personal_comment", ""),
        "weak_points": weak,
        "reference_worksheet_id": refs[0] if len(refs) == 1 else ",".join(refs),
        "pdf_page_count": len(pages),
    }


def call_ai_chinese(
    file_path: str,
    *,
    grade_level: str = "",
    teacher_note: str = "",
) -> dict | None:
    path = Path(file_path)
    if not path.is_file():
        return None

    if path.suffix.lower() == ".pdf":
        try:
            from core.pdf_utils import pdf_to_images

            images = pdf_to_images(path)
        except Exception as exc:
            logging.error("PDF 转图片失败：%s", exc)
            return None
        page_results: list[dict] = []
        for img in images:
            one = _grade_single_image(str(img), grade_level=grade_level, teacher_note=teacher_note)
            if one and one.get("questions"):
                page_results.append(one)
        if not page_results:
            return None
        return merge_ch_page_results(page_results)

    return _grade_single_image(str(path), grade_level=grade_level, teacher_note=teacher_note)
