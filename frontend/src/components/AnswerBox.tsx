"use client";

/**
 * Interview notes for one question + AI evaluation. The AI judges each answer signal with a quote from
 * the notes (validated by the backend), the 1-5 suggestion is computed by Python, and the interviewer
 * sets the final rating.
 */
import { useEffect, useState } from "react";
import { Button, ErrorText, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { InterviewAnswer } from "@/lib/types";

export function AnswerBox({
  runId,
  candidateId,
  targetType,
  targetId,
  answer,
  onChange,
}: {
  runId: string;
  candidateId: string;
  targetType: "question" | "clarification";
  targetId: number;
  answer?: InterviewAnswer;
  onChange: (a: InterviewAnswer) => void;
}) {
  const { role } = useRole();
  const [open, setOpen] = useState(!!answer);
  const [notes, setNotes] = useState(answer?.notes ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (answer) {
      setOpen(true);
      setNotes(answer.notes);
    }
  }, [answer]);

  const evaluate = async () => {
    setBusy(true);
    setError(null);
    try {
      const a = await api<InterviewAnswer>(`/api/runs/${runId}/candidates/${candidateId}/answers`, role, {
        method: "POST",
        body: JSON.stringify({ target_type: targetType, target_id: targetId, notes }),
      });
      onChange(a);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const rate = async (rating: number | null) => {
    if (!answer) return;
    setError(null);
    try {
      const a = await api<InterviewAnswer>(`/api/runs/${runId}/candidates/${candidateId}/answers/${answer.id}/rating`, role, {
        method: "PUT",
        body: JSON.stringify({ rating }),
      });
      onChange(a);
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="mt-3 text-sm font-semibold text-accent hover:underline">
        + Ghi câu trả lời và để AI đánh giá
      </button>
    );
  }

  const met = answer?.signals.filter((s) => s.met).length ?? 0;
  return (
    <div className="mt-3 space-y-3 border-t border-border pt-3">
      <textarea
        className={inputClass}
        rows={3}
        maxLength={4000}
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        placeholder="Ghi tóm tắt câu trả lời của ứng viên: ví dụ đã kể, phần việc của bản thân, kết quả…"
        aria-label="Ghi chú câu trả lời"
      />
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" onClick={evaluate} loading={busy} disabled={notes.trim().length < 20}>
          {answer ? "AI đánh giá lại" : "AI đánh giá câu trả lời"}
        </Button>
        <span className="text-sm text-muted">Thông tin cá nhân trong ghi chú được che trước khi gửi cho AI.</span>
      </div>
      <ErrorText message={error} />

      {answer ? (
        <div className="space-y-3">
          <ul className="space-y-2">
            {answer.signals.map((s, i) => (
              <li key={i} className="flex gap-2.5 text-[15px]">
                <span
                  className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white ${
                    s.met ? "bg-emerald-600" : "bg-slate-300"
                  }`}
                  aria-label={s.met ? "Đạt" : "Chưa đạt"}
                >
                  {s.met ? "✓" : "–"}
                </span>
                <div>
                  <p className={s.met ? "font-medium text-foreground" : "text-muted"}>{s.signal}</p>
                  {s.quote ? <p className="text-sm italic text-emerald-800">“{s.quote}”</p> : null}
                  {!s.met && s.reason ? <p className="text-sm text-muted">{s.reason}</p> : null}
                </div>
              </li>
            ))}
          </ul>

          {answer.follow_up ? (
            <div className="rounded-lg bg-orange/10 px-3 py-2 text-[15px]">
              <span className="font-semibold text-[#b45f06]">Hỏi tiếp: </span>
              {answer.follow_up}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center gap-3 rounded-lg bg-background px-3 py-2">
            <span className="text-sm text-muted">
              Hệ thống gợi ý <b className="text-navy">{answer.suggested_rating ?? "–"}/5</b> ({met}/{answer.signals.length} dấu hiệu đạt)
            </span>
            <span className="text-sm font-semibold text-navy">Điểm của bạn:</span>
            <div className="flex gap-1" role="radiogroup" aria-label="Điểm phỏng vấn">
              {[1, 2, 3, 4, 5].map((n) => (
                <button
                  key={n}
                  type="button"
                  role="radio"
                  aria-checked={answer.human_rating === n}
                  onClick={() => rate(answer.human_rating === n ? null : n)}
                  className={`h-8 w-8 rounded-md text-sm font-bold ring-1 transition ${
                    answer.human_rating === n ? "bg-navy text-white ring-navy" : "bg-surface text-navy ring-border hover:ring-navy"
                  }`}
                >
                  {n}
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
