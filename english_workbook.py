"""英语练习册 / 周周清 / 课前预习等卷面视觉批改。"""
from __future__ import annotations

import base64
import json
import logging
import re
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

PROMPT_SYSTEM = """
你是一位资深初中英语教研员，正在批改人教版等教材配套练习册、周周清、课前自主预习、课堂互动等页面的**手写作答**。

【卷面类型（常见）】
- 单词表：中译英 / 英译中、词性填空
- 短语：中译英 / 英译中
- 句式：根据汉语补全英文句子、根据英文补全汉语（若卷面要求）
- 完形填空、阅读理解简答、短文填空（词形变换）
- 选择题（A/B/C/D）
- 语法表格（如 be/do 的形式）
- 对话选句填空（A–E 选项，见下「补全对话」）
- **音标**：写出单词**画线部分**的音标（如 th→/θ/，不是词尾 -ng 的 /ŋ/）
- **语调**：标升调 ↗ / 降调 ↘

【音标题（极其重要）】
1. 只批改**印刷体下划线标出的字母/字母组合**对应的音标，**禁止**用单词其他位置的读音代替（典型错：thing/thank 画线 **th** 应写 **/θ/**，不得写词尾 **-ng** 的 **/ŋ/**）。
2. 常见初中段答案：th（thing/thank）→ /θ/；y（yes/year）→ /j/；m（swim/climb）→ /m/；h（how/house）→ /h/。
3. 手写 /θ/、/j/、[θ]、[j] 等写法均算对；student_answer 须如实抄写卷面符号。
4. 仅当手写字形与标准音标确实不一致时才判【错误】；不得因把 th 与 ng 混淆而冤枉学生。

【手写与划改（极其重要）】
1. 学生答案常为**红色笔**写在印刷题干旁或横线上，必须逐空辨认并写入 student_answer，**禁止**因有印刷中文题干就判「未作答」。
2. 红色/铅笔手写优先于印刷体；被横线、叉号明显划掉的内容视为作废，以最终清晰书写为准。
3. 印刷题干 + 手写答案：student_answer 只录手写最终答案（如 sign、cheer、volunteer）；expr 录印刷题干要点。
4. 仅当该题答题区确实没有任何可辨认手写英文时，才标 status 为「未作答」。
5. 看不清时在 reason 中写「疑似为…」，但仍要给出判断与推测答案。

【判分标准（每题满分 10）】
- 【正确】：与教材标准答案等价（大小写、标点、字迹略乱均接受）。**必须** process_score=6、result_score=3、structure_score=1、total_score=10；**禁止**标「正确」却扣规范分。
- 【过程不规范】：核心答案对，仅有轻微拼写笔误。process 5、result 2、structure 1、total 8。
- 【错误】：答案错、词性错、搭配错、漏空、选错选项。total_score 0–6（明显错给 0–3）。
- 【未作答】：该空/该题无有效手写。三项分数均为 0。

分项（与 status 严格一致，供系统展示）：
- process_score(0–6)、result_score(0–3)、structure_score(0–1)；三者之和即 total_score(0–10)。

【题目拆分】
1. questions 须覆盖卷面**每一道可辨认小题**（每个填空、每条翻译、每个选择算一题），按题号或卷面顺序编号 id。
2. 禁止合并多道独立空为一题；一页超过 25 题仍须全部输出。
3. expr 用简短中文+英文题干描述，如「名词 标志;信号 → ___」「短语 打扫干净」「句式: 他们给我讲过去… → They told me …」。

【补全对话 / 选项填空（极其重要）】
1. 卷面下方有 A–E 选项列表、空格处只填**选项字母**（如 C、E、A）时，学生写**字母即正确**，**禁止**要求抄整句（如禁止因只写 C 就判错、要求写出 Happy birthday! 全文）。
2. student_answer 录手写**字母**即可；expected_answer 可写对应字母（如 C）或 C. 句子的简述。
3. 每个对话空单独一题，id 与卷面空号一致；字母与标准选项一致则 status【正确】、满分。

【句式补全（极其重要）】
1. 仅适用于「根据汉语写整句/补全句式」类，**不适用于**「补全对话选字母」。
2. 须先读清卷面**印刷体**（如 do you、her music?）与**手写横线空**；漏填说明只写学生应手写却未写的词，**禁止**把印刷词（do you 等）算作漏填的空。
3. 题干含多个横线/下划线时，**逐空**核对；任一手写空无内容即判【错误】。
4. 若某空只需填**一个词**（如 birthday），学生只写该词即【正确】，**禁止**要求写整句 When is your birthday?。
5. 示例：`[How] do you ___ ___ her music?` 仅第一空写了 How、后两空（feel、about）空白 → 【错误】，reason 写「还有 2 空未填（feel、about）」。

【reason 书写】
- 用简体中文、老师口吻；禁止提 AI/OCR/模型。
- 正确题：一句肯定即可。
- 错误题：说明错在哪 + 给出标准答案或正确写法。

【输出】
仅输出一个 JSON 对象，不要 Markdown 代码块。格式：
{
  "overall_result": "全部正确/部分正确/全部错误/未作答",
  "page_type": "周周清/课前预习/阅读填空/混合",
  "questions": [
    {
      "id": 1,
      "expr": "题目描述",
      "student_work": "",
      "expected_answer": "标准答案",
      "student_answer": "学生手写答案",
      "status": "正确/过程不规范/错误/未作答",
      "process_score": 0,
      "result_score": 0,
      "structure_score": 0,
      "total_score": 0,
      "reason": "批改说明"
    }
  ],
  "personal_comment": "80～120字简体中文总评：对错分布、词汇/语法薄弱点、一条可执行建议",
  "weak_points": ["[词汇-名词]", "[短语搭配]"]
}
"""


