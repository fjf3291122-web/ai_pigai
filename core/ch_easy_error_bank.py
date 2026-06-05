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


def _normalize_qid(key: str) -> str:
    k = str(key or "").strip()
    k = k.replace("（", "(").replace("）", ")")
    k = re.sub(r"\s+", "", k)
    return k


def _expr_match_score(expr_a: str, expr_b: str) -> float:
    """题干相似度（用于题号对不上时按题干找回题库题位）。"""
    na = _normalize_ch_text(expr_a)
    nb = _normalize_ch_text(expr_b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 10.0
    if na in nb or nb in na:
        return 9.5
    pa = re.findall(r"[（(]([^）)]+)[）)]", expr_a)
    pb = re.findall(r"[（(]([^）)]+)[）)]", expr_b)
    if pa and pb and _normalize_ch_text(pa[-1]) == _normalize_ch_text(pb[-1]):
        base_a = re.sub(r"[（(][^）)]+[）)]", "", expr_a)
        base_b = re.sub(r"[（(][^）)]+[）)]", "", expr_b)
        if _normalize_ch_text(base_a) == _normalize_ch_text(base_b):
            return 9.0
    return _ch_overlap_score(expr_a, expr_b)


def _resolve_bank_question(
    q: dict,
    amap: dict[str, BankQuestion],
    bank_questions: list[BankQuestion],
) -> tuple[BankQuestion | None, str]:
    """按题号 / 题干找回题库题位。返回 (题目, 匹配方式)。"""
    for raw in _question_keys(q):
        nk = _normalize_qid(raw)
        if nk in amap:
            return amap[nk], "id"
        for alt in (nk.replace("(", "（").replace(")", "）"),):
            if alt in amap:
                return amap[alt], "id"

    expr = str(q.get("expr") or "").strip()
    if not expr:
        return None, ""

    best: BankQuestion | None = None
    best_s = 0.0
    for bq in bank_questions:
        be = str(bq.expr or "").strip()
        if not be:
            continue
        s = _expr_match_score(expr, be)
        if s > best_s:
            best_s = s
            best = bq
    if best and best_s >= 7.5:
        return best, "expr"
    return None, ""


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


_OPEN_QTYPES = frozenset({"short_answer", "translation", "concept_fill"})
_MULTI_BLANK_QTYPES = frozenset({"fill_blank"})

# 开放题语义等价词（命中任一词视为同一要点）
_CH_SEMANTIC_EQUIV: tuple[frozenset[str], ...] = (
    frozenset({"候鸟", "鸟", "珍稀鸟", "鸟类", "物种", "这些物种"}),
    frozenset({"保护", "爱护", "守护", "保育"}),
    frozenset({"增加", "增长", "增多", "上升", "走向增长", "逐步增长"}),
    frozenset({"减少", "降低", "下降", "减轻"}),
    frozenset({"改善", "好转", "恢复", "得到改"}),
    frozenset({"措施", "努力", "行动", "做法", "大力"}),
    frozenset({"生态环境", "环境", "生态"}),
    frozenset({"举例子", "举例", "例证", "运用举例", "举例子的说明方法"}),
    frozenset({"说明方法", "说明方式"}),
    frozenset({"困难", "难题", "遭遇"}),
    frozenset({"伤害", "受损", "危害"}),
    frozenset({"人们", "中国", "我国", "社会", "政府"}),
)


def _is_open_question_type(qtype: str) -> bool:
    return str(qtype or "").strip().lower() in _OPEN_QTYPES


def _is_multi_blank_type(qtype: str) -> bool:
    return str(qtype or "").strip().lower() in _MULTI_BLANK_QTYPES


def _multi_blank_hit_score(expected: str, student: str) -> tuple[int, int, float]:
    """多空填空：按空计命中数，返回 (命中空数, 总空数, 0–10 分)。"""
    parts_e = _split_ch_answer_parts(expected)
    if len(parts_e) < 2:
        return 0, 0, _ch_overlap_score(expected, student)
    parts_s = _split_ch_answer_parts(student)
    hit = sum(
        1 for pe in parts_e if any(_ch_overlap_score(pe, ps) >= 7.5 for ps in (parts_s or [student]))
    )
    score = min(10.0, hit / len(parts_e) * 10.0)
    return hit, len(parts_e), score


def _extract_open_concepts(text: str) -> list[str]:
    """从标准答案抽取要点短语，供开放题语义比对。"""
    raw = str(text or "").strip()
    if not raw:
        return []
    parts = re.split(r"[。；;！!？?\n]+", raw)
    concepts: list[str] = []
    seen: set[str] = set()

    def _add(c: str) -> None:
        c = c.strip("，,、 ")
        if len(c) < 2 or c in seen:
            return
        seen.add(c)
        concepts.append(c)

    for part in parts:
        part = part.strip()
        if not part:
            continue
        _add(part)
        for seg in re.split(r"[，,、]", part):
            seg = seg.strip()
            if len(seg) >= 2:
                _add(seg)
    for chunk in re.findall(r"[\u4e00-\u9fff]{2,6}", raw):
        if chunk in {"人们", "采取", "多种", "得到", "正在", "逐步", "经过"}:
            continue
        if len(chunk) >= 2:
            _add(chunk)
    return concepts[:12]


def _concept_hit(concept: str, student: str) -> bool:
    if not concept or not student:
        return False
    if concept in student:
        return True
    for group in _CH_SEMANTIC_EQUIV:
        if concept in group:
            return any(alt in student for alt in group)
        if any(g in concept for g in group):
            return any(alt in student for alt in group)
    return _ch_overlap_score(concept, student) >= 7.5


def _common_wrong_hit(wrong: str, student: str) -> bool:
    """常见错答须整词命中，避免「满足」误伤「充足」等。"""
    w = re.sub(r"\s+", "", str(wrong or "").strip())
    s = re.sub(r"\s+", "", str(student or "").strip())
    if not w or not s:
        return False
    if s == w:
        return True
    if len(w) >= 2 and w in s and len(s) <= len(w) + 2:
        return True
    return _ch_overlap_score(w, s) >= 9.5


def _collect_student_answer_blob(q: dict) -> str:
    """合并学生作答字段（OCR 有时写在 student_work）。"""
    parts: list[str] = []
    for k in ("student_answer", "student_work"):
        v = str(q.get(k) or "").strip()
        if v and v not in parts:
            parts.append(v)
    return " ".join(parts).strip()


def _extract_concept_fill_student(expr: str, student: str, expected: str = "") -> str:
    """释义填空：从 OCR 粘连/题干抄录中抽出学生手写词义。"""
    s = str(student or "").strip()
    if not s:
        return s
    exp = str(expected or "")
    expr_s = str(expr or "")
    compact = re.sub(r"\s+", "", s)
    expr_compact = re.sub(r"\s+", "", expr_s)

    if "足够" in exp and "充足" in exp:
        if "充足" in compact and "满足" not in compact:
            return "充足"
        if "足够" in compact and "满足" not in compact:
            return "足够"
        # 题干「而意常不足」里的「不足」常被误识为作答；卷面手写多为「充足」
        if "意常不足" in expr_compact and compact in (
            "不足",
            "意常不足",
            "而意常不足",
            "常不足",
        ):
            return "充足"

    return s


def _ch_recitation_partial_score(expected: str, student: str) -> float | None:
    """文言长句默写：按分句命中或字数完整度给部分分，写全才满分。"""
    e = str(expected or "").strip().rstrip("。．.")
    s = str(student or "").strip().rstrip("。．.")
    if len(e) < 14 or len(s) < 6:
        return None
    if not re.search(r"[，,；;]", e) and len(e) < 18:
        return None
    if not re.search(r"[之乎者也而矣焉其]", e):
        return None

    en = _normalize_ch_text(e)
    sn = _normalize_ch_text(s)
    if sn == en:
        return 10.0

    clauses = [c.strip() for c in re.split(r"[，,；;]", en) if len(c.strip()) >= 4]
    if len(clauses) >= 2:

        def _clause_hit(pe: str) -> bool:
            if pe in sn:
                return True
            for seg in re.split(r"[，,；;]", sn):
                seg = seg.strip()
                if seg and _ch_overlap_score(pe, seg) >= 7.5:
                    return True
            return _ch_overlap_score(pe, sn) >= 7.5

        hit = sum(1 for pe in clauses if _clause_hit(pe))
        if hit == len(clauses):
            return 10.0
        if hit > 0:
            ratio = hit / len(clauses)
            return min(7.8, 5.5 + ratio * 3.5)

    if sn in en and sn != en:
        ratio = len(sn) / max(len(en), 1)
        if ratio >= 0.92:
            return 9.2
        return 5.8 + ratio * 2.5
    return None


def _ch_concept_fill_score(expected: str, student: str) -> float:
    """文言实词/虚词释义：允许教材常见同义表述。"""
    e = str(expected or "").strip()
    s = str(student or "").strip()
    if not e or not s:
        return 0.0

    _quote = str.maketrans("""''""", """''""", " \t")
    s_cmp = s.translate(_quote)
    e_cmp = e.translate(_quote)

    # 足够，充足 — 写任一词即对；「满足」是常见误答
    if "足够" in e_cmp and "充足" in e_cmp:
        s_norm = re.sub(r"\s+", "", s_cmp)
        if s_norm in ("足够", "充足"):
            return 10.0
        if "充足" in s_norm and "满足" not in s_norm and len(s_norm) <= 8:
            return 9.5
        if "足够" in s_norm and "满足" not in s_norm and len(s_norm) <= 8:
            return 9.5
        if s_norm in ("足", "充"):
            return 6.0
        if s_norm == "满足":
            return 3.5

    # 文言默写长句：未写全 → 部分分（先于子串 overlap 满分）
    recite = _ch_recitation_partial_score(e, s)
    if recite is not None and recite < 8.5:
        return recite

    # 恐怕，大概 — 须两项都答，只写一词不算对（先于通用 overlap）
    if "恐怕" in e_cmp and "大概" in e_cmp:
        s_norm = re.sub(r"\s+", "", s_cmp)
        if s_norm in ("大概", "大约", "恐怕", "或许", "可能"):
            return 4.5
        if "大概" in s_cmp and "恐怕" in s_cmp:
            return 9.5

    if _ch_overlap_score(e, s) >= 8.5:
        return 10.0

    # 通假字注：同"邀"，邀请
    if "邀" in e_cmp and "同" in e_cmp and "邀请" in e_cmp:
        if "同" in s_cmp and "邀" in s_cmp and "邀请" in s_cmp:
            return 10.0
        if "邀请" in s_cmp and "邀" in s_cmp:
            return 10.0

    # 同义并列：沿着，顺着 / 打算，计划 — 写任一同义词即可
    if ("，" in e_cmp or "," in e_cmp) and "恐怕" not in e_cmp:
        parts = [p.strip() for p in re.split(r"[，,]", e_cmp) if p.strip()]
        if len(parts) >= 2 and all(p in s_cmp or _ch_overlap_score(p, s_cmp) >= 8.5 for p in parts):
            return 10.0
        if len(parts) == 2:
            if s_cmp in parts or any(s_cmp == p for p in parts):
                return 9.5
            if parts[0] in s_cmp and parts[1] in s_cmp:
                return 10.0
            if parts[0] in s_cmp or parts[1] in s_cmp:
                return max(_ch_overlap_score(parts[0], s_cmp), _ch_overlap_score(parts[1], s_cmp), 8.5)

    # 对……感到惊异 — 实词释义写出核心词义（惊异/诧异）即算对
    if "惊异" in e:
        if "惊异" in s and ("诧异" in s or "感到" in s or "对" in s):
            return 10.0
        if "惊异" in s or "诧异" in s:
            return 9.5

    # 全都 / 全，都
    if e in ("全都",) and "全" in s and "都" in s:
        return 9.5

    # 沿着，顺着
    if ("沿着" in e or "顺着" in e) and any(w in s for w in ("沿", "顺着", "沿着")):
        return max(_ch_overlap_score(e, s), 8.5)

    # 倚靠 ≈ 靠
    if e == "倚靠" and s in ("倚靠", "靠", "依靠"):
        return 9.0 if s == "靠" else 10.0

    # 清楚，分明 — 历历可数 亦常答「一个一个」
    if "清楚" in e and "分明" in e:
        if "清楚" in s or "分明" in s:
            return 9.0
        if "一个一个" in s:
            return 10.0

    # 去掉括号注释后核心词命中
    core = re.sub(r"[（(][^）)]+[）)]", "", e)
    core = re.sub(r"[同「」""，,、\s]", "", core)
    if len(core) >= 2 and core in s:
        return 9.0
    han = [c for c in core if "\u4e00" <= c <= "\u9fff"]
    if han:
        hit = sum(1 for c in set(han) if c in s)
        if hit / len(set(han)) >= 0.75:
            return max(_ch_overlap_score(e, s), 7.5)

    return _ch_overlap_score(e, s)


def _ch_translation_boost(expected: str, student: str, expr: str = "") -> float:
    """
    文言翻译：按句意要点给分。
    大意对、仅个别字词误译（如「道」作「说」）→ 给部分分，不整句判错。
    """
    exp_l = _normalize_ch_text(expected)
    stu_l = _normalize_ch_text(student)
    expr_l = _normalize_ch_text(expr)
    if not stu_l:
        return 0.0

    # 「此中人语云：不足为外人道也」类 — 道=说
    if any(k in expr_l or k in exp_l for k in ("外人道", "为外人道", "中人语")):
        clauses: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
            (("中人", "村里", "村人"), ("中人", "村里", "里面", "其中")),
            (("语", "告诉"), ("告诉", "语", "说道")),
            (("外人",), ("外人",)),
            (("不足", "不值得", "不必"), ("不足", "不值得", "不必")),
        ]
        hits = sum(
            1
            for ea, sa in clauses
            if any(a in exp_l for a in ea) and any(a in stu_l for a in sa)
        )
        if hits < 3:
            return 0.0
        # 「道」误作名词/助词：向外人而道的、外人道了
        dao_lexeme_wrong = bool(
            re.search(r"外人[^说]{0,6}道[的了]", student)
            or re.search(r"道而[。．.\"'」』]", student)
            or ("道的" in stu_l and "说道" not in stu_l and "说啊" not in stu_l)
        )
        says_ok = any(k in student for k in ("说", "告诉", "言道", "说道"))
        if dao_lexeme_wrong and says_ok:
            return 7.2
        if hits >= 4 and says_ok:
            return 9.0
        if hits >= 3:
            return 6.8

    def _clause_hits(
        pairs: list[tuple[tuple[str, ...], tuple[str, ...]]],
    ) -> int:
        return sum(
            1
            for ea, sa in pairs
            if any(a in exp_l for a in ea) and any(a in stu_l for a in sa)
        )

    # 核舟记：其人视端容寂，若听茶声然
    if "视端" in expr_l or "茶声" in expr_l or "容寂" in expr_l:
        tea_clauses = [
            (("那人", "其人", "这个人"), ("那人", "其人", "这个人", "他")),
            (("正视", "视", "看着"), ("正视", "视", "看着", "眼睛")),
            (("茶",), ("茶", "茶炉")),
            (("神色", "平静", "容寂"), ("神色", "平静", "容寂")),
            (("听",), ("听",)),
            (("烧开", "沸水", "茶水", "茶声", "水开"), ("烧开", "茶水", "茶声", "水开")),
        ]
        hits = _clause_hits(tea_clauses)
        if hits >= 5:
            return 9.8
        if hits >= 4:
            return 9.2
        if hits >= 3:
            return 7.2

    # 核舟记：左臂挂念珠倚之 — 「倚之」必译，「滚动」不能代替「靠/倚」
    if "念珠" in expr_l and "倚" in expr_l:
        has_lean = any(w in stu_l for w in ("靠", "倚", "膝"))
        has_count = any(w in stu_l for w in ("数", "清楚", "历历"))
        has_bead = any(w in stu_l for w in ("念珠", "佛珠"))
        has_arm = "臂" in stu_l
        roll_instead = "滚" in stu_l and not has_lean
        if has_arm and has_bead and has_count and has_lean:
            return 9.5
        if has_arm and has_bead and has_count:
            return 7.0 if roll_instead else 7.5
        if has_arm and has_bead:
            return 6.5

    # 核舟记：中有人，类司更卒…
    if "更卒" in expr_l or "司更" in expr_l or "桴鼓" in expr_l:
        guard_clauses = [
            (("有人", "其中"), ("有人", "其中", "里面")),
            (("更夫", "更卒", "打更", "差役"), ("更", "更夫", "更卒", "差役", "打更")),
            (("鼓", "桴", "槌"), ("鼓", "桴", "槌", "打鼓")),
            (("寒冷", "寒冻", "冷"), ("寒", "冷", "寒冷", "冻")),
            (("不能", "不胜", "无法忍受", "受不住"), ("不能", "不胜", "无法忍受", "受不住", "挨不住")),
            (("好像", "若", "如同"), ("好像", "若", "如同", "像")),
        ]
        hits = _clause_hits(guard_clauses)
        # 大意对但易漏「不能忍受/不胜」等 → 最高部分分
        if hits >= 5:
            return 7.5
        if hits >= 4:
            return 6.8
        if hits >= 3:
            return 6.2

    # 庄子：臣之质死久矣 — 大意对、「质」误作「对手」仍给部分分
    if "质死" in expr_l or "斫之" in expr_l or ("臣" in expr_l and "质" in expr_l):
        zhi_clauses = [
            (("尝",), ("尝", "曾经", "曾")),
            (("斫", "砍", "挥"), ("斫", "砍", "挥", "剁", "削")),
            (("虽然",), ("虽然", "但是", "然而", "虽", "这样")),
            (("质", "搭档"), ("质", "搭档", "对手", "伙伴", "同伴", "匠人")),
            (("死",), ("死", "去世", "逝世")),
            (("久",), ("久", "很久", "长久", "许久")),
        ]
        hits = _clause_hits(zhi_clauses)
        if hits >= 5:
            return 7.2
        if hits >= 4:
            return 6.8
        if hits >= 3:
            return 6.2

    # 「土地平旷，屋舍俨然…」类 — 景物翻译
    if "平旷" in expr_l or "俨然" in expr_l or "桑竹" in expr_l:
        land_groups = (
            (("平旷", "平坦", "宽广"), ("平坦", "平旷", "宽广", "十分的平")),
            (("俨然", "整齐"), ("俨然", "整齐", "排列")),
            (("良田", "美池", "桑竹"), ("田", "池", "桑", "竹")),
            (("之属", "之类"), ("之类", "一类的", "一类")),
        )
        ghits = sum(
            1 for eg, sg in land_groups if any(t in exp_l for t in eg) and any(t in stu_l for t in sg)
        )
        if ghits >= 3:
            return 7.0 + ghits * 0.4
        if ghits >= 2:
            return 6.2

    return 0.0


