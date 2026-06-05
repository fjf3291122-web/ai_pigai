"""语文易错题图库（ch_easy_error_pic）：上传图与库内参考图足够相似时，注入该页标准答案。"""
from __future__ import annotations

import logging
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from core.config import BASE_DIR
from core.easy_error_bank import (
    PHASH_MATCH_STRICT,
    PHASH_MATCH_THRESHOLD,
    BankEntry,
    BankMatchResult,
    BankQuestion,
    _compute_dhash,
    _hamming,
    _image_stems_for_entry,
    _load_json_spec,
)

logger = logging.getLogger(__name__)

CH_EASY_ERROR_PIC_DIRS = (
    BASE_DIR / "ch_easy_error_pic",
    BASE_DIR / ".github" / "workflows" / "ch_easy_error_pic",
)

_PAGE_KEYWORDS: dict[str, list[str]] = {
    "page_42": ["候鸟", "迁徙", "家燕", "中考练"],
    "page_57": ["桃花源记", "缘溪行", "阡陌", "课后巩固"],
    "page_66": ["核舟记", "东坡", "历历可数", "宋起凤"],
    "page_140": ["北冥有鱼", "子非鱼", "运斤成风", "惠子"],
    "page_148": ["马说", "千里马", "槽枥", "唐语林"],
}


def _collect_ch_reference_images(stem: str, wid: str, spec: dict[str, Any]) -> list[Path]:
    stems = _image_stems_for_entry(stem, wid, spec)
    found: list[Path] = []
    seen: set[str] = set()
    for root in CH_EASY_ERROR_PIC_DIRS:
        if not root.is_dir():
            continue
        for img_path in sorted(root.iterdir()):
            if img_path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                continue
            if img_path.stem in stems or img_path.stem.startswith(f"{stem}_") or img_path.stem.startswith(f"{wid}_"):
                key = str(img_path.resolve())
                if key not in seen:
                    seen.add(key)
                    found.append(img_path)
    return found


def _parse_ch_bank_entry(json_path: Path, spec: dict[str, Any]) -> BankEntry | None:
    wid = str(spec.get("worksheet_id") or json_path.stem).strip()
    if not wid:
        return None
    questions: list[BankQuestion] = []
    for raw in spec.get("questions") or []:
        if not isinstance(raw, dict):
            continue
        qid = str(raw.get("id") or "").strip()
        if not qid:
            continue
        questions.append(
            BankQuestion(
                id=qid,
                expr=str(raw.get("expr") or ""),
                expected_answer=str(raw.get("expected_answer") or ""),
                question_type=str(raw.get("question_type") or "concept_fill"),
                lesson_label=str(raw.get("lesson_label") or qid),
                common_wrong=[str(x) for x in (raw.get("common_wrong") or [])],
                fixed_correction=str(raw.get("fixed_correction") or ""),
            )
        )
    fixed = spec.get("fixed_corrections") or {}
    if not isinstance(fixed, dict):
        fixed = {}
    keywords = [str(k) for k in (spec.get("keywords") or [])]
    title = str(spec.get("title") or "")
    images = _collect_ch_reference_images(json_path.stem, wid, spec)
    phashes: list[tuple[str, str]] = []
    for img in images:
        h = _compute_dhash(img)
        if h:
            phashes.append((img.name, h))
    if not phashes:
        logger.warning("语文题图库 %s 未找到参考图（请在 ch_easy_error_pic 放置同名 jpg）", wid)
    return BankEntry(
        worksheet_id=wid,
        title=title,
        keywords=keywords,
        reference_images=images,
        phashes=phashes,
        questions=questions,
        fixed_corrections={str(k): str(v) for k, v in fixed.items()},
        topic="chinese",
    )


def load_bank_entries() -> list[BankEntry]:
    entries: list[BankEntry] = []
    seen: set[str] = set()
    for root in CH_EASY_ERROR_PIC_DIRS:
        if not root.is_dir():
            continue
        for json_path in sorted(root.glob("*.json")):
            if json_path.stem in seen:
                continue
            spec = _load_json_spec(json_path)
            if not spec:
                continue
            entry = _parse_ch_bank_entry(json_path, spec)
            if entry and entry.questions:
                seen.add(json_path.stem)
                entries.append(entry)
    return entries


def entry_by_worksheet_id(worksheet_id: str) -> BankEntry | None:
    wid = str(worksheet_id or "").strip()
    if not wid or wid == "none":
        return None
    for entry in load_bank_entries():
        if entry.worksheet_id == wid:
            return entry
    return None


