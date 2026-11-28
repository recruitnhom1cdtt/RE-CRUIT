"use client";

import { Card, Hint } from "@/components/ui";
import { EvidenceCoverage } from "@/components/EvidenceCoverage";
import type { Assessment, CandidateScore } from "@/lib/types";

/**
 * Skill-gap summary built deterministically from the per-criterion statuses (no extra LLM call):
 * strengths = supported, gaps = missing, to verify = partial / insufficient_information.
 */
export function SkillGap({ assessments, score }: { assessments: Assessment[]; score: CandidateScore }) {
  const by = (pred: (a: Assessment) => boolean) => assessments.filter(pred);
  const strengths = by((a) => a.status === "supported");
  const gaps = by((a) => a.status === "missing");
  const verify = by((a) => a.status === "partial" || a.status === "insufficient_information");
  const flagged = by((a) => score.must_have_flags.includes(a.criterion_id));

  const list = (items: Assessment[], empty: string) =>
    items.length ? (
      <ul className="list-disc space-y-0.5 pl-5">
        {items.map((a) => (
          <li key={a.criterion_id}>
            {a.name}
            {a.priority === "must_have" ? <span className="ml-1 text-xs text-muted">(bắt buộc)</span> : null}
          </li>
        ))}
      </ul>
    ) : (
      <p className="text-muted">{empty}</p>
    );

  return (
    <Card title="Phân tích khoảng trống kỹ năng (Skill Gap)">
      <div>
        <h3 className="mb-2 text-sm font-medium">Độ phủ bằng chứng theo trọng số rubric</h3>
        <EvidenceCoverage assessments={assessments} />
      </div>
      <div className="grid gap-4 text-sm md:grid-cols-3">
        <div>
          <h3 className="mb-1 font-medium text-green-800 dark:text-green-300">Điểm mạnh ({strengths.length})</h3>
          {list(strengths, "Chưa có tiêu chí nào đủ bằng chứng.")}
        </div>
        <div>
          <h3 className="mb-1 font-medium text-amber-800 dark:text-amber-300">Cần xác minh thêm ({verify.length})</h3>
          {list(verify, "Không có.")}
        </div>
        <div>
          <h3 className="mb-1 font-medium text-slate-700 dark:text-slate-300">Chưa thấy trong CV ({gaps.length})</h3>
          {list(gaps, "Không có.")}
        </div>
      </div>
      <div className="rounded-md bg-background p-3 text-sm">
        <b>Đề xuất: </b>
        {flagged.length
          ? `ưu tiên xác minh ${flagged.length} tiêu chí bắt buộc chưa đủ bằng chứng (${flagged.map((a) => a.name).join("; ")}) bằng các câu hỏi phỏng vấn gợi ý ở trên, trước khi quyết định.`
          : verify.length || gaps.length
            ? "các tiêu chí bắt buộc đều có bằng chứng; dùng câu hỏi phỏng vấn để làm rõ các mục “cần xác minh”."
            : "CV có bằng chứng cho mọi tiêu chí; phỏng vấn tập trung kiểm tra độ sâu và tính xác thực."}
      </div>
      <Hint>“Chưa thấy trong CV” chỉ nghĩa là CV chưa thể hiện, không khẳng định ứng viên thiếu năng lực đó.</Hint>
    </Card>
  );
}