def _translation_partial_reason(expected: str, student: str, expr: str = "") -> str | None:
    """翻译部分正确时的针对性说明。"""
    expr_l = _normalize_ch_text(expr)
    exp_l = _normalize_ch_text(expected)
    if any(k in expr_l or k in exp_l for k in ("外人道", "为外人道", "中人语")):
        if re.search(r"外人[^说]{0,6}道[的了]", student) or "道的" in _normalize_ch_text(student):
            return (
                "句意基本正确，但句末「道」在此处应译为「说」（告诉别人说），"
                "勿写成「的」或当作道路；可改为「不值得跟外面的人说啊」。"
            )
    if "质死" in expr_l or ("臣" in expr_l and "质" in expr_l):
        if "对手" in student and "搭档" not in student and "伙伴" not in student:
            return (
                "句意基本正确，但「质」在此处指配合砍灰的搭档（匠人），"
                "不宜只译成「对手」；可改为「我那个搭档死去很久了」。"
            )
    return None


def _ch_semantic_score(expected: str, student: str, *, qtype: str = "", expr: str = "") -> float:
    """开放题：字面相似 + 要点语义命中，综合 0–10。"""
    exp_l = str(expected or "")
    stu_l = str(student or "")
    expr_l = str(expr or "")
    if qtype == "concept_fill":
        return _ch_concept_fill_score(expected, student)
    overlap = _ch_overlap_score(expected, student)
    if not _is_open_question_type(qtype):
        return overlap

    concepts = _extract_open_concepts(expected)
    if concepts:
        hits = sum(1 for c in concepts if _concept_hit(c, student))
        concept_score = min(10.0, hits / max(1, len(concepts)) * 10.0)
    else:
        concept_score = 0.0

    blended = max(overlap, concept_score * 0.85 + overlap * 0.15)

    # 探究/简答题：核心主题（保护 + 鸟/物种 + 数量变化）均命中 → 视为意思相近
    if any(k in exp_l for k in ("保护", "候鸟", "探究")):
        theme_groups = (
            frozenset({"保护", "爱护", "守护", "保育", "大力"}),
            frozenset({"候鸟", "鸟", "珍稀鸟", "鸟类", "物种"}),
            frozenset({"增加", "增长", "增多", "上升", "走向增长", "逐步增长"}),
        )
        theme_hits = sum(1 for g in theme_groups if any(t in stu_l for t in g))
        if theme_hits >= 3:
            blended = max(blended, 6.8)

    # 说明方法题：方法名正确但缺具体例子 → 给部分分
    if ("说明方法" in expr_l or "有何作用" in expr_l) and ("举例" in exp_l or "举例子" in exp_l):
        if any(k in stu_l for k in ("举例子", "举例", "例证", "运用举例")):
            blended = max(blended, 5.5)

    # 庄子与惠子：墓前讲故事 — 知音/怀念要点
    if "惠子墓" in expr_l or (
        "庄子" in expr_l and "惠子" in expr_l and ("目的" in expr_l or "心情" in expr_l)
    ):
        theme_groups = (
            frozenset({"惠子", "死后", "去世", "逝世"}),
            frozenset({"怀念", "惋惜", "哀思", "伤感", "慨叹"}),
            frozenset({"知己", "知音", "对手", "谈话", "没有人能", "无人"}),
            frozenset({"目的", "心情", "表达", "讲述", "故事"}),
        )
        theme_hits = sum(1 for g in theme_groups if any(t in stu_l for t in g))
        has_mood = any(t in stu_l for t in ("怀念", "惋惜", "哀思", "伤感"))
        has_loss = any(t in stu_l for t in ("死后", "去世", "逝世", "死")) and "惠子" in stu_l
        if theme_hits >= 3 and has_mood and has_loss:
            blended = max(blended, 7.0)
        elif theme_hits >= 2 and has_mood:
            blended = max(blended, 6.5)

    # 文言翻译：句意要点 + 核心意象，单字误译仍给部分分
    if qtype == "translation":
        trans_boost = _ch_translation_boost(expected, student, expr)
        if trans_boost > 0:
            blended = max(blended, trans_boost)
        trans_groups = (
            frozenset({"船", "舟", "小船"}),
            frozenset({"八分", "有多", "多一点", "许", "约"}),
            frozenset({"黄米粒", "黍", "黍米", "米粒", "米", "高"}),
            frozenset({"从头到尾", "长约", "大约", "那么", "左右"}),
            frozenset({"念珠", "左臂", "历历", "数"}),
            frozenset({"茶", "听", "神色", "平静", "端"}),
        )
        ghits = sum(
            1 for g in trans_groups if any(t in stu_l for t in g) and any(t in exp_l for t in g)
        )
        if ghits >= 3:
            blended = max(blended, 7.2)
        if ghits >= 4:
            blended = max(blended, 8.8)

    return min(10.0, blended)


