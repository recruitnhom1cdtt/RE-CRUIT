"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, ErrorText, Hint, Loading } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { CONTACT_TONE, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import type { Contact } from "@/lib/types";

/** Latest contact state per candidate x position (optionally one position). HR only. */
export function ContactsList({ status = "", jobId, showJob = true }: { status?: string; jobId?: number; showJob?: boolean }) {
  const { role } = useRole();
  const [rows, setRows] = useState<Contact[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (role !== "hr") return;
    const qs = new URLSearchParams();
    if (status) qs.set("status", status);
    if (jobId) qs.set("job_id", String(jobId));
    api<Contact[]>(`/api/contacts?${qs}`, role)
      .then(setRows)
      .catch((e: ApiError) => setError(e.message));
  }, [role, status, jobId]);

  if (role !== "hr") return <Hint>Quản lý liên hệ ứng viên do HR thực hiện.</Hint>;

  return (
    <>
      <ErrorText message={error} />
      <Card>
        {rows === null ? (
          <Loading />
        ) : rows.length === 0 ? (
          <Hint>Không có dòng nào.</Hint>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-muted">
              <tr>
                <th className="py-2 pr-3">Ứng viên</th>
                {showJob ? <th className="py-2 pr-3">Vị trí</th> : null}
                <th className="py-2 pr-3">Trạng thái</th>
                <th className="py-2 pr-3">Ghi chú</th>
                <th className="py-2 pr-3">Thời gian</th>
                <th className="py-2 pr-3" />
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={`${r.pool_candidate_id}-${r.job_id}-${i}`} className="border-t border-border align-top">
                  <td className="py-2 pr-3">
                    <Link href={`/candidates/${r.pool_candidate_id}`} className="font-medium text-accent hover:underline">
                      {r.candidate_name || r.candidate_code}
                    </Link>
                    <div className="font-mono text-xs text-muted">{r.candidate_code}</div>
                  </td>
                  {showJob ? (
                  <td className="py-2 pr-3">
                      {r.job_id ? (
                        <Link href={`/jobs/${r.job_id}#ung-vien`} className="text-accent hover:underline">
                          {r.job_title}
                        </Link>
                      ) : (
                        <span className="text-muted">Chung</span>
                      )}
                    </td>
                  ) : null}
                  <td className="py-2 pr-3">
                    <span className={pill(CONTACT_TONE[r.status] ?? "gray")}>{r.status_label}</span>
                  </td>
                  <td className="py-2 pr-3 text-muted">
                    {[r.channel, r.summary].filter(Boolean).join(" · ") || (r.status === "not_contacted" ? "Đã đánh giá, chưa liên hệ" : "–")}
                  </td>
                  <td className="py-2 pr-3 text-xs text-muted">{fmtTime(r.contacted_at ?? r.created_at)}</td>
                  <td className="py-2 pr-3 text-right">
                    {r.evaluation_href ? (
                      <Link href={r.evaluation_href} className="whitespace-nowrap text-xs font-semibold text-accent hover:underline">
                        {r.status === "not_contacted" ? "Xem và ghi liên hệ →" : "Xem đánh giá →"}
                      </Link>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  );
}
