"use client";

import { useState } from "react";
import { Button, Card, ErrorText, Hint, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { CONTACT_TONE, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import { CONTACT_LABEL, type Contact } from "@/lib/types";

const STATUSES = ["approved_to_contact", "contacted", "interested", "not_interested", "no_response"] as const;

/** Contact history with one candidate (HR contacts the candidate outside the system and records it here). */
export function ContactPanel({ candidateId, jobs, contacts, onChanged, defaultJobId, fixedJob = false, inactive = false }: {
  candidateId: number;
  jobs: { id: number; title: string | null }[];
  contacts: Contact[];
  onChanged: () => void;
  defaultJobId?: number | null;
  /** Record contact for one given position only (evaluation page): hide the position selector. */
  fixedJob?: boolean;
  /** Profile restricted / archived: no new recruitment contact. */
  inactive?: boolean;
}) {
  const { role } = useRole();
  const [status, setStatus] = useState<string>("contacted");
  const [jobId, setJobId] = useState<string>(defaultJobId ? String(defaultJobId) : jobs[0] ? String(jobs[0].id) : "");
  const [channel, setChannel] = useState("");
  const [summary, setSummary] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/candidates/${candidateId}/contacts`, role, {
        method: "POST",
        body: JSON.stringify({ status, job_id: jobId ? Number(jobId) : null, channel: channel || null, summary: summary || null }),
      });
      setSummary("");
      onChanged();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Liên hệ ứng viên">
      <Hint>HR liên hệ ứng viên ngoài hệ thống (điện thoại, email…) rồi ghi lại kết quả. Đây là lịch sử để theo dõi, không phải quyết định tuyển dụng của AI.</Hint>
      {contacts.length ? (
        <ul className="space-y-2 text-sm">
          {contacts.map((c) => (
            <li key={c.id ?? c.created_at} className="flex flex-wrap items-start gap-2">
              <span className={pill(CONTACT_TONE[c.status] ?? "gray")}>{c.status_label}</span>
              <span className="min-w-0">
                {c.job_title ? <b>{c.job_title}</b> : null}
                {c.channel ? <span className="text-muted"> · {c.channel}</span> : null}
                <span className="text-muted"> · {fmtTime(c.created_at)}</span>
                {c.summary ? <span className="block text-muted">{c.summary}</span> : null}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">Chưa liên hệ lần nào.</p>
      )}
      {role === "hr" && inactive ? (
        <Hint>Hồ sơ đang bị hạn chế xử lý hoặc đã lưu trữ, nên không ghi nhận liên hệ tuyển dụng mới.</Hint>
      ) : null}
      {role === "hr" && !inactive ? (
        <div className="space-y-2 border-t border-border pt-3">
          <div className={`grid gap-3 ${fixedJob ? "sm:grid-cols-2" : "sm:grid-cols-3"}`}>
            <label className="text-sm">
              Kết quả
              <select className={inputClass} value={status} onChange={(e) => setStatus(e.target.value)}>
                {STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {CONTACT_LABEL[s]}
                  </option>
                ))}
              </select>
            </label>
            {fixedJob ? null : (
            <label className="text-sm">
              Cho vị trí
              <select className={inputClass} value={jobId} onChange={(e) => setJobId(e.target.value)}>
                <option value="">(Chung, không gắn vị trí)</option>
                {jobs.map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.title ?? `Vị trí #${j.id}`}
                  </option>
                ))}
              </select>
            </label>
            )}
            <label className="text-sm">
              Kênh
              <input className={inputClass} placeholder="Điện thoại, email…" value={channel} onChange={(e) => setChannel(e.target.value)} />
            </label>
          </div>
          <label className="block text-sm">
            Tóm tắt
            <input className={inputClass} value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Ví dụ: Ứng viên quan tâm, hẹn phỏng vấn thứ Năm" />
          </label>
          <ErrorText message={error} />
          <Button onClick={save} loading={busy}>
            Ghi nhận liên hệ
          </Button>
        </div>
      ) : null}
    </Card>
  );
}
