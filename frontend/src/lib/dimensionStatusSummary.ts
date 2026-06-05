import type { DimensionScore, GradingResultDetail, ScoringDisplayMode } from "@/types/grading";

export type PracticeStatusBucket = "correct" | "partial" | "needsFix";

export type DimensionStatusSummary = {
  correct: number;
  partial: number;
  needsFix: number;
  total: number;
};

/** 将后端 status / 得分映射为练习模式三档 */
export function practiceBucketFromStatus(
  status?: string,
  value?: number,
  max?: number,
): PracticeStatusBucket {
  const st = String(status ?? "").trim();
  if (st === "正确") return "correct";
  if (st === "过程不规范") return "partial";
  if (st === "错误" || st === "未作答") return "needsFix";
  if (typeof value === "number" && typeof max === "number" && max > 0) {
    const ratio = value / max;
    if (ratio >= 1) return "correct";
    if (ratio > 0) return "partial";
    return "needsFix";
  }
  return "needsFix";
}

export function summarizeDimensionStatuses(dimensions: DimensionScore[]): DimensionStatusSummary {
  const summary: DimensionStatusSummary = { correct: 0, partial: 0, needsFix: 0, total: dimensions.length };
  for (const d of dimensions) {
    const bucket = practiceBucketFromStatus(d.status, d.value, d.max);
    if (bucket === "correct") summary.correct += 1;
    else if (bucket === "partial") summary.partial += 1;
    else summary.needsFix += 1;
  }
  return summary;
}

/** 批量列表 / 历史：3✓ 1△ 2✗ */
export function formatPracticeStatusBadge(summary: DimensionStatusSummary): string {
  const parts: string[] = [];
  if (summary.correct > 0) parts.push(`${summary.correct}✓`);
  if (summary.partial > 0) parts.push(`${summary.partial}△`);
  if (summary.needsFix > 0) parts.push(`${summary.needsFix}✗`);
  if (parts.length === 0) return summary.total > 0 ? `${summary.total}✓` : "—";
  return parts.join(" ");
}

/** 掌握度卡片：3 题正确 · 1 题部分正确 · 2 题需订正 */
export function formatPracticeMasteryCard(summary: DimensionStatusSummary): string {
  const parts: string[] = [];
  if (summary.correct > 0) parts.push(`${summary.correct} 题正确`);
  if (summary.partial > 0) parts.push(`${summary.partial} 题部分正确`);
  if (summary.needsFix > 0) parts.push(`${summary.needsFix} 题需订正`);
  if (parts.length === 0) return summary.total > 0 ? `${summary.total} 题已批改` : "暂无题目数据";
  return parts.join(" · ");
}

export function practiceStatusLabel(status?: string, value?: number, max?: number): string {
  const bucket = practiceBucketFromStatus(status, value, max);
  if (bucket === "correct") return "正确";
  if (bucket === "partial") return "部分正确";
  return "需订正";
}

/** 历史 / 列表：练习模式 badge，考试模式百分制 */
export function formatResultDisplayBadge(
  detail: Pick<GradingResultDetail, "scorePercent" | "dimensions">,
  mode: ScoringDisplayMode = "practice",
): string {
  if (mode === "exam") return `${detail.scorePercent}%`;
  return formatPracticeStatusBadge(summarizeDimensionStatuses(detail.dimensions));
}
