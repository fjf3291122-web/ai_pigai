import { useState } from "react";
import { ChevronDown, ChevronRight, Scale } from "lucide-react";
import { CUTE_ICON } from "@/components/atoms/cuteIcon";
import { ScoreRing } from "@/components/atoms/ScoreRing";
import {
  formatPracticeMasteryCard,
  summarizeDimensionStatuses,
  type DimensionStatusSummary,
} from "@/lib/dimensionStatusSummary";
import type { DimensionScore, ScoringDisplayMode } from "@/types/grading";

type ScoreResultHeroProps = {
  scorePercent: number;
  scoringMode?: ScoringDisplayMode;
  dimensions?: DimensionScore[];
  onOpenScoringStrategy?: () => void;
  scaledScoreDisplay?: number | null;
  scaleMax?: number;
  scaleMaxInput?: string;
  onScaleMaxInputChange?: (value: string) => void;
};

const scoreNumClass =
  "font-bold tabular-nums tracking-tight text-[#51c527] [font-variant-numeric:tabular-nums]";

const scorePanelClass =
  "rounded-xl border border-white/35 bg-gradient-to-br from-white/35 via-[#f4fcf0]/28 to-[#eaf6e4]/22 px-3 py-5 shadow-[inset_0_1px_0_rgba(255,255,255,0.45)] backdrop-blur-md sm:px-6 sm:py-6";

const scoreLabelClass =
  "mb-3 inline-flex rounded-full border border-[#51c527]/10 bg-white/35 px-3 py-1 text-caption font-medium text-ink-muted shadow-sm ring-1 ring-white/30 backdrop-blur-sm";

function PracticeMasteryHero({ summary }: { summary: DimensionStatusSummary }) {
  const cardText = formatPracticeMasteryCard(summary);
  return (
    <div className={scorePanelClass} role="group" aria-label={`掌握度：${cardText}`}>
      <p className={scoreLabelClass}>掌握度</p>
      <p className="text-center text-lg font-extrabold leading-snug text-ink sm:text-xl">{cardText}</p>
      <div className="mt-4 flex flex-wrap items-center justify-center gap-3 text-caption font-semibold">
        {summary.correct > 0 ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-600/10 px-3 py-1 text-emerald-800">
            <span className="font-black text-emerald-700">✓</span> 正确 {summary.correct}
          </span>
        ) : null}
        {summary.partial > 0 ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 px-3 py-1 text-amber-900">
            <span className="font-black text-amber-700">△</span> 部分正确 {summary.partial}
          </span>
        ) : null}
        {summary.needsFix > 0 ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-red-500/10 px-3 py-1 text-red-900">
            <span className="font-black text-red-600">✗</span> 需订正 {summary.needsFix}
          </span>
        ) : null}
      </div>
    </div>
  );
}

