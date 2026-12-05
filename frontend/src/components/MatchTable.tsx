"use client";

import { SpecialCheckChip } from "@/components/SpecialRequirements";
import Link from "next/link";
import { useState } from "react";
import { Button, ErrorText, Hint } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { CONTACT_TONE, MATCH_TONE, fmtScore, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import { CONTACT_LABEL, type Match } from "@/lib/types";

/** Candidate × position pairs: why the agent matched them, the evaluation and the contact state. */
export function MatchTable({ matches, showJob = true, showCandidate = true, onChanged, removable = false, selected, onToggle, empty }: {
  matches: Match[];
  showJob?: boolean;
  showCandidate?: boolean;
  onChanged?: () => void;
  /** HR can take a candidate off the position (the profile stays in the pool). */
  removable?: boolean;
  /** Checkboxes for selective re-evaluation. */
  selected?: number[];
  onToggle?: (m: Match) => void;
  empty?: string;
}) {
  const { role } = useRole();
  const [open, setOpen] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hideNone, setHideNone] = useState(true);

  const evaluate = async (m: Match) => {
    setBusy(m.id);
    setError(null);
    try {
      await api(`/api/matches/${m.id}/evaluate`, role, { method: "POST" });
      onChanged?.();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  const remove = async (m: Match) => {
    setBusy(m.id);
    setError(null);
    try {
      await api(`/api/jobs/${m.job_id}/candidates/${m.pool_candidate_id}`, role, { method: "DELETE" });
      onChanged?.();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  const shown = matches.filter((m) => !hideNone || m.status !== "not_matched");
  const hidden = matches.length - shown.length;
  if (matches.length === 0) return <Hint>{empty ?? "Chưa có cặp ứng viên – vị trí nào."}</Hint>;

  return (
    <div className="space-y-2">
      <ErrorText message={error} />
      {hidden || !hideNone ? (
        <label className="flex items-center gap-1.5 text-sm">
          <input type="checkbox" checked={hideNone} onChange={(e) => setHideNone(e.target.checked)} />
          Ẩn các cặp AI thấy không phù hợp ({matches.filter((m) => m.status === "not_matched").length})
        </label>
      ) : null}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-muted">
            <tr>
              {onToggle ? <th className="w-6 py-2 pr-2" /> : null}
              {showCandidate ? <th className="py-2 pr-3">Ứng viên</th> : null}
              {showJob ? <th className="py-2 pr-3">Vị trí</th> : null}
              <th className="py-2 pr-3">Trạng thái</th>
              <th className="py-2 pr-3">Lý do ghép (AI)</th>
              <th className="py-2 pr-3 text-right">Điểm</th>
              <th className="py-2 pr-3">Liên hệ</th>
              <th className="py-2 pr-3" />
            </tr>
          </thead>
          <tbody>
            {shown.map((m) => {
              const ev = m.evaluation;
              return (
                <tr key={m.id} className="border-t border-border align-top">
                  {onToggle ? (
                    <td className="py-2 pr-2">
                      <input type="checkbox" aria-label={`Chọn ${m.candidate_code}`} checked={selected?.includes(m.id) ?? false}
                        disabled={!["stale", "error", "needs_hr_review", "not_matched", "evaluated"].includes(m.status) || m.job_status !== "open"}
                        onChange={() => onToggle(m)} />
                    </td>
                  ) : null}
                  {showCandidate ? (
                    <td className="py-2 pr-3">
                      {role === "hr" ? (
                        <Link href={`/candidates/${m.pool_candidate_id}`} className="font-medium text-accent hover:underline">
                          {m.candidate_name || m.candidate_code}
                        </Link>
                      ) : (
                        <span className="font-medium">{m.candidate_name || m.candidate_code}</span>
                      )}
                      <div className="font-mono text-xs text-muted">{m.candidate_code}</div>
                    </td>
                  ) : null}
                  {showJob ? (
                    <td className="py-2 pr-3">
                      <Link href={`/jobs/${m.job_id}#ung-vien`} className="text-accent hover:underline">
                        {m.job_title ?? `Vị trí #${m.job_id}`}
                      </Link>
                    </td>
                  ) : null}
                  <td className="py-2 pr-3">
                    <span className={pill(MATCH_TONE[m.status] ?? "gray")}>{m.status_label}</span>
                    {m.evaluation_status && m.evaluation_status !== "not_started" && m.status_label !== m.evaluation_status_label ? (
                      <div className="mt-1 text-xs">Đánh giá: {m.evaluation_status_label}</div>
                    ) : null}
                    <div className="mt-1 text-xs text-muted">
                      {m.selection_source === "hr_selected" ? `HR chọn${m.selected_at ? ` ${fmtTime(m.selected_at)}` : ""}` : m.origin_label}
                      {m.cv_version ? ` · CV v${m.cv_version}` : ""}
                      {m.rubric_version ? ` · rubric v${m.rubric_version}` : ""}
                    </div>
                    {m.error ? <div className="mt-1 text-xs text-red-600">{m.error}</div> : null}
                  </td>
                  <td className="max-w-sm py-2 pr-3">
                    {m.fit_label ? <b className={m.fit === "good" ? "text-emerald-700" : m.fit === "partial" ? "text-orange" : "text-muted"}>{m.fit_label}</b> : null}
                    {m.similarity !== null && m.similarity !== undefined ? (
                      <span className="ml-2 text-xs text-muted" title="Chỉ dùng để tìm và xếp thứ tự ứng viên; không phải xác suất trúng tuyển, không phải điểm đánh giá.">
                        độ tương đồng {m.similarity.toFixed(2)}
                      </span>
                    ) : null}
                    {m.special_check ? <SpecialCheckChip check={m.special_check} /> : null}
                    {m.reason ? <p className="text-muted">{open === m.id ? m.reason : m.reason.slice(0, 140) + (m.reason.length > 140 ? "…" : "")}</p> : null}
                    {m.quotes.length ? (
                      <button type="button" className="text-xs text-accent hover:underline" onClick={() => setOpen(open === m.id ? null : m.id)}>
                        {open === m.id ? "Ẩn trích dẫn" : `${m.quotes.length} trích dẫn từ CV`}
                      </button>
                    ) : null}
                    {open === m.id ? (
                      <ul className="mt-1 space-y-1">
                        {m.quotes.map((q, i) => (
                          <li key={i} className="border-l-2 border-orange bg-orange/5 px-2 py-1 text-xs italic">“{q.quote}”</li>
                        ))}
                      </ul>
                    ) : null}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums">
                    {ev && ev.total_score !== null ? (
                      <Link href={`/runs/${ev.run_id}/candidates/${ev.id}`} className="font-bold text-accent hover:underline">
                        {fmtScore(ev.total_score)}
                      </Link>
                    ) : (
                      <span className="text-muted">–</span>
                    )}
                    {ev?.must_have_missing.length ? <div className="text-xs text-orange">⚑ {ev.must_have_missing.length} must-have thiếu</div> : null}
                    {ev?.stale ? <div className="text-xs text-muted">kết quả cũ</div> : null}
                    {ev?.feedback ? (
                      <div className={`text-xs ${ev.feedback.agree ? "text-emerald-700" : "text-red-600"}`}>HR {ev.feedback.agree ? "đồng ý" : "không đồng ý"}</div>
                    ) : null}
                  </td>
                  <td className="py-2 pr-3">
                    {m.contact ? (
                      <span className={pill(CONTACT_TONE[m.contact.status] ?? "gray")}>{CONTACT_LABEL[m.contact.status] ?? m.contact.status}</span>
                    ) : (
                      <span className="text-xs text-muted">Chưa liên hệ</span>
                    )}
                  </td>
                  <td className="py-2 pr-3 text-right">
                    {role === "hr" && ["needs_hr_review", "stale", "error", "not_matched"].includes(m.status) && m.job_status === "open" ? (
                      <Button size="sm" variant={m.status === "needs_hr_review" ? "primary" : "secondary"} loading={busy === m.id} onClick={() => evaluate(m)}>
                        {m.status === "stale" ? "Đánh giá lại" : "Đánh giá chi tiết"}
                      </Button>
                    ) : null}
                    {ev && ev.total_score !== null ? (
                      <Link href={`/runs/${ev.run_id}/candidates/${ev.id}`} className="block text-xs font-semibold text-accent hover:underline">
                        Xem đánh giá →
                      </Link>
                    ) : null}
                    {removable && role === "hr" && !["matching", "evaluating"].includes(m.status) ? (
                      <button type="button" disabled={busy === m.id} onClick={() => remove(m)}
                        className="mt-1 block w-full text-right text-xs text-muted hover:text-red-600 hover:underline"
                        title="Bỏ ứng viên khỏi vị trí này. Hồ sơ vẫn ở Candidate Pool; kết quả cũ vẫn được lưu.">
                        Bỏ khỏi vị trí
                      </button>
                    ) : null}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
