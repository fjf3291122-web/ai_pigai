import { practiceBucketFromStatus } from "@/lib/dimensionStatusSummary";
import type { StudyTipItem } from "@/types/grading";

function truncateExpr(expr: string, max = 52): string {
  const t = String(expr ?? "")
    .replace(/\s+/g, " ")
    .trim();
  if (!t || t === "本题") return "";
  return t.length <= max ? t : `${t.slice(0, max - 1)}…`;
}

function questionTitle(id: string, expr: string): string {
  const stem = truncateExpr(expr);
  return stem ? `第 ${id} 题 · ${stem}` : `第 ${id} 题`;
}

function pickMethod(
  qtype: string,
  expr: string,
  subject: "math" | "english" | "chinese",
  status: string,
): string | null {
  const e = expr;

  if (qtype === "choice" || /下列.*不正确|理解不正确|修改恰当|选出/.test(e)) {
    if (/语病|修改|画线/.test(e)) {
      return (
        "①找画线句主干（谁+做什么/怎么样）；②逐项查搭配不当、成分残缺、语序颠倒；③将疑错项改通顺后，选与原文意思一致且语法规范的选项。"
      );
    }
    return (
      "①先标出各选项对应段落；②回原文逐字核对，重点查绝对词（都/只/完全）、时间数量、因果是否偷换；③两项犹豫时用排除法，保留与原文矛盾最明显的一项。"
    );
  }

  if (qtype === "fill_blank" || /填空|____/.test(e)) {
    if (/段|方面|依次|层次|概括/.test(e)) {
      return (
        "①在对应段落找段首句、过渡句或并列小标题；②按题干已给出的顺序填剩余空，须用原文短语（如「候鸟迁徙的智慧」）；③忌用近义词替代（如「过程」不能代替「智慧/困难」），一空一对。"
      );
    }
    return (
      "①圈出题干里的并列结构或分类角度；②回原文按出现顺序摘关键词填空；③写完后对照原文，确认每个空都是文中的标准表述而非近义改写。"
    );
  }

  if (qtype === "short_answer" || qtype === "translation") {
    if (/说明方法|有何作用|表达效果|修辞|说明方法/.test(e)) {
      return (
        "采用「①点明方法名（如举例子）＋②引用文中具体例子（人物/事件/数据）＋③写清说明了什么特点/道理」三步作答；第三句务必扣题干关键词（如「困难」「特征」），忌只写「更有说服力、更准确」等空泛套话。"
      );
    }
    if (/探究|联系.*材料|结合.*材料|写出探究/.test(e)) {
      return (
        "①先概括选文核心（采取了什么措施/做法）；②读补充材料提取新信息；③写结果须含「措施→环境改善/伤害减少/数量增加」两层，可举「中国」实例，但勿只写宏观口号。"
      );
    }
    if (/翻译|译成/.test(e) || qtype === "translation") {
      return "口诀「留专名、换语序、扣关键词」：专有名词保留，调整语序使中文通顺，重点词与原文对应即可，不必逐字对译。";
    }
    if (/概括|主旨|中心|主要内容/.test(e)) {
      return "①先找首段、尾段及每段中心句；②用「谁+做了什么+结果怎样」一句话概括；③删去例子细节，保留核心信息。";
    }
  }

  if (subject === "english" && /单词|短语|拼写|Unit|填空/.test(e)) {
    return "①先辨词性再填形；②注意时态、单复数与固定搭配；③写完后默读一遍，检查拼写与大小写。";
  }

  if (subject === "math") {
    if (/方程|解/.test(e)) {
      return "①写「设」与等量关系；②移项合并同类项，等号两边同步运算；③代回原式验算，看左右是否相等。";
    }
    if (/应用题/.test(e)) {
      return "①提取已知与所求，可画线段图；②列式注明单位；③算出结果后写「答：」并检验是否符合题意。";
    }
    return "①列式前写清已知与所求；②按运算顺序逐步计算，每步一行；③末步结果回代或估算验算一遍。";
  }

  if (status === "未作答") {
    return "①先对清题号与答题区域；②不会也先写 1～2 个关键词或公式；③留空必失分，写出要点有机会得部分分。";
  }

  if (status === "过程不规范") {
    return "①对照参考答案补全缺失要点；②按标准答案的条目数逐条写全；③重做一次并口述检查是否漏步、漏空。";
  }

  return null;
}

const WEAK_ROUTINES: Record<string, string> = {
  信息筛选与层次概括:
    "做层次题时：先用铅笔在段首画「」标出并列方面，再按行文顺序填，每空回原文找原词，不自己概括近义词。",
  说明方法作用的具体分析:
    "说明方法题固定模板：方法名 + 「文中写了……（具体例子）」 + 「说明了……（扣题干关键词）」；写完后删去「更有说服力」等空话，换成具体说明对象。",
  文本细节辨析:
    "选择题订正：把错项与原文并排抄出，用波浪线标出矛盾处（时间/数量/因果/绝对词），下次先标再选。",
  病句辨析与修改:
    "语病题三步：缩句找主干→查搭配与残缺→读改写后的句子是否通顺；每天精练 2 道中考真题并口述病因。",
};

