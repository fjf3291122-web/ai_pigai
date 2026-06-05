"""易错题图库（easy_error_pic）：仅当上传图与库内参考图足够相似时，才注入该卷标准答案。"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.config import BASE_DIR

logger = logging.getLogger(__name__)

# 64 bit dHash：汉明距离越小越像；≤8 很严格，≤12 中等，>12 不视为同卷
PHASH_MATCH_THRESHOLD = 12
PHASH_MATCH_STRICT = 8

EASY_ERROR_PIC_DIRS = (
    BASE_DIR / "easy_error_pic",
    BASE_DIR / ".github" / "workflows" / "easy_error_pic",
)

# 与约分通分题库冲突的题干特征（命中则禁止套用 fraction 题库）
_GEOMETRY_WORKSHEET_MARKERS = re.compile(
    r"解直角|直角三角形|北偏|南偏|东偏|西偏|灯塔|航向|海里|方位角|"
    r"tan\s*\d|sin\s*\d|cos\s*\d|勾股|仰角|俯角",
    re.I,
)


@dataclass
class BankQuestion:
    id: str
    expr: str = ""
    expected_answer: str = ""
    question_type: str = "concept_fill"
    lesson_label: str = ""
    common_wrong: list[str] = field(default_factory=list)
    fixed_correction: str = ""


@dataclass
class BankEntry:
    worksheet_id: str
    title: str = ""
    keywords: list[str] = field(default_factory=list)
    reference_images: list[Path] = field(default_factory=list)
    phashes: list[tuple[str, str]] = field(default_factory=list)  # (文件名, dHash)
    questions: list[BankQuestion] = field(default_factory=list)
    fixed_corrections: dict[str, str] = field(default_factory=dict)
    topic: str = ""  # fraction | geometry | generic

    def answer_map(self) -> dict[str, BankQuestion]:
        out: dict[str, BankQuestion] = {}
        for q in self.questions:
            out[q.id] = q
            if q.lesson_label:
                out[q.lesson_label] = q
        return out

    def min_phash_distance(self, student_hash: str) -> int | None:
        if not student_hash or not self.phashes:
            return None
        return min(_hamming(student_hash, h) for _, h in self.phashes)


@dataclass
class BankMatchResult:
    entry: BankEntry
    distance: int
    matched_image: str
    confidence: str  # high | medium


def _compute_dhash(image_path: Path) -> str:
    try:
        from PIL import Image
    except ImportError:
        return ""
    try:
        img = Image.open(image_path).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = list(img.getdata())
        bits: list[str] = []
        for row in range(8):
            for col in range(8):
                left = pixels[row * 9 + col]
                right = pixels[row * 9 + col + 1]
                bits.append("1" if left > right else "0")
        return "".join(bits)
    except Exception as exc:
        logger.debug("dHash 失败 %s: %s", image_path, exc)
        return ""


def _hamming(a: str, b: str) -> int:
    if not a or not b or len(a) != len(b):
        return 999
    return sum(x != y for x, y in zip(a, b))


def _load_json_spec(json_path: Path) -> dict[str, Any] | None:
    try:
        with open(json_path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        logger.warning("读取题图库 JSON 失败 %s: %s", json_path, exc)
        return None


def _image_stems_for_entry(stem: str, wid: str, spec: dict[str, Any]) -> set[str]:
    names = {stem, wid}
    for suffix in ("", "_teacher", "_ref", "_key", "_student"):
        names.add(f"{stem}{suffix}")
        names.add(f"{wid}{suffix}")
    for raw in spec.get("reference_images") or []:
        p = Path(str(raw))
        names.add(p.stem)
    return names


def _collect_reference_images(stem: str, wid: str, spec: dict[str, Any]) -> list[Path]:
    """在全部题图库目录中查找与 JSON 同名的参考图（支持多目录、多图）。"""
    stems = _image_stems_for_entry(stem, wid, spec)
    found: list[Path] = []
    seen: set[str] = set()
    for root in EASY_ERROR_PIC_DIRS:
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


def _infer_topic(title: str, keywords: list[str], spec: dict[str, Any]) -> str:
    explicit = str(spec.get("topic") or "").strip().lower()
    if explicit in ("fraction", "geometry", "generic"):
        return explicit
    blob = f"{title} {' '.join(keywords)}"
    if _GEOMETRY_WORKSHEET_MARKERS.search(blob):
        return "geometry"
    if re.search(r"约分|通分|公分母|自主导学|分式", blob):
        return "fraction"
    return "generic"


def _parse_bank_entry(json_path: Path, spec: dict[str, Any]) -> BankEntry | None:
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
    images = _collect_reference_images(json_path.stem, wid, spec)
    phashes: list[tuple[str, str]] = []
    for img in images:
        h = _compute_dhash(img)
        if h:
            phashes.append((img.name, h))
    if not phashes:
        logger.warning(
            "题图库 %s 未找到参考图（请在 easy_error_pic 或 .github/workflows/easy_error_pic 放置同名 jpg）",
            wid,
        )
    return BankEntry(
        worksheet_id=wid,
        title=title,
        keywords=keywords,
        reference_images=images,
        phashes=phashes,
        questions=questions,
        fixed_corrections={str(k): str(v) for k, v in fixed.items()},
        topic=_infer_topic(title, keywords, spec),
    )


def load_bank_entries() -> list[BankEntry]:
    entries: list[BankEntry] = []
    seen: set[str] = set()
    for root in EASY_ERROR_PIC_DIRS:
        if not root.is_dir():
            continue
        for json_path in sorted(root.glob("*.json")):
            if json_path.stem in seen:
                continue
            spec = _load_json_spec(json_path)
            if not spec:
                continue
            entry = _parse_bank_entry(json_path, spec)
            if entry and entry.questions:
                seen.add(json_path.stem)
                entries.append(entry)
    return entries


def list_unconfigured_bank_images() -> list[str]:
    """仅有图片、尚无 JSON 的条目（供日志提示）。"""
    configured = {e.worksheet_id for e in load_bank_entries()}
    stems: set[str] = set()
    for root in EASY_ERROR_PIC_DIRS:
        if not root.is_dir():
            continue
        for img in root.iterdir():
            if img.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                continue
            stem = re.sub(r"_(teacher|ref|key|student)$", "", img.stem, flags=re.I)
            if stem not in configured:
                stems.add(img.name)
    return sorted(stems)


def entry_by_worksheet_id(worksheet_id: str) -> BankEntry | None:
    wid = str(worksheet_id or "").strip()
    if not wid or wid == "none":
        return None
    for entry in load_bank_entries():
        if entry.worksheet_id == wid:
            return entry
    return None


def build_bank_catalog_prompt() -> str:
    """让视觉模型先识别卷面属于哪一份标准卷（学生拍照无法靠 dHash 匹配扫描图）。"""
    entries = load_bank_entries()
    if not entries:
        return ""
    lines = [
        "\n\n【题图库 · 版面识别（极其重要，必须先做）】",
        "批改前先读卷面**标题/课时号**，在 JSON 根字段填写 detected_bank_id（字符串）：",
    ]
    for e in entries:
        keys = "、".join(e.keywords[:4]) if e.keywords else ""
        lines.append(f"- `{e.worksheet_id}`：{e.title}" + (f"（{keys}）" if keys else ""))
    lines.extend(
        [
            "- `none`：以上都不是",
            "**禁止**把「第83课时 特殊角」「第89课时 解直角」「有理数乘法」等卷面填成 harkwork_117。",
            "**禁止**在非约分通分第2课时卷面上输出 1(1)、2(2)、自主导学 等题号。",
            "questions 的 id/expr 必须与卷面真实题号、题干一致。",
        ]
    )
    return "\n".join(lines)


def _match_entry_by_content(blob: str) -> BankEntry | None:
    """根据模型返回的题干摘要匹配题库。"""
    if not blob.strip():
        return None
    best: BankEntry | None = None
    best_score = 0
    for entry in load_bank_entries():
        score = sum(1 for k in entry.keywords if k and k in blob)
        if entry.topic == "geometry":
            if _GEOMETRY_WORKSHEET_MARKERS.search(blob):
                score += 3
        if entry.topic == "fraction" and re.search(r"约分|通分|自主导学|公因式", blob):
            score += 2
        if re.search(r"第\s*83\s*课时|特殊角的三角函数", blob) and entry.worksheet_id == "83":
            score += 5
        if re.search(r"第\s*89\s*课时|解直角三角形的应用", blob) and entry.worksheet_id == "89":
            score += 5
        if re.search(r"约分和通分|第\s*2\s*课时", blob) and entry.worksheet_id == "harkwork_117":
            score += 5
        if re.search(r"分式的基本性质|127", blob) and entry.worksheet_id == "harkwork_127":
            score += 4
        if re.search(r"有理数的乘法|2\.2\.1", blob) and entry.worksheet_id == "courselearn_21":
            score += 4
        if score > best_score:
            best_score = score
            best = entry
    return best if best_score >= 3 else None


def resolve_bank_match(
    student_image_path: str | Path,
    parsed: dict | None,
) -> BankMatchResult | None:
    """
    综合 dHash（扫描图≈扫描图）与卷面识别（学生拍照≈标题/题干）选定题库。
    学生手机拍照与库内扫描图往往汉明距离>12，必须依赖 detected_bank_id / 题干关键词。
    """
    phash_match = match_reference_worksheet(student_image_path)
    if phash_match:
        return phash_match

    data = parsed or {}
    wid = str(data.get("detected_bank_id") or "").strip()
    entry = entry_by_worksheet_id(wid)
    if entry:
        logger.info("题图库匹配（卷面识别）：%s ← detected_bank_id", entry.worksheet_id)
        return BankMatchResult(
            entry=entry,
            distance=-1,
            matched_image="detected_bank_id",
            confidence="vision",
        )

    blob = _grading_content_blob(data)
    entry = _match_entry_by_content(blob)
    if entry:
        logger.info("题图库匹配（题干关键词）：%s", entry.worksheet_id)
        return BankMatchResult(
            entry=entry,
            distance=-1,
            matched_image="content",
            confidence="vision",
        )
    return None


def is_fraction_daoxue_bank(worksheet_id: str) -> bool:
    """仅约分通分第2课时卷启用 1(1)~3(3) 自主导学空位补全。"""
    return str(worksheet_id or "").strip() in ("", "harkwork_117")


def match_reference_worksheet(student_image_path: str | Path) -> BankMatchResult | None:
    """
    与学生上传图最相似的题图库条目。
    无参考图哈希、或距离超过阈值、或 Pillow 不可用时 → 不匹配（绝不默认套第一条题库）。
    """
    path = Path(student_image_path)
    if not path.is_file():
        return None
    entries = load_bank_entries()
    if not entries:
        return None

    unconfigured = list_unconfigured_bank_images()
    if unconfigured:
        logger.info("题图库：以下图片尚无 JSON 配置，不会参与匹配：%s", ", ".join(unconfigured[:8]))

    student_hash = _compute_dhash(path)
    if not student_hash:
        logger.warning("题图库：无法计算上传图 dHash（请安装 Pillow），跳过匹配")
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
            logger.info(
                "题图库：上传图 %s 匹配模糊（%d vs %d），改用卷面识别",
                path.name,
                best_dist,
                second_best,
            )
            return None

    confidence = "high" if best_dist <= PHASH_MATCH_STRICT else "medium"
    logger.info(
        "题图库匹配：%s ← %s（%s，汉明距离 %d）",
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


def _grading_content_blob(data: dict) -> str:
    parts: list[str] = []
    for q in data.get("questions") or []:
        if not isinstance(q, dict):
            continue
        for k in ("id", "expr", "student_answer", "student_work", "reason", "expected_answer"):
            parts.append(str(q.get(k) or ""))
    return "\n".join(parts)


def bank_matches_grading_content(entry: BankEntry, data: dict) -> bool:
    """防止视觉误匹配或模型乱输出时，仍套用约分通分标准卷。"""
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

    if entry.topic == "fraction" or re.search(r"约分|通分", entry.title):
        if _GEOMETRY_WORKSHEET_MARKERS.search(blob):
            logger.warning("题图库：卷面内容为解直角/几何，拒绝套用约分通分题库 %s", entry.worksheet_id)
            return False
        if not re.search(r"约分|通分|公分母|自主导学|分式|公因式|最简分式", blob):
            hits = sum(1 for k in entry.keywords if k and k in blob)
            slot_ids = sum(
                1
                for q in data.get("questions") or []
                if re.match(r"^[1-3]\(\d+\)$", str(q.get("id", "")).strip())
            )
            if hits < 1 and slot_ids < 2:
                logger.warning(
                    "题图库：批改结果与题库 %s 题干不符（关键词/题位不足），跳过覆写",
                    entry.worksheet_id,
                )
                return False

    if entry.keywords:
        if any(k in blob for k in entry.keywords if k):
            return True
    return True


def build_reference_prompt_suffix(entry: BankEntry) -> str:
    """注入 Prompt：仅在与标准卷视觉匹配成功时使用。"""
    lines = [
        "\n\n【题图库标准卷（极其重要 — 本题图已确认为下列版面）】",
        f"版面：{entry.title or entry.worksheet_id}。",
        "识别时必须区分：**大字/印刷体**（题号、题干）与 **小字/手写**（横线填空、演算）；",
        "小字填入 student_answer / student_work。",
        "学生最终答案若已化简，与标准答案数学等价即判【正确】。",
        "必须按卷面真实题号逐题输出，禁止套用其他课时模板。",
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


def bank_student_matches_expected(student: str, expected: str, qtype: str = "") -> bool:
    """学生作答与题库标准答案是否一致（含选项、比较符号、多空、代数等价）。"""
    from math_correct import (
        _concept_tokens_equivalent,
        _split_answer_parts,
        algebraic_expressions_equivalent,
        score_answer_only_by_overlap,
    )

    s = str(student or "").strip()
    e = str(expected or "").strip()
    if not s or not e:
        return False

    if qtype == "choice" or re.fullmatch(r"[A-Da-d]", e):
        sm = re.search(r"[A-Da-d]", s, re.I)
        em = re.search(r"[A-Da-d]", e, re.I)
        if sm and em:
            return sm.group(0).upper() == em.group(0).upper()

    norm_s = re.sub(r"\s+", "", s).replace("＜", "<").replace("＞", ">").replace("＝", "=")
    norm_e = re.sub(r"\s+", "", e).replace("＜", "<").replace("＞", ">").replace("＝", "=")
    if norm_e in ("<", ">", "=", "≤", "≥", "≠"):
        return norm_s == norm_e or norm_e in norm_s

    overlap = score_answer_only_by_overlap(e, s)
    if overlap >= 9.5:
        return True
    if len(_split_answer_parts(e)) >= 2 and overlap < 9.5:
        return False
    if algebraic_expressions_equivalent(s, e):
        return True
    if _concept_tokens_equivalent(s, e):
        return True
    return False


def _question_keys(q: dict) -> list[str]:
    keys: list[str] = []
    for k in ("lesson_label", "id"):
        v = str(q.get(k) or "").strip()
        if v and v not in keys:
            keys.append(v)
    return keys


def apply_bank_to_grading_result(data: dict, match: BankMatchResult) -> dict:
    """在内容校验通过后，用题库标准答案复核 AI 结果（不强行改成自主导学空模板）。"""
    entry = match.entry
    if not data or not entry:
        return data
    if not bank_matches_grading_content(entry, data):
        data = dict(data)
        data["reference_worksheet_skipped"] = True
        data["reference_worksheet_skip_reason"] = "卷面内容与题库版面不一致"
        return data

    try:
        from math_correct import (
            FRACTION_LESSON_FIXED_CORRECTIONS,
            _apply_answer_only_verdict,
            _apply_fixed_verdict_to_question,
            _split_answer_parts,
            force_fraction_lesson_correction,
            infer_question_type,
            is_daoxue_worksheet,
            is_answer_only_question_type,
            normalize_question,
            sanitize_reason_text,
            _concept_tokens_equivalent,
        )
    except ImportError:
        logger.warning("math_correct 未加载，跳过题图库覆写")
        return data

    amap = entry.answer_map()
    fixed = {**FRACTION_LESSON_FIXED_CORRECTIONS, **entry.fixed_corrections}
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

        wrong_hit = any(
            w and (w in student or _concept_tokens_equivalent(student, w))
            for w in bank_q.common_wrong
        )
        label = bank_q.lesson_label or bank_q.id
        if wrong_hit and label in fixed:
            verdict = {
                "lesson_label": label,
                "expected": expected,
                "score": 0.0,
                "status": "错误",
                "reason": fixed[label],
                "fixed_correction": True,
            }
            qtype = infer_question_type(
                str(q.get("expr", "")),
                str(q.get("student_work", "")),
                student,
                q.get("id"),
                str(q.get("question_type", "")),
            )
            q = _apply_fixed_verdict_to_question(q, verdict, qtype)
            q["bank_graded"] = True
            patched.append(q)
            continue

        qtype = infer_question_type(
            str(q.get("expr", "")),
            str(q.get("student_work", "")),
            student,
            q.get("id"),
            str(q.get("question_type", "") or bank_q.question_type),
        )
        q["question_type"] = qtype

        if student and expected and bank_student_matches_expected(student, expected, qtype):
            q = _apply_answer_only_verdict(
                q,
                {
                    "expected": expected,
                    "score": 10.0,
                    "status": "正确",
                    "reason": f"与标准答案一致（允许等价化简）：{expected}。",
                },
            )
            q["bank_graded"] = True
            patched.append(q)
            continue

        if student and expected:
            multi_blank = len(_split_answer_parts(expected)) >= 2
            partial = 0.0
            if (
                not multi_blank
                and is_answer_only_question_type(qtype)
            ):
                from math_correct import score_answer_only_by_overlap

                partial = score_answer_only_by_overlap(expected, student)
            if partial > 0 and partial < 9.5:
                q = _apply_answer_only_verdict(
                    q,
                    {
                        "expected": expected,
                        "score": partial,
                        "status": "过程不规范",
                        "reason": sanitize_reason_text(
                            f"部分空正确；标准答案为「{expected}」，当前作答「{student}」。"
                        ),
                    },
                )
                q["bank_graded"] = True
                patched.append(q)
                continue
            q = _apply_answer_only_verdict(
                q,
                {
                    "expected": expected,
                    "score": 0.0,
                    "status": "错误",
                    "reason": sanitize_reason_text(
                        f"标准答案为「{expected}」，与作答「{student}」不一致。"
                    ),
                },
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
        logger.warning("题图库：无题目命中题库题位，保留模型原始批改")
        return data

    daoxue = is_daoxue_worksheet(data["questions"]) and entry.topic == "fraction"
    if daoxue:
        data["worksheet_type"] = "自主导学"
    final_qs: list[dict] = []
    for q in data["questions"]:
        q = normalize_question(q)
        qtype = infer_question_type(
            str(q.get("expr", "")),
            str(q.get("student_work", "")),
            str(q.get("student_answer", "")),
            q.get("id"),
            str(q.get("question_type", "")),
        )
        q["question_type"] = qtype
        if daoxue:
            q = force_fraction_lesson_correction(q, qtype, daoxue_worksheet=True)
        final_qs.append(q)
    data["questions"] = final_qs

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

