import { GradingWorkspace } from "@/components/organisms/GradingWorkspace";
import { ProtectedGradingRoute } from "@/components/organisms/ProtectedGradingRoute";

export function ChineseGradingPage() {
  return (
    <ProtectedGradingRoute>
      <GradingWorkspace
        subjectLabel="语文作业"
        uploadTitle="拖放语文作业照片或 PDF 到此处"
        uploadHint="支持 JPG / PNG / WebP / PDF；建议正对纸张、光线均匀。PDF 将逐页批改。"
        subject="chinese"
      />
    </ProtectedGradingRoute>
  );
}