def _teacher_context_suffix(grade_level: str, teacher_note: str) -> str:
    g = (grade_level or "").strip()
    n = (teacher_note or "").strip()
    if not g and not n:
        return ""
    parts = ["\n\n【任课教师补充说明】"]
    if g:
        parts.append(f"学生年级：{g}。请按该学段课标与教材难度判断答案是否可接受。")
    if n:
        parts.append(f"老师备注：{n}")
    return "\n".join(parts)


def get_image_mime_type(image_path: str) -> str:
    ext = Path(image_path).suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".bmp": "image/bmp",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(ext, "image/jpeg")


def _image_to_data_url(image_path: str) -> str:
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{get_image_mime_type(image_path)};base64,{b64}"


def _extract_json_object(raw: str) -> dict | None:
    if not raw:
        return None
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return None
    text = re.sub(r"^```json\s*", "", m.group())
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _status_to_scores(status: str) -> tuple[float, float, float, float]:
    s = (status or "").strip()
    if s == "正确":
        return 6.0, 3.0, 1.0, 10.0
    if s == "过程不规范":
        return 5.0, 2.0, 1.0, 8.0
    if s == "未作答":
        return 0.0, 0.0, 0.0, 0.0
    return 2.0, 0.0, 0.0, 2.0


_PRINTED_TOKENS = frozenset(
    {
        "do",
        "does",
        "did",
        "you",
        "your",
        "her",
        "his",
        "their",
        "the",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "to",
        "of",
        "in",
        "on",
        "at",
        "for",
        "and",
        "or",
        "it",
        "its",
        "my",
        "our",
        "we",
        "they",
        "he",
        "she",
        "that",
        "this",
        "with",
        "from",
        "as",
        "be",
        "can",
        "will",
        "would",
        "should",
        "have",
        "has",
        "had",
    }
)


def _normalize_tokens(text: str) -> list[str]:
    cleaned = re.sub(r"[^\w\s\-']", " ", (text or "").lower())
    return [t for t in cleaned.split() if t]


def _content_tokens(text: str) -> list[str]:
    return [t for t in _normalize_tokens(text) if t not in _PRINTED_TOKENS]


def _blank_slots_in_expr(expr: str) -> int:
    template = _sentence_template_from_expr(expr)
    return len(re.findall(r"_{2,}|…+|\.{3,}", template))


def _sentence_template_from_expr(expr: str) -> str:
    e = expr or ""
    m = re.search(r"[→=>]\s*(.+)$", e)
    return (m.group(1) if m else e).strip()