/** 综合得分 + 得分率（考试模式）或掌握度卡片（练习模式） */
export function ScoreResultHero({
  scorePercent,
  scoringMode = "exam",
  dimensions = [],
  onOpenScoringStrategy,
  scaledScoreDisplay,
  scaleMax = 100,
  scaleMaxInput = "100",
  onScaleMaxInputChange,
}: ScoreResultHeroProps) {
  const [scaleOpen, setScaleOpen] = useState(false);
  const clamped = Math.min(100, Math.max(0, scorePercent));
  const showScale = typeof scaledScoreDisplay === "number" && scaleMax > 0 && scaleMax !== 100;
  const scaled = showScale ? Math.round(scaledScoreDisplay! * 10) / 10 : null;
  const showScaleControls = Boolean(onScaleMaxInputChange) && scoringMode === "exam";
  const practiceSummary = summarizeDimensionStatuses(dimensions);
  const isPractice = scoringMode === "practice";

  return (
    <article className="glass-tint overflow-hidden rounded-2xl">
      <div className="flex items-center justify-between gap-3 border-b border-white/35 px-4 py-3 sm:px-5">
        <span className="text-caption font-medium text-ink-muted">本次批改</span>
        {onOpenScoringStrategy ? (
          <button
            type="button"
            onClick={onOpenScoringStrategy}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/40 bg-white/30 px-2.5 py-1.5 text-caption font-semibold text-[#51c527] backdrop-blur-sm transition hover:bg-white/45"
            aria-label="打开给分策略说明"
          >
            <Scale className="h-3.5 w-3.5" {...CUTE_ICON} aria-hidden />
            给分策略
          </button>
        ) : null}
      </div>

      <div className="px-4 py-5 sm:px-5 sm:py-6">
        {isPractice ? (
          <PracticeMasteryHero summary={practiceSummary} />
        ) : (
          <div
            className={scorePanelClass}
            role="group"
            aria-label={`综合得分 ${clamped} 分，满分 100 分；得分率 ${clamped}%`}
          >
            <div className="flex items-center">
              <div className="flex min-w-0 flex-1 flex-col items-center text-center">
                <p className={scoreLabelClass}>综合得分</p>
                <div className="flex h-[5.25rem] items-center justify-center">
                  <p className={`text-5xl leading-none sm:text-[3.25rem] ${scoreNumClass}`}>
                    {clamped}
                    <span className="ml-1 text-xl font-semibold text-ink-muted/70 sm:text-2xl">/ 100</span>
                  </p>
                </div>
                {showScale && scaled != null ? (
                  <p className="mt-2 text-[0.65rem] text-ink-muted">
                    换算 <span className="font-semibold text-[#51c527]">{scaled}</span> / {scaleMax}
                  </p>
                ) : null}
              </div>

              <div
                className="mx-4 h-20 w-px shrink-0 bg-gradient-to-b from-transparent via-[#51c527]/35 to-transparent sm:mx-6"
                role="separator"
                aria-hidden
              />

              <div className="flex min-w-0 flex-1 flex-col items-center text-center">
                <p className={scoreLabelClass}>得分率</p>
                <div className="relative flex h-[5.25rem] w-[5.25rem] items-center justify-center">
                  <ScoreRing percent={clamped} size={84} />
                  <div
                    className={`absolute inset-0 flex items-center justify-center text-2xl sm:text-[1.65rem] ${scoreNumClass}`}
                  >
                    {clamped}
                    <span className="text-base font-semibold text-[#51c527]/80">%</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {showScaleControls ? (
          <div className="mt-4 border-t border-black/[0.05] pt-3">
            <button
              type="button"
              onClick={() => setScaleOpen((v) => !v)}
              className="flex w-full items-center gap-2 text-left text-caption text-ink-muted transition hover:text-ink"
              aria-expanded={scaleOpen}
            >
              {scaleOpen ? (
                <ChevronDown className="h-4 w-4 shrink-0 text-[#51c527]" {...CUTE_ICON} aria-hidden />
              ) : (
                <ChevronRight className="h-4 w-4 shrink-0 text-[#51c527]" {...CUTE_ICON} aria-hidden />
              )}
              <span>
                <span className="font-semibold text-ink">换算满分</span>
                <span className="ml-1.5 text-ink-muted">
                  {scaleOpen ? "收起" : "卷面满分不是 100 时可设置"}
                </span>
              </span>
            </button>
            {scaleOpen ? (
              <div className="mt-2 rounded-lg border border-white/40 bg-white/35 p-3 backdrop-blur-sm">
                <label className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-3">
                  <span className="text-caption font-medium text-ink-muted">卷面满分</span>
                  <input
                    type="number"
                    inputMode="decimal"
                    min={1}
                    max={1000}
                    step={0.5}
                    value={scaleMaxInput}
                    onChange={(e) => onScaleMaxInputChange?.(e.target.value)}
                    className="w-24 rounded-lg border border-black/[0.1] px-2 py-1.5 text-center text-small font-bold tabular-nums outline-none focus:border-[#51c527]/50 focus:ring-2 focus:ring-[#51c527]/20"
                    aria-label="卷面满分"
                  />
                </label>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </article>
  );
}
