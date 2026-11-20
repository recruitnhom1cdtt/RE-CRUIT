"use client";

/** Pre-interview "points to clarify": AI reads the redacted CV; every point carries a quote verified in the CV. */
import { useEffect, useState } from "react";
import { AnswerBox } from "@/components/AnswerBox";
import { Button, Card, ErrorText, Hint } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import { ISSUE_LABEL, type ClarificationsResponse, type InterviewAnswer } from "@/lib/types";

export function Clarifications({
  runId,
  candidateId,
  answers,
  onAnswer,
}: {
  runId: string;
  candidateId: string;
  answers: Record<string, InterviewAnswer>;
  onAnswer: (a: InterviewAnswer) => void;
}) {
  const { role } = useRole();
  const [data, setData] = useState<ClarificationsResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<ClarificationsResponse>(`/api/runs/${runId}/candidates/${candidateId}/clarifications`, role)
      .then(setData)
      .catch((e: ApiError) => setError(e.message));
  }, [runId, candidateId, role]);

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      setData(await api<ClarificationsResponse>(`/api/runs/${runId}/candidates/${candidateId}/clarifications`, role, { method: "POST" }));
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card
      title={data?.generated ? `Điểm cần làm rõ trong CV (${data.items.length})` : "Điểm cần làm rõ trong CV"}
      actions={
        <Button size="sm" variant={data?.generated ? "secondary" : "primary"} onClick={generate} loading={busy}>
          {data?.generated ? "AI rà lại CV" : "AI rà CV trước phỏng vấn"}
        </Button>
      }
    >
      <ErrorText message={error} />
      {data && !data.generated ? (
        <Hint>AI tìm chỗ mơ hồ hoặc mâu thuẫn trong CV và gợi ý câu hỏi. Mỗi điểm đều kèm câu trích có thật trong CV.</Hint>
      ) : null}
      {data?.generated && data.items.length === 0 ? <Hint>Không tìm thấy điểm nào cần làm rõ.</Hint> : null}
      <ol className="space-y-3">
        {data?.items.map((it) => (
          <li key={it.id} className="rounded-xl bg-surface p-4 ring-1 ring-border">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-orange/15 px-2.5 py-0.5 text-xs font-semibold text-[#b45f06]">{ISSUE_LABEL[it.issue_type]}</span>
              <span className="text-[15px] text-foreground">{it.description}</span>
            </div>
            {it.quotes.map((q, i) => (
              <blockquote key={i} className="mb-2 border-l-4 border-navy/40 bg-background px-3 py-1.5 text-sm italic text-foreground/80">
                “{q.quote}” {q.segment_id ? <span className="not-italic text-muted">· {q.segment_id}</span> : null}
              </blockquote>
            ))}
            <p className="text-base font-medium leading-relaxed text-foreground">{it.question}</p>
            <AnswerBox
              runId={runId}
              candidateId={candidateId}
              targetType="clarification"
              targetId={it.id}
              answer={answers[`clarification:${it.id}`]}
              onChange={onAnswer}
            />
          </li>
        ))}
      </ol>
    </Card>
  );
}