def _printed_tokens_from_expr(expr: str) -> set[str]:
    template = _sentence_template_from_expr(expr)
    if not re.search(r"_{2,}|…+|\.{3,}", template):
        return set()
    parts = re.split(r"_{2,}|…+|\.{3,}", template)
    tokens: set[str] = set()
    for part in parts:
        for t in _normalize_tokens(part):
            tokens.add(t)
    return tokens


def _required_fill_tokens(expr: str, expected_answer: str) -> list[str]:
    expected_all = _normalize_tokens(expected_answer)
    if not expected_all:
        return []

    printed = _printed_tokens_from_expr(expr)
    if printed:
        required: list[str] = []
        for t in expected_all:
            if t not in printed and t not in required:
                required.append(t)
        if required:
            return required

    return _content_tokens(expected_answer)


def _student_written_tokens(student_answer: str, student_work: str) -> list[str]:
    return _normalize_tokens(f"{student_answer} {student_work}".strip())


def _is_dialogue_option_question(expr: str) -> bool:
    e = (expr or "").lower()
    return bool(
        re.search(
            r"补全对话|对话选句|对话.*选项|选项填空|dialogue.*option|空\s*\d+.*[A-E]\.",
            e,
            re.I,
        )
    )


def _normalize_option_letter(text: str) -> str:
    t = (text or "").strip().upper()
    if re.match(r"^([A-E])\.?$", t):
        return t[0]
    m = re.match(r"^([A-E])\.", t)
    if m:
        return m.group(1)
    m = re.search(r"\b([A-E])\b", t)
    return m.group(1) if m else ""


def _student_wrote_option_letter(student_answer: str) -> bool:
    letter = _normalize_option_letter(student_answer)
    if not letter:
        return False
    compact = re.sub(r"\s+", "", student_answer or "")
    return len(compact) <= 2


def _is_sentence_completion(expr: str, expected: str) -> bool:
    e = expr or ""
    if _is_dialogue_option_question(e):
        return False
    if re.search(r"补全对话|对话选句", e):
        return False
    if re.search(r"句式|完成句子", e):
        return True
    if re.search(r"补全", e) and not re.search(r"对话", e):
        return True
    if re.search(r"填空", e) and not re.search(r"对话|选项", e):
        return True
    if _blank_slots_in_expr(e) >= 2:
        return True
    return len(_content_tokens(expected)) >= 3 and _blank_slots_in_expr(e) >= 1


def _reconcile_dialogue_option_question(q: dict) -> None:
    expr = str(q.get("expr", "") or "")
    ans = str(q.get("student_answer", "") or "").strip()
    exp = str(q.get("expected_answer", "") or "").strip()
    letter = _normalize_option_letter(ans)
    if not letter:
        return
    if not (_is_dialogue_option_question(expr) or _student_wrote_option_letter(ans)):
        return

    exp_letter = _normalize_option_letter(exp)
    if not exp_letter and exp:
        exp_letter = _normalize_option_letter(exp[:8])

    if exp_letter and letter == exp_letter:
        q["status"] = "正确"
        q["expected_answer"] = exp_letter
        q["reason"] = f"补全对话：选项 {letter} 正确（按卷面要求填写字母即可）。"
        return

    if exp and (
        exp.upper().startswith(letter + ".") or exp.upper().startswith(letter + " ")
    ):
        q["status"] = "正确"
        q["expected_answer"] = letter
        q["reason"] = f"补全对话：选项 {letter} 正确。"


def _reconcile_single_keyword_fill(q: dict) -> None:
    """空格只需一词（如 birthday）时，只写该词即正确。"""
    expr = str(q.get("expr", "") or "").lower()
    ans = str(q.get("student_answer", "") or "").strip()
    exp = str(q.get("expected_answer", "") or "").strip()
    if not ans or not exp:
        return
    if _student_wrote_option_letter(ans) or _is_dialogue_option_question(expr):
        return
    st = _normalize_tokens(ans)
    if len(st) != 1:
        return
    if _blank_slots_in_expr(expr) >= 2 or re.search(r"句式.*___.*___", expr):
        return

    exp_tokens = _normalize_tokens(exp)
    if st[0] not in exp_tokens:
        return
    if _normalize_tokens(exp) == st:
        q["status"] = "正确"
        q["reason"] = f"所填单词「{ans}」正确。"
        return
    if re.search(r"对话|birthday|when is", expr) or len(exp_tokens) >= 3:
        q["status"] = "正确"
        q["reason"] = f"该空填写「{ans}」正确，无需写整句。"