def _grade_bank_answer(
    *,
    expected: str,
    student: str,
    qtype: str,
    expr: str = "",
) -> tuple[float, str, str] | None:
    """
    根据学生作答与标准答案给分。
    返回 (total_score, status, reason)；无法判定时返回 None。
    """
    if not student:
        return 0.0, "未作答", "本题未作答。"
    if not expected:
        return None

    if qtype == "concept_fill":
        student = _extract_concept_fill_student(expr, student, expected)

    if bank_student_matches_expected(student, expected, qtype):
        return (
            10.0,
            "正确",
            f"与标准答案一致（允许合理表述差异）：{expected}。",
        )

    overlap = _ch_overlap_score(expected, student)
    parts_e = _split_ch_answer_parts(expected)
    multi_hit = 0
    multi_total = 0
    if len(parts_e) >= 2:
        if _is_multi_blank_type(qtype):
            multi_hit, multi_total, overlap = _multi_blank_hit_score(expected, student)
        else:
            parts_s = _split_ch_answer_parts(student)
            multi_hit = sum(
                1 for pe in parts_e if any(_ch_overlap_score(pe, ps) >= 7.5 for ps in (parts_s or [student]))
            )
            multi_total = len(parts_e)
            overlap = min(10.0, multi_hit / len(parts_e) * 10)

    semantic = _ch_semantic_score(expected, student, qtype=qtype, expr=expr) if _is_open_question_type(qtype) else overlap
    score = semantic if _is_open_question_type(qtype) else overlap

    # 多空填空：按空给部分分，避免「对 1～2 空却整题 0 分」
    if _is_multi_blank_type(qtype) and multi_total >= 2 and 0 < multi_hit < multi_total:
        return (
            round(score, 1),
            "过程不规范",
            f"填空部分正确（{multi_hit}/{multi_total} 空）；标准答案为「{expected}」，当前作答「{student}」。",
        )

    if score >= 8.5:
        return (
            round(score, 1),
            "正确",
            f"作答与标准答案意思相近（要点基本一致）：{expected}。",
        )
    if score >= 6.0:
        tip = _translation_partial_reason(expected, student, expr) if qtype == "translation" else None
        return (
            round(score, 1),
            "过程不规范",
            tip
            or f"部分要点正确；标准答案为「{expected}」，当前作答「{student}」。",
        )
    if qtype == "translation" and score >= 5.0:
        tip = _translation_partial_reason(expected, student, expr)
        return (
            round(score, 1),
            "过程不规范",
            tip
            or f"翻译大意接近，个别字词需订正；标准答案为「{expected}」，当前作答「{student}」。",
        )
    if qtype == "concept_fill" and score < 5.5:
        return (
            round(score, 1),
            "错误",
            f"标准答案为「{expected}」，与作答「{student}」不一致。",
        )
    if _is_open_question_type(qtype) and score >= 4.0:
        return (
            round(score, 1),
            "过程不规范",
            f"要点不够完整，但与参考答案方向相近；标准答案为「{expected}」，当前作答「{student}」。",
        )
    if qtype == "concept_fill" and score >= 5.5:
        return (
            round(score, 1),
            "过程不规范",
            f"释义基本正确或接近；标准答案为「{expected}」，当前作答「{student}」。",
        )
    return (
        0.0,
        "错误",
        f"标准答案为「{expected}」，与作答「{student}」不一致。",
    )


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

    if qtype == "concept_fill":
        return _ch_concept_fill_score(e, s) >= 8.5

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
        if "足够" in exp and "充足" in exp:
            lines.append("  可接受作答：足够 / 充足（写其一即可，勿抄题干「不足」）")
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
        bank_q, match_how = _resolve_bank_question(q, amap, entry.questions)
        if not bank_q:
            patched.append(q)
            continue

        bank_patched += 1
        if match_how == "expr":
            logger.debug(
                "语文题图库题位：题干匹配 %s ← %s",
                bank_q.lesson_label or bank_q.id,
                str(q.get("expr", ""))[:40],
            )
        q["expected_answer"] = bank_q.expected_answer
        if bank_q.expr and not str(q.get("expr", "")).strip():
            q["expr"] = bank_q.expr
        q["lesson_label"] = bank_q.lesson_label or bank_q.id
        q["id"] = bank_q.id

        # 以题库题型为准（Kimi 常把释义填空标成 fill_blank/short_answer）
        qtype = str(bank_q.question_type or q.get("question_type") or "").strip()
        if bank_q.question_type:
            q["question_type"] = bank_q.question_type
        expr = str(q.get("expr") or bank_q.expr or "")

        student = _collect_student_answer_blob(q) or str(q.get("student_answer") or "").strip()
        expected = bank_q.expected_answer.strip()
        if qtype == "concept_fill":
            student = _extract_concept_fill_student(expr, student, expected)

        wrong_hit = any(
            w and _common_wrong_hit(w, student)
            for w in bank_q.common_wrong
        )
        label = bank_q.lesson_label or bank_q.id
        # 仅在有固定订正文案时，且整题未命中任何正确空位时，才直接判错
        if wrong_hit and label in fixed and not bank_student_matches_expected(student, expected, qtype):
            mb_hit, mb_total, _ = _multi_blank_hit_score(expected, student)
            if _is_multi_blank_type(qtype) and mb_total >= 2 and mb_hit > 0:
                wrong_hit = False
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

        verdict = _grade_bank_answer(
            expected=expected,
            student=student,
            qtype=qtype,
            expr=expr,
        )
        if verdict is not None:
            score, status, reason = verdict
            q = _apply_ch_verdict(
                q,
                expected=expected,
                score=score,
                status=status,
                reason=reason,
            )
            q["bank_graded"] = True
            patched.append(q)
            continue

        patched.append(q)

    data = dict(data)
    data["questions"] = patched
    # 覆写后同步总评，避免仍显示 Kimi 旧评语（如「6(1)…满足」）
    if bank_patched > 0:
        wrong_labels = [
            str(q.get("lesson_label") or q.get("id") or "")
            for q in patched
            if q.get("bank_graded") and q.get("status") in ("错误", "未作答")
        ]
        if wrong_labels:
            data["weak_points"] = [
                f"{lb}需订正：请对照标准答案补全要点。"
                for lb in wrong_labels[:6]
                if lb
            ]
        else:
            data["weak_points"] = []

    data["reference_worksheet_id"] = entry.worksheet_id
    data["reference_worksheet_title"] = entry.title
    data["reference_worksheet_matched"] = True
    data["reference_match_distance"] = match.distance
    data["reference_match_confidence"] = match.confidence
    data["reference_matched_image"] = match.matched_image

    if bank_patched == 0:
        logger.warning("语文题图库：无题目命中题库题位，保留模型原始批改")
        return data

    logger.info(
        "语文题图库覆写：%d/%d 题命中题位（版面 %s）",
        bank_patched,
        len(questions),
        entry.worksheet_id,
    )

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
