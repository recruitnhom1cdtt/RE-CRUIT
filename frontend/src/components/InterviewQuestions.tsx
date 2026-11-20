"use client";

import { useEffect, useState } from "react";
import { AnswerBox } from "@/components/AnswerBox";
import { Button, Card, ErrorText, Hint } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { Assessment, InterviewAnswer, QuestionsResponse } from "@/lib/types";

export const QUESTIONS_ANCHOR = "cau-hoi-phong-van";

export function InterviewQuestions({
  runId,
  candidateId,
  assessments,
  answers,
  onAnswer,
  summary,
}: {
  runId: string;
  candidateId: string;
  assessments: Assessment[];
  answers: Record<string, InterviewAnswer>;
  onAnswer: (a: InterviewAnswer) => void;
  summary: { rated: number; average: number | null };
}) {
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
          <div className="flex flex-wrap items-center gap-3">
            {summary.rated ? (
              <span className="rounded-full bg-navy px-3 py-1 text-sm font-semibold text-white">
                Điểm phỏng vấn {summary.average?.toFixed(1)}/5 · {summary.rated} câu
              </span>
            ) : null}
            {data && data.questions.length ? (
              <Button variant="secondary" size="sm" onClick={copyAll}>
                {copied ? "Đã sao chép" : "Sao chép tất cả câu hỏi"}
              </Button>
            ) : null}
          </div>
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
          <ol className="space-y-3">
            {data.questions.map((q, i) => (
              <li key={i} className="rounded-xl bg-surface p-4 ring-1 ring-border">
                <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
                  <span className="flex h-7 w-7 items-center justify-center rounded-full bg-navy text-sm font-bold text-white">{i + 1}</span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      isDeepen(q.criterion_id) ? "bg-navy/10 text-navy" : "bg-orange/15 text-[#b45f06]"
                    }`}
                    title={isDeepen(q.criterion_id) ? "Kiểm chứng điều CV đã nêu" : "Tiêu chí CV chưa thể hiện đủ"}
                  >
                    {isDeepen(q.criterion_id) ? "Đào sâu" : "Xác minh"}
                  </span>
                  <span className="text-muted" title={q.purpose || undefined}>
                    {q.criterion_id} · {names[q.criterion_id] ?? ""}
                  </span>
                </div>
                <p className="text-base font-medium leading-relaxed text-foreground">{q.question}</p>
                {q.look_for ? (
                  <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm leading-relaxed text-emerald-900">
                    <b>Câu trả lời tốt:</b> {q.look_for}
                  </p>
                ) : null}
                <AnswerBox
                  runId={runId}
                  candidateId={candidateId}
                  targetType="question"
                  targetId={q.id}
                  answer={answers[`question:${q.id}`]}
                  onChange={onAnswer}
                />
              </li>
            ))}
          </ol>
        ) : null}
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