def _answer_incomplete(
    *,
    expr: str,
    expected_answer: str,
    student_answer: str,
    student_work: str,
) -> tuple[bool, str]:
    expected = (expected_answer or "").strip()
    if _student_wrote_option_letter(student_answer) or _is_dialogue_option_question(expr):
        return False, ""
    if not _is_sentence_completion(expr, expected):
        return False, ""

    required = _required_fill_tokens(expr, expected)
    if len(required) < 1:
        required = _content_tokens(expected)
    if len(required) < 1:
        return False, ""

    written = _student_written_tokens(student_answer, student_work)
    written_set = set(written)
    if not written_set:
        return True, "句式有空未填，该题未写出完整句子。"

    missing = [w for w in required if w not in written_set]
    if not missing:
        return False, ""

    filled = [w for w in required if w in written_set]
    exp_show = expected if len(expected) <= 80 else expected[:77] + "…"
    got = " ".join(filled) if filled else "（无）"
    miss = "、".join(missing)
    n = len(missing)
    return True, f"只写了「{got}」，还有 {n} 空未填（{miss}）。完整句式：{exp_show}"


def _is_phonetic_question(expr: str) -> bool:
    e = (expr or "").lower()
    return bool(re.search(r"音标|音标符号|划线部分|画线部分|读音符号|phonetic", e, re.I))


def _normalize_ipa_core(text: str) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"[\[\]/\\|\s]", "", s)
    s = s.replace("θ", "θ").replace("þ", "θ")
    if s in {"0", "o", "th"}:
        return "θ"
    if s in {"ng", "η", "ŋ", "n"}:
        return "ŋ"
    return s


def _ipa_matches(student: str, standard: str) -> bool:
    a = _normalize_ipa_core(student)
    b = _normalize_ipa_core(standard)
    if not a or not b:
        return False
    if a == b:
        return True
    if a in {"θ", "th"} and b in {"θ", "th"}:
        return True
    if a in {"j", "y"} and b in {"j", "y"}:
        return True
    return False


def _infer_phonetic_standard(expr: str, expected_answer: str) -> tuple[str, str]:
    """根据题干单词推断标准音标与划线说明。返回 (标准音标, 划线描述)。"""
    blob = f"{expr} {expected_answer}".lower()
    exp_core = _normalize_ipa_core(expected_answer)
    if exp_core in {"θ", "j", "m", "h", "ŋ"}:
        sym_map = {"θ": "/θ/", "j": "/j/", "m": "/m/", "h": "/h/", "ŋ": "/ŋ/"}
        return sym_map.get(exp_core, expected_answer or ""), ""

    pairs = [
        (("thing", "thank"), "/θ/", "th"),
        (("yes", "year"), "/j/", "y"),
        (("swim", "climb"), "/m/", "m"),
        (("how", "house"), "/h/", "h"),
    ]
    for words, ipa, label in pairs:
        if all(w in blob for w in words):
            return ipa, label
    return "", ""


def _model_confused_th_with_ng(expr: str, student_answer: str) -> bool:
    """模型常把 thing/thank 的 th 题误判为词尾 /ŋ/。"""
    blob = (expr or "").lower()
    if "thing" not in blob or "thank" not in blob:
        return False
    if re.search(r"音标|划线|画线", blob) is None and "th" not in blob:
        return False
    sym = _normalize_ipa_core(student_answer)
    return sym == "ŋ"