function weakRoutine(tag: string): string {
  if (WEAK_ROUTINES[tag]) return WEAK_ROUTINES[tag];
  if (/说明方法/.test(tag)) return WEAK_ROUTINES["说明方法作用的具体分析"]!;
  if (/层次|概括|筛选/.test(tag)) return WEAK_ROUTINES["信息筛选与层次概括"]!;
  if (/细节|辨析/.test(tag)) return WEAK_ROUTINES["文本细节辨析"]!;
  if (/病句/.test(tag)) return WEAK_ROUTINES["病句辨析与修改"]!;
  return `针对「${tag}」：找 1～2 道同类中考/单元题，先独立做再对照标准答案要点逐条模仿写一遍，并口述解题步骤。`;
}

/** 订正 Tab：按错题生成可复用的做题套路（与逐题核对错因区分） */
export function buildStudyTips(
  questions: Array<Record<string, unknown>>,
  dims: Array<{ status?: string; questionType?: string; label?: string; value?: number; max?: number }>,
  weakTags: string[],
  subjectHint: "math" | "english" | "chinese" = "math",
): StudyTipItem[] {
  const tips: StudyTipItem[] = [];
  const seen = new Set<string>();

  const add = (item: StudyTipItem) => {
    const key = `${item.kind ?? "question"}:${item.title}:${item.method}`;
    if (seen.has(key)) return;
    seen.add(key);
    tips.push(item);
  };

  questions.forEach((q, i) => {
    const dim = dims[i];
    const st = String(q.status ?? dim?.status ?? "").trim();
    if (st === "正确" || practiceBucketFromStatus(st, dim?.value, dim?.max) === "correct") return;

    const qtype = String(q.question_type ?? dim?.questionType ?? "").trim();
    const expr = String(q.expr ?? dim?.label ?? "").replace(/^第\s*\d+\s*题\s*[·.]?\s*/, "");
    const id = String(q.id ?? q.lesson_label ?? i + 1);
    const method = pickMethod(qtype, expr, subjectHint, st);

    if (method) {
      add({
        kind: "question",
        title: questionTitle(id, expr),
        method,
      });
    }
  });

  weakTags.slice(0, 3).forEach((tag) => {
    add({
      kind: "weak",
      title: `薄弱点 · ${tag}`,
      method: weakRoutine(tag),
    });
  });

  if (tips.length === 0) {
    add({
      kind: "general",
      title: "巩固建议",
      method: "本次整体较好，可把本次错题涉及题型各练 1 道，按「方法与套路」里的步骤独立完成后再对照答案。",
    });
  }

  return tips.slice(0, 12);
}

export function buildEnglishEssayStudyTips(
  errors: Array<Record<string, unknown>>,
  weakTags: string[],
): StudyTipItem[] {
  const tips: StudyTipItem[] = [];
  const seen = new Set<string>();

  const add = (title: string, method: string, kind: StudyTipItem["kind"] = "general") => {
    const key = `${title}:${method}`;
    if (seen.has(key)) return;
    seen.add(key);
    tips.push({ title, method, kind });
  };

  const tags = errors.map((e) => String(e.tag ?? "").trim()).filter(Boolean);
  if (tags.some((t) => /语法|时态|主谓|一致/.test(t))) {
    add(
      "语法运用",
      "写完每句后回查：主谓一致、时态统一、冠词 a/an/the；改错时把整句读两遍，第三人称单数与过去时是高频失分点。",
      "weak",
    );
  }
  if (tags.some((t) => /拼写|词汇|用词/.test(t))) {
    add(
      "词汇拼写",
      "易混词先查词典确认词性，再检查固定搭配；写完后从左到右通读全文，专找拼写与大小写错误。",
      "weak",
    );
  }
  if (tags.some((t) => /结构|段落|衔接/.test(t))) {
    add(
      "篇章结构",
      "段首写主题句，段间用 however / besides / in addition 衔接，结尾用 in conclusion 回扣题目三个要点。",
      "weak",
    );
  }
  if (errors.length > 0 && tips.length === 0) {
    add(
      "句子改写",
      "对照批改中的「原句→改句」逐条模仿正确写法，同类句式再仿写 2 句并朗读，形成肌肉记忆。",
      "question",
    );
  }
  weakTags.slice(0, 3).forEach((w) => {
    add(`薄弱点 · ${w}`, `积累与「${w}」相关的 3 个例句并背诵，下次写作在第二段主动使用其中 1 句。`, "weak");
  });
  if (tips.length === 0) {
    add("巩固建议", "保持现有亮点，重点练习本次常错句式并朗读改后句子。", "general");
  }
  return tips.slice(0, 10);
}

/** 兼容旧版 string[] 缓存 */
export function normalizeStudyTips(raw: StudyTipItem[] | string[] | undefined): StudyTipItem[] {
  if (!raw?.length) return [];
  if (typeof raw[0] === "object" && raw[0] !== null && "method" in raw[0]) {
    return raw as StudyTipItem[];
  }
  return (raw as string[]).map((line, i) => {
    const m = line.match(/^第\s*(\d+)\s*题[（(][^）)]+[）)]\s*[：:]\s*(.+)$/);
    if (m) {
      return { kind: "question" as const, title: `第 ${m[1]} 题`, method: m[2]! };
    }
    return { kind: "general" as const, title: `建议 ${i + 1}`, method: line };
  });
}
