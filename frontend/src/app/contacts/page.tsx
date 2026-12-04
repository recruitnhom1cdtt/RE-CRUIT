"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Card, ErrorText, Hint, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { CONTACT_TONE, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import { CONTACT_LABEL, type Contact } from "@/lib/types";

function ContactsPage() {
  const { role } = useRole();
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [rows, setRows] = useState<Contact[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (role !== "hr") return;
    api<Contact[]>(`/api/contacts${status ? `?status=${status}` : ""}`, role)
      .then(setRows)
      .catch((e: ApiError) => setError(e.message));
  }, [role, status]);

  if (role !== "hr") return <Hint>Quản lý liên hệ ứng viên do HR thực hiện.</Hint>;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Liên hệ ứng viên"
        subtitle="Kết quả liên hệ mới nhất theo từng ứng viên và vị trí. HR liên hệ ngoài hệ thống, rồi ghi nhận ở trang đánh giá của ứng viên."
      />
      <div className="flex flex-wrap gap-2">
        {["", ...Object.keys(CONTACT_LABEL)].map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setStatus(k)}
            className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 ${status === k ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border hover:text-navy"}`}
          >
            {k ? CONTACT_LABEL[k] : "Tất cả"}
          </button>
        ))}
      </div>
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
                <th className="py-2 pr-3">Vị trí</th>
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
                  <td className="py-2 pr-3">
                    {r.job_id ? (
                      <Link href={`/jobs/${r.job_id}#ung-vien`} className="text-accent hover:underline">
                        {r.job_title}
                      </Link>
                    ) : (
                      <span className="text-muted">Chung</span>
                    )}
                  </td>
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
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <ContactsPage />
    </Suspense>
  );
}
