"use client";

import { useEffect, useState } from "react";
import { Card } from "@/components/ui";
import { api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { Assessment, QuestionsResponse } from "@/lib/types";

export function InterviewQuestions({ runId, candidateId, assessments }: { runId: string; candidateId: string; assessments: Assessment[] }) {
  const { role } = useRole();
  const [data, setData] = useState<QuestionsResponse | null>(null);
  const [showRejected, setShowRejected] = useState(false);
  const names = Object.fromEntries(assessments.map((a) => [a.criterion_id, a.name]));

  useEffect(() => {
    api<QuestionsResponse>(`/api/runs/${runId}/candidates/${candidateId}/questions`, role).then(setData).catch(() => setData(null));
  }, [runId, candidateId, role]);

  if (!data) return null;
  return (
    <Card title="Câu hỏi phỏng vấn gợi ý (Interview Copilot)">
      {data.questions.length === 0 ? (
        <p className="text-sm text-muted">Chưa có câu hỏi cho ứng viên này.</p>
      ) : (
        <ol className="list-decimal space-y-3 pl-5 text-sm">
          {data.questions.map((q, i) => (
            <li key={i}>
              <p>{q.question}</p>
              <p className="text-xs text-muted">
                Xác minh {q.criterion_id} {names[q.criterion_id] ?? ""}
                {q.purpose ? ` — ${q.purpose}` : ""}
                {q.question_bank_ref ? ` · Ngân hàng câu hỏi: ${q.question_bank_ref}` : ""}
              </p>
            </li>
          ))}
        </ol>
      )}
      <p className="mt-3 text-xs text-muted">Câu hỏi tập trung vào tiêu chí chưa có hoặc chưa đủ bằng chứng, đã qua Output Guardrail.</p>
      {data.rejected.length ? (
        <div className="mt-2">
          <button type="button" className="text-xs text-accent hover:underline" onClick={() => setShowRejected(!showRejected)}>
            {showRejected ? "Ẩn" : `Xem ${data.rejected.length} câu bị Guardrail loại`}
          </button>
          {showRejected ? (
            <ul className="mt-2 space-y-1 text-xs">
              {data.rejected.map((q, i) => (
                <li key={i} className="text-muted">
                  <s>{q.question}</s> — <span className="text-red-700 dark:text-red-400">{q.guardrail_reason}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </Card>
  );
}