def build_bank_catalog_prompt() -> str:
    entries = load_bank_entries()
    if not entries:
        return ""
    lines = [
        "\n\n【语文题图库 · 版面识别（极其重要，必须先做）】",
        "批改前先读卷面**标题/篇目/页码**，在 JSON 根字段填写 detected_bank_id（字符串）：",
    ]
    for e in entries:
        keys = "、".join(e.keywords[:4]) if e.keywords else ""
        lines.append(f"- `{e.worksheet_id}`：{e.title}" + (f"（{keys}）" if keys else ""))
    lines.extend(
        [
            "- `none`：以上都不是",
            "questions 的 id/expr 必须与卷面真实题号、题干一致。",
            "禁止套用非本页题号模板。",
        ]
    )
    return "\n".join(lines)


def _normalize_ch_text(text: str) -> str:
    t = str(text or "").strip()
    t = t.replace("（", "(").replace("）", ")").replace("，", ",").replace("；", ";")
    t = t.replace("：", ":").replace("？", "?").replace("！", "!")
    t = re.sub(r"\s+", "", t)
    return t


def _split_ch_answer_parts(text: str) -> list[str]:
    raw = str(text or "").strip()
    if not raw:
        return []
    parts = re.split(r"[;；、,，/|]+", raw)
    return [p.strip() for p in parts if p.strip()]


def _ch_overlap_score(expected: str, student: str) -> float:
    e = _normalize_ch_text(expected)
    s = _normalize_ch_text(student)
    if not e or not s:
        return 0.0
    if e == s:
        return 10.0
    if e in s or s in e:
        return 9.0
    ratio = SequenceMatcher(None, e, s).ratio()
    hits = 0
    chunks = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Da-d]", expected)
    for c in chunks:
        if len(c) >= 2 and c in student:
            hits += 1
    kw_bonus = min(3.0, hits * 0.8)
    return min(10.0, ratio * 7 + kw_bonus)


def bank_student_matches_expected(student: str, expected: str, qtype: str = "") -> bool:
    s = str(student or "").strip()
    e = str(expected or "").strip()
    if not s or not e:
        return False

    if qtype == "choice" or re.fullmatch(r"[A-Da-d]", e):
        sm = re.search(r"[A-Da-d]", s, re.I)
        em = re.search(r"[A-Da-d]", e, re.I)
        if sm and em:
            return sm.group(0).upper() == em.group(0).upper()

    parts_e = _split_ch_answer_parts(e)
    parts_s = _split_ch_answer_parts(s)
    if len(parts_e) >= 2:
        if len(parts_s) >= len(parts_e):
            matched = sum(1 for pe in parts_e if any(_ch_overlap_score(pe, ps) >= 8.0 for ps in parts_s))
        else:
            matched = sum(1 for pe in parts_e if _ch_overlap_score(pe, s) >= 8.0)
        return matched >= len(parts_e)

    return _ch_overlap_score(e, s) >= 8.5


def _grading_content_blob(data: dict) -> str:
    parts: list[str] = []
    for q in data.get("questions") or []:
        if not isinstance(q, dict):
            continue
        for k in ("id", "expr", "student_answer", "student_work", "reason", "expected_answer"):
            parts.append(str(q.get(k) or ""))
    return "\n".join(parts)


def _match_entry_by_content(blob: str) -> BankEntry | None:
    if not blob.strip():
        return None
    best: BankEntry | None = None
    best_score = 0
    for entry in load_bank_entries():
        score = sum(1 for k in entry.keywords if k and k in blob)
        extra = _PAGE_KEYWORDS.get(entry.worksheet_id, [])
        score += sum(2 for k in extra if k in blob)
        if re.search(r"page[_\s]*(\d+)", blob, re.I):
            m = re.search(r"page[_\s]*(\d+)", blob, re.I)
            if m and entry.worksheet_id == f"page_{m.group(1)}":
                score += 5
        if score > best_score:
            best_score = score
            best = entry
    return best if best_score >= 3 else None


