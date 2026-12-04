"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ContactPanel } from "@/components/ContactPanel";
import { Button, Card, ErrorText, Hint, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import { useRole } from "@/lib/role";
import { FEEDBACK_CATEGORY_LABEL, type Contact, type FeedbackCategory, type HRFeedback, type Match } from "@/lib/types";

type Link_ = { evaluation_id: string; stale: boolean; pool_candidate_id: number | null; candidate_code: string | null; match: Match | null; contacts: Contact[] };

/** Under an evaluation: HR agrees / disagrees (never changes rubric or score), then records contact. */
export function FeedbackPanel({ evaluationId }: { evaluationId: string }) {
  const { role } = useRole();
  const [items, setItems] = useState<HRFeedback[]>([]);
  const [link, setLink] = useState<Link_ | null>(null);
  const [agree, setAgree] = useState<boolean | null>(null);
  const [reason, setReason] = useState("");
  const [category, setCategory] = useState<FeedbackCategory | "">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<HRFeedback[]>(`/api/evaluations/${evaluationId}/feedback`, role).then(setItems).catch(() => undefined);
    api<Link_>(`/api/evaluations/${evaluationId}/link`, role).then(setLink).catch(() => undefined);
  }, [evaluationId, role]);
  useEffect(load, [load]);

  const save = async () => {
    if (agree === null) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/api/evaluations/${evaluationId}/feedback`, role, { method: "POST", body: JSON.stringify({ agree, reason: reason || null, reason_category: agree ? null : category || null }) });
      setReason("");
      setCategory("");
      setAgree(null);
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {link?.stale ? (
        <div className="rounded-xl border-l-4 border-border bg-background p-3 text-sm">
          Kết quả này dựa trên CV hoặc rubric đã có phiên bản mới hơn. Kết quả vẫn được giữ để đối chiếu; xem kết quả mới ở trang đối sánh.
        </div>
      ) : null}
      <Card title="Phản hồi của HR về đánh giá này">
        <Hint>Phản hồi được lưu để rà soát chất lượng AI. Nó không thay đổi rubric đã khóa, điểm hay mô hình.</Hint>
        {items.length ? (
          <ul className="space-y-1 text-sm">
            {items.map((f) => (
              <li key={f.id}>
                <b className={f.agree ? "text-emerald-700" : "text-red-600"}>{f.agree ? "Đồng ý" : "Không đồng ý"}</b>
                {f.reason_category_label ? <span className="ml-1 rounded bg-background px-1.5 py-0.5 text-xs ring-1 ring-border">{f.reason_category_label}</span> : null}
                {f.reason ? `: ${f.reason}` : ""}{" "}
                <span className="text-muted">
                  · {f.role === "hiring_manager" ? "Hiring Manager" : "HR"} · {fmtTime(f.created_at)}
                  {f.cv_version ? ` · CV v${f.cv_version}` : ""}
                  {f.rubric_version ? ` · rubric v${f.rubric_version}` : ""}
                </span>
              </li>
            ))}
          </ul>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button variant={agree === true ? "primary" : "secondary"} onClick={() => setAgree(true)}>
            Đồng ý với đánh giá
          </Button>
          <Button variant={agree === false ? "primary" : "secondary"} onClick={() => setAgree(false)}>
            Không đồng ý
          </Button>
        </div>
        {agree !== null ? (
          <div className="space-y-2">
            {agree === false ? (
              <fieldset className="text-sm">
                <legend className="mb-1">Loại lý do (bắt buộc)</legend>
                <div className="flex flex-wrap gap-2">
                  {(Object.keys(FEEDBACK_CATEGORY_LABEL) as FeedbackCategory[]).map((k) => (
                    <button
                      key={k}
                      type="button"
                      aria-pressed={category === k}
                      onClick={() => setCategory(k)}
                      className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 ${category === k ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border hover:text-navy"}`}
                    >
                      {FEEDBACK_CATEGORY_LABEL[k]}
                    </button>
                  ))}
                </div>
              </fieldset>
            ) : null}
            <label className="block text-sm">
              {agree ? "Ghi chú (không bắt buộc)" : "Lý do không đồng ý (bắt buộc)"}
              <textarea className={`${inputClass} min-h-[4rem]`} value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
            <ErrorText message={error} />
            <Button onClick={save} loading={busy} disabled={!agree && (!reason.trim() || !category)}>
              Lưu phản hồi
            </Button>
          </div>
        ) : null}
      </Card>
      {link?.pool_candidate_id && role === "hr" ? (
        <>
          <ContactPanel
            candidateId={link.pool_candidate_id}
            jobs={link.match ? [{ id: link.match.job_id, title: link.match.job_title }] : []}
            defaultJobId={link.match?.job_id}
            contacts={link.contacts}
            onChanged={load}
          />
          <p className="text-sm">
            <Link href={`/candidates/${link.pool_candidate_id}`} className="text-accent hover:underline">
              Xem hồ sơ {link.candidate_code} trong Kho ứng viên →
            </Link>
          </p>
        </>
      ) : null}
    </>
  );
}