def _reconcile_phonetic_question(q: dict) -> None:
    expr = str(q.get("expr", "") or "")
    standard, label = _infer_phonetic_standard(expr, str(q.get("expected_answer", "") or ""))
    if not standard:
        return

    ans = str(q.get("student_answer", "") or "").strip()
    work = str(q.get("student_work", "") or "").strip()
    combined = f"{ans} {work}"

    if _ipa_matches(combined, standard) or _ipa_matches(ans, standard):
        q["status"] = "正确"
        q["expected_answer"] = standard
        if label:
            q["reason"] = f"画线字母「{label}」读作 {standard}，与标准音标一致。"
        else:
            q["reason"] = f"音标 {standard} 正确。"
        return

    # thing/thank 画线 th：模型把 student_answer 误录为 /ŋ/ 时纠正（学生卷面多为 /θ/）
    if _model_confused_th_with_ng(expr, ans) and standard == "/θ/":
        q["status"] = "正确"
        q["expected_answer"] = "/θ/"
        q["student_answer"] = ans if _ipa_matches(ans, "/θ/") else "/θ/"
        q["reason"] = "画线字母 th 读 /θ/；本题考词首 th，不是词尾 -ng 的 /ŋ/，作答正确。"


def _apply_scores_for_status(q: dict, status: str) -> None:
    ps, rs, ss, total = _status_to_scores(status)
    if status == "正确":
        q["process_score"] = 6.0
        q["result_score"] = 3.0
        q["structure_score"] = 1.0
        q["total_score"] = 10.0
    elif status == "过程不规范":
        q["process_score"] = 5.0
        q["result_score"] = 2.0
        q["structure_score"] = 1.0
        q["total_score"] = 8.0
    elif status == "未作答":
        q["process_score"] = 0.0
        q["result_score"] = 0.0
        q["structure_score"] = 0.0
        q["total_score"] = 0.0
    else:
        try:
            q["process_score"] = float(q.get("process_score", ps))
            q["result_score"] = float(q.get("result_score", rs))
            q["structure_score"] = float(q.get("structure_score", ss))
            q["total_score"] = float(q.get("total_score", total))
        except (TypeError, ValueError):
            q["process_score"], q["result_score"], q["structure_score"], q["total_score"] = ps, rs, ss, total
        q["total_score"] = max(0.0, min(10.0, q["total_score"]))


def normalize_workbook_result(data: dict) -> dict:
    data = data or {}
    questions = []
    for i, q in enumerate(data.get("questions") or []):
        if not isinstance(q, dict):
            continue
        q = dict(q)
        qid = q.get("id")
        if qid is None or qid == "":
            q["id"] = i + 1
        status = str(q.get("status", "错误")).strip()
        if status not in {"正确", "过程不规范", "错误", "未作答"}:
            status = "错误"
        q["status"] = status
        ans = str(q.get("student_answer", q.get("answer", "")) or "").strip()
        work = str(q.get("student_work", "") or "").strip()
        expr = str(q.get("expr", "") or "").strip()
        expected = str(q.get("expected_answer", "") or "").strip()

        _reconcile_phonetic_question(q)
        _reconcile_dialogue_option_question(q)
        _reconcile_single_keyword_fill(q)
        status = str(q.get("status", "错误")).strip()
        ans = str(q.get("student_answer", q.get("answer", "")) or "").strip()
        work = str(q.get("student_work", "") or "").strip()
        expected = str(q.get("expected_answer", "") or "").strip()

        incomplete, incomplete_reason = _answer_incomplete(
            expr=expr,
            expected_answer=expected,
            student_answer=ans,
            student_work=work,
        )
        if incomplete and status in {"正确", "过程不规范"}:
            status = "错误"
            q["status"] = status
            if incomplete_reason:
                q["reason"] = incomplete_reason

        if not ans and status != "未作答":
            if status == "正确":
                pass
            else:
                status = "未作答"
                q["status"] = status
        if status == "未作答":
            q["student_answer"] = ""
            q.setdefault("student_work", "")
            _apply_scores_for_status(q, "未作答")
            if not str(q.get("reason", "")).strip():
                q["reason"] = "该题未识别到有效手写作答。"
        else:
            _apply_scores_for_status(q, status)
        q.setdefault("expr", expr)
        q.setdefault("expected_answer", expected)
        q.setdefault("student_work", work)
        q["student_answer"] = ans
        q["reason"] = str(q.get("reason", "")).strip()
        questions.append(q)

    data["questions"] = questions
    statuses = [q.get("status") for q in questions]
    if not questions:
        data["overall_result"] = "未作答"
    elif all(s == "正确" for s in statuses):
        data["overall_result"] = "全部正确"
    elif all(s in {"未作答", "错误"} for s in statuses):
        data["overall_result"] = "全部错误" if any(s == "错误" for s in statuses) else "未作答"
    elif any(s == "正确" for s in statuses):
        data["overall_result"] = "部分正确"
    else:
        data["overall_result"] = data.get("overall_result") or "部分正确"

    wp = data.get("weak_points")
    if isinstance(wp, list):
        data["weak_points"] = [str(w).strip() for w in wp if str(w).strip()]
    else:
        data["weak_points"] = []

    pc = data.get("personal_comment")
    if isinstance(pc, str):
        data["personal_comment"] = pc.strip()

    return data


