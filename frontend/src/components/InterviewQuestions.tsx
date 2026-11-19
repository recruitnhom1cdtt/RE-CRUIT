"use client";

import { useEffect, useState } from "react";
import { Button, Card, ErrorText, Hint } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { Assessment, QuestionsResponse } from "@/lib/types";

export const QUESTIONS_ANCHOR = "cau-hoi-phong-van";

export function InterviewQuestions({ runId, candidateId, assessments }: { runId: string; candidateId: string; assessments: Assessment[] }) {
  const { role } = useRole();
  const [data, setData] = useState<QuestionsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showRejected, setShowRejected] = useState(false);
  const [copied, setCopied] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const names = Object.fromEntries(assessments.map((a) => [a.criterion_id, a.name]));
  const statusOf: Record<string, string> = Object.fromEntries(assessments.map((a) => [a.criterion_id, a.status]));
  const isDeepen = (cid: string) => statusOf[cid] === "supported";

  useEffect(() => {
    setData(null);
    setError(null);
    api<QuestionsResponse>(`/api/runs/${runId}/candidates/${candidateId}/questions`, role)
      .then(setData)
      .catch((e: ApiError) => setError(e.message));
  }, [runId, candidateId, role, reloadKey]);

  const generate = async () => {
    setGenerating(true);
    setError(null);
    try {
      await api(`/api/runs/${runId}/questions`, role, { method: "POST" });
      setReloadKey((k) => k + 1);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setGenerating(false);
    }
  };

  const copyAll = async () => {
    if (!data) return;
    const text = [
      `Câu hỏi phỏng vấn gợi ý cho ${candidateId}`,
      ...data.questions.map(
        (q, i) =>
          `${i + 1}. ${q.question}\n   (${statusOf[q.criterion_id] === "supported" ? "Đào sâu" : "Xác minh"} ${q.criterion_id} ${names[q.criterion_id] ?? ""})` +
          (q.look_for ? `\n   Dấu hiệu câu trả lời tốt: ${q.look_for}` : ""),
      ),
    ].join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Không sao chép được. Hãy bôi đen và copy thủ công.");
    }
  };

  return (
    <div id={QUESTIONS_ANCHOR} className="scroll-mt-4">
      <Card
        title={data ? `Câu hỏi phỏng vấn gợi ý (${data.questions.length})` : "Câu hỏi phỏng vấn gợi ý"}
        actions={
          data && data.questions.length ? (
            <Button variant="secondary" size="sm" onClick={copyAll}>
              {copied ? "Đã sao chép" : "Sao chép tất cả câu hỏi"}
            </Button>
          ) : undefined
        }
      >
        <ErrorText message={error} />
        {!data && !error ? <Hint>Đang tải câu hỏi…</Hint> : null}
        {data && data.questions.length === 0 ? (
          <div className="space-y-2">
            <Hint>Chưa có câu hỏi cho ứng viên này (lượt chấm trước khi có tính năng mới, hoặc lần tạo câu hỏi bị lỗi).</Hint>
            {role === "hr" ? (
              <Button size="sm" onClick={generate} loading={generating}>
                Tạo câu hỏi phỏng vấn cho cả lượt
              </Button>
            ) : null}
          </div>
        ) : null}
        {data && data.questions.length ? (
          <ol className="list-decimal space-y-3 pl-5 text-sm">
            {data.questions.map((q, i) => (
              <li key={i}>
                <p>
                  <span
                    className={`mr-2 inline-block rounded px-1.5 py-0.5 align-middle text-[11px] font-semibold ${
                      isDeepen(q.criterion_id) ? "bg-navy/10 text-navy" : "bg-orange/15 text-orange"
                    }`}
                  >
                    {isDeepen(q.criterion_id) ? "Đào sâu" : "Xác minh"}
                  </span>
                  {q.question}
                </p>
                {q.look_for ? (
                  <p className="mt-1 rounded-md bg-green-50 px-2 py-1 text-xs text-green-900 dark:bg-green-950/40 dark:text-green-200">
                    <b>Dấu hiệu câu trả lời tốt:</b> {q.look_for}
                  </p>
                ) : null}
                <p className="mt-1 text-xs text-muted">
                  {isDeepen(q.criterion_id) ? "Đào sâu" : "Để xác minh"} {q.criterion_id} {names[q.criterion_id] ?? ""}
                  {q.purpose ? `. Mục đích: ${q.purpose}` : ""}
                  {q.question_bank_ref ? ` · Tham chiếu ngân hàng câu hỏi: ${q.question_bank_ref}` : ""}
                </p>
              </li>
            ))}
          </ol>
        ) : null}
        <p className="text-xs text-muted">
          “Xác minh”: tiêu chí CV chưa thể hiện đủ. “Đào sâu”: tiêu chí CV đã có bằng chứng, hỏi để kiểm chứng vai trò, mức độ và kết quả thật của ứng
          viên. Mọi câu hỏi đều qua bộ lọc an toàn: không hỏi về tuổi, giới tính, quê quán, hôn nhân hay thông tin cá nhân khác.
        </p>
        {data && data.rejected.length ? (
          <div>
            <button type="button" className="text-xs text-accent hover:underline" onClick={() => setShowRejected(!showRejected)}>
              {showRejected ? "Ẩn các câu bị loại" : `Xem ${data.rejected.length} câu bị bộ lọc an toàn loại`}
            </button>
            {showRejected ? (
              <ul className="mt-2 space-y-1 text-xs">
                {data.rejected.map((q, i) => (
                  <li key={i} className="text-muted">
                    <s>{q.question}</s> – lý do: <span className="text-red-700 dark:text-red-400">{q.guardrail_reason}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}
      </Card>
    </div>
  );
}