def match_reference_worksheet(student_image_path: str | Path) -> BankMatchResult | None:
    path = Path(student_image_path)
    if not path.is_file():
        return None
    entries = load_bank_entries()
    if not entries:
        return None

    student_hash = _compute_dhash(path)
    if not student_hash:
        logger.warning("语文题图库：无法计算上传图 dHash，跳过匹配")
        return None

    best_entry: BankEntry | None = None
    best_dist = PHASH_MATCH_THRESHOLD + 1
    best_image = ""
    for entry in entries:
        if not entry.phashes:
            continue
        for img_name, ph in entry.phashes:
            dist = _hamming(student_hash, ph)
            if dist < best_dist:
                best_dist = dist
                best_entry = entry
                best_image = img_name

    if best_entry is None or best_dist > PHASH_MATCH_THRESHOLD:
        return None

    if len(entries) > 1:
        second_best = PHASH_MATCH_THRESHOLD + 1
        for entry in entries:
            if entry is best_entry or not entry.phashes:
                continue
            for _, ph in entry.phashes:
                second_best = min(second_best, _hamming(student_hash, ph))
        if second_best <= PHASH_MATCH_THRESHOLD and (second_best - best_dist) < 5:
            logger.info("语文题图库：上传图 %s 匹配模糊，改用卷面识别", path.name)
            return None

    confidence = "high" if best_dist <= PHASH_MATCH_STRICT else "medium"
    logger.info(
        "语文题图库匹配：%s ← %s（%s，汉明距离 %d）",
        best_entry.worksheet_id,
        path.name,
        best_image,
        best_dist,
    )
    return BankMatchResult(
        entry=best_entry,
        distance=best_dist,
        matched_image=best_image,
        confidence=confidence,
    )


def resolve_bank_match(
    student_image_path: str | Path,
    parsed: dict | None,
) -> BankMatchResult | None:
    phash_match = match_reference_worksheet(student_image_path)
    if phash_match:
        return phash_match

    data = parsed or {}
    wid = str(data.get("detected_bank_id") or "").strip()
    entry = entry_by_worksheet_id(wid)
    if entry:
        logger.info("语文题图库匹配（卷面识别）：%s ← detected_bank_id", entry.worksheet_id)
        return BankMatchResult(
            entry=entry,
            distance=-1,
            matched_image="detected_bank_id",
            confidence="vision",
        )

    blob = _grading_content_blob(data)
    entry = _match_entry_by_content(blob)
    if entry:
        logger.info("语文题图库匹配（题干关键词）：%s", entry.worksheet_id)
        return BankMatchResult(
            entry=entry,
            distance=-1,
            matched_image="content",
            confidence="vision",
        )
    return None


def bank_matches_grading_content(entry: BankEntry, data: dict) -> bool:
    blob = _grading_content_blob(data)
    if not blob.strip():
        return False

    amap = entry.answer_map()
    if amap:
        id_hits = sum(
            1
            for q in data.get("questions") or []
            if str(q.get("id", "")).strip() in amap
            or str(q.get("lesson_label", "")).strip() in amap
        )
        if id_hits >= 2:
            return True
        if id_hits >= 1 and len(data.get("questions") or []) <= 3:
            return True

    if entry.keywords:
        if any(k in blob for k in entry.keywords if k):
            return True
    return True


def build_reference_prompt_suffix(entry: BankEntry) -> str:
    lines = [
        "\n\n【语文题图库标准卷（极其重要 — 本题图已确认为下列版面）】",
        f"版面：{entry.title or entry.worksheet_id}。",
        "识别时必须区分：**大字/印刷体**（题号、题干）与 **小字/手写**（横线填空、简答）；",
        "手写内容填入 student_answer / student_work。",
        "翻译题、简答题允许表述略有不同，但核心义与关键词须一致。",
        "必须按卷面真实题号逐题输出。",
        "标准答案（expected_answer 须与下表一致）：",
    ]
    for q in entry.questions:
        label = q.lesson_label or q.id
        exp = q.expected_answer.replace("\n", " ")
        lines.append(f"- {label}：{exp}")
        if q.expr:
            lines.append(f"  题干：{q.expr[:80]}")
        for w in q.common_wrong[:3]:
            lines.append(f"  常见错答：{w}")
    if entry.fixed_corrections:
        lines.append("固定订正文案：")
        for k, v in entry.fixed_corrections.items():
            lines.append(f"- {k}：{v}")
    return "\n".join(lines)


def _question_keys(q: dict) -> list[str]:
    keys: list[str] = []
    for k in ("lesson_label", "id"):
        v = str(q.get(k) or "").strip()
        if v and v not in keys:
            keys.append(v)
    return keys


def _apply_ch_verdict(q: dict, *, expected: str, score: float, status: str, reason: str) -> dict:
    q = dict(q)
    q["expected_answer"] = expected
    q["status"] = status
    q["total_score"] = round(max(0.0, min(10.0, score)), 1)
    q["process_score"] = round(q["total_score"] * 0.6, 1)
    q["result_score"] = round(q["total_score"] * 0.3, 1)
    q["structure_score"] = round(q["total_score"] * 0.1, 1)
    q["reason"] = reason
    return q