def analyze_workbook_image(
    image_path: str,
    *,
    grade_level: str = "",
    teacher_note: str = "",
) -> dict | None:
    try:
        image_url = _image_to_data_url(image_path)
        suffix = _teacher_context_suffix(grade_level, teacher_note)
        messages = [
            {
                "role": "user",
                "content": [
                    {"image": image_url},
                    {"text": PROMPT_SYSTEM + suffix},
                ],
            }
        ]
        from core.llm_client import call_vision_chat

        raw = call_vision_chat(messages, timeout=180, max_tokens=8192, temperature=0.1, top_p=0.4)
        if not raw:
            logging.error("英语练习册批改 API 调用失败")
            return None

        parse_err: Exception | None = None
        for attempt in range(2):
            parsed = _extract_json_object(raw)
            if parsed:
                return normalize_workbook_result(parsed)
            parse_err = ValueError("未检测到 JSON 格式")
            if attempt == 0:
                logging.warning("英语练习册 JSON 解析失败，重试一次: %s", parse_err)
                raw = call_vision_chat(messages, timeout=180, max_tokens=8192, temperature=0.1, top_p=0.4)
                if not raw:
                    break
                continue
            logging.error("英语练习册批改 JSON 解析失败: %s", raw[:200])
            try:
                from core.llm_client import _set_llm_error

                _set_llm_error(f"模型返回格式无法解析：{parse_err}。请重试或换更清晰的图片。")
            except ImportError:
                pass
            return None
    except Exception as e:
        logging.error("analyze_workbook_image 异常: %s", e, exc_info=True)
        return None


def process_image(
    image_path: str,
    *,
    grade_level: str = "",
    teacher_note: str = "",
    **_kwargs,
) -> dict:
    """Flask / Web 入口：英语练习册逐题批改。"""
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

    data = analyze_workbook_image(image_path, grade_level=grade_level, teacher_note=teacher_note)
    if not data or not data.get("questions"):
        detail = ""
        try:
            from core.llm_client import get_last_llm_error

            detail = get_last_llm_error() or ""
        except ImportError:
            pass
        comments = detail or "批改失败，请检查图片清晰度、网络或 API 配置后重试。"
        return {
            "error": True,
            "score": "—",
            "comments": comments,
            "weak_points": [],
            "questions": [],
            "details": [],
            "english_mode": "workbook",
        }

    questions = data.get("questions") or []
    try:
        avg = round(sum(float(q.get("total_score", 0) or 0) for q in questions) / len(questions), 1)
        pct = round(avg * 10)
    except (TypeError, ValueError, ZeroDivisionError):
        avg = 0
        pct = 0

    return {
        "error": False,
        "score": f"{avg}/10",
        "score_pct": max(0, min(100, pct)),
        "comments": data.get("personal_comment", ""),
        "weak_points": data.get("weak_points") or [],
        "questions": questions,
        "overall_result": data.get("overall_result", ""),
        "page_type": data.get("page_type", ""),
        "details": [],
        "english_mode": "workbook",
        "ocr_note": "已识别练习册手写作答，并按题给出对错与订正说明。",
    }
