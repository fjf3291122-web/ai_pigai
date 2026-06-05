import { useState } from "react";
import { GradingWorkspace } from "@/components/organisms/GradingWorkspace";
import { ProtectedGradingRoute } from "@/components/organisms/ProtectedGradingRoute";
import type { EnglishGradingMode } from "@/lib/gradeApi";

const MODE_CONFIG: Record<
  EnglishGradingMode,
  { label: string; uploadTitle: string; uploadHint: string; subjectLabel: string }
> = {
  essay: {
    label: "作文批改",
    subjectLabel: "英语作文",
    uploadTitle: "拖放英语作文照片到此处",
    uploadHint: "支持 JPG / PNG / WebP / BMP / GIF；建议正对纸张、光线均匀。",
  },
  workbook: {
    label: "练习册批改",
    subjectLabel: "英语练习册",
    uploadTitle: "拖放练习册 / 周周清页面照片到此处",
    uploadHint:
      "支持单词短语、句式填空、选择、完形、阅读简答、语法表格等；建议拍全一页、手写清晰。",
  },
};

export function EnglishGradingPage() {
  const [mode, setMode] = useState<EnglishGradingMode>("workbook");
  const cfg = MODE_CONFIG[mode];

  return (
    <ProtectedGradingRoute>
      <div className="flex flex-1 flex-col">
        <div className="border-b border-black/[0.06] bg-white/80 px-4 py-3 backdrop-blur-sm">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-2">
            <span className="text-caption font-bold text-ink-muted">批改类型</span>
            {(["workbook", "essay"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={[
                  "rounded-full px-4 py-1.5 text-small font-bold transition",
                  mode === m
                    ? "bg-brand text-white shadow-sm"
                    : "border border-black/[0.1] bg-white text-ink-muted hover:border-brand/30 hover:text-brand",
                ].join(" ")}
              >
                {MODE_CONFIG[m].label}
              </button>
            ))}
          </div>
        </div>
        <GradingWorkspace
          key={mode}
          subjectLabel={cfg.subjectLabel}
          uploadTitle={cfg.uploadTitle}
          uploadHint={cfg.uploadHint}
          subject="english"
          englishMode={mode}
        />
      </div>
    </ProtectedGradingRoute>
  );
}