def apply_bank_to_grading_result(data: dict, match: BankMatchResult) -> dict:
    entry = match.entry
    if not data or not entry:
        return data
    if not bank_matches_grading_content(entry, data):
        data = dict(data)
        data["reference_worksheet_skipped"] = True
        data["reference_worksheet_skip_reason"] = "卷面内容与题库版面不一致"
        return data

    amap = entry.answer_map()
    fixed = dict(entry.fixed_corrections)
    questions = list(data.get("questions") or [])
    patched: list[dict] = []
    bank_patched = 0

    for q in questions:
        q = dict(q)
        bank_q: BankQuestion | None = None
        for key in _question_keys(q):
            if key in amap:
                bank_q = amap[key]
                break
        if not bank_q:
            patched.append(q)
            continue

        bank_patched += 1
        q["expected_answer"] = bank_q.expected_answer
        if bank_q.expr and not str(q.get("expr", "")).strip():
            q["expr"] = bank_q.expr
        if bank_q.question_type:
            q["question_type"] = bank_q.question_type
        q["lesson_label"] = bank_q.lesson_label or bank_q.id
        q["id"] = bank_q.id

        student = str(q.get("student_answer") or q.get("student_work") or "").strip()
        expected = bank_q.expected_answer.strip()
        qtype = str(q.get("question_type") or bank_q.question_type or "")

        wrong_hit = any(
            w and (w in student or _ch_overlap_score(w, student) >= 9.0)
            for w in bank_q.common_wrong
        )
        label = bank_q.lesson_label or bank_q.id
        if wrong_hit and label in fixed:
            q = _apply_ch_verdict(
                q,
                expected=expected,
                score=0.0,
                status="错误",
                reason=fixed[label],
            )
            q["bank_graded"] = True
            q["fixed_correction"] = True
            patched.append(q)
            continue

        if student and expected and bank_student_matches_expected(student, expected, qtype):
            q = _apply_ch_verdict(
                q,
                expected=expected,
                score=10.0,
                status="正确",
                reason=f"与标准答案一致（允许合理表述差异）：{expected}。",
            )
            q["bank_graded"] = True
            patched.append(q)
            continue

        if student and expected:
            overlap = _ch_overlap_score(expected, student)
            parts_e = _split_ch_answer_parts(expected)
            if len(parts_e) >= 2:
                parts_s = _split_ch_answer_parts(student)
                hit = sum(
                    1 for pe in parts_e if any(_ch_overlap_score(pe, ps) >= 7.5 for ps in (parts_s or [student]))
                )
                overlap = min(10.0, hit / len(parts_e) * 10)
            if overlap >= 6.0 and overlap < 8.5:
                q = _apply_ch_verdict(
                    q,
                    expected=expected,
                    score=round(overlap, 1),
                    status="过程不规范",
                    reason=f"部分要点正确；标准答案为「{expected}」，当前作答「{student}」。",
                )
                q["bank_graded"] = True
                patched.append(q)
                continue
            if not student:
                q = _apply_ch_verdict(q, expected=expected, score=0.0, status="未作答", reason="本题未作答。")
            else:
                q = _apply_ch_verdict(
                    q,
                    expected=expected,
                    score=0.0,
                    status="错误",
                    reason=f"标准答案为「{expected}」，与作答「{student}」不一致。",
                )
            q["bank_graded"] = True
            patched.append(q)
            continue

        patched.append(q)

    data = dict(data)
    data["questions"] = patched
    data["reference_worksheet_id"] = entry.worksheet_id
    data["reference_worksheet_title"] = entry.title
    data["reference_worksheet_matched"] = True
    data["reference_match_distance"] = match.distance
    data["reference_match_confidence"] = match.confidence
    data["reference_matched_image"] = match.matched_image

    if bank_patched == 0:
        logger.warning("语文题图库：无题目命中题库题位，保留模型原始批改")
        return data

    final_qs = data["questions"]
    statuses = [q.get("status") for q in final_qs]
    if not final_qs or all(s == "未作答" for s in statuses):
        data["overall_result"] = "未作答"
    elif all(s == "正确" for s in statuses):
        data["overall_result"] = "全部正确"
    elif all(s in ("错误", "未作答") for s in statuses):
        data["overall_result"] = "全部错误"
    else:
        data["overall_result"] = "部分正确"
    return data
