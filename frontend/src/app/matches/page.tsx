"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { MatchTable } from "@/components/MatchTable";
import { Card, ErrorText, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { Match } from "@/lib/types";

const FILTERS: { key: string; label: string }[] = [
  { key: "needs_hr_review", label: "Cần HR quyết định" },
  { key: "stale", label: "Cần đánh giá lại" },
  { key: "evaluated", label: "Đã đánh giá" },
  { key: "evaluating", label: "Đang đánh giá" },
  { key: "error", label: "Lỗi" },
  { key: "", label: "Tất cả" },
];

function MatchesPage() {
  const { role } = useRole();
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "needs_hr_review");
  const [rows, setRows] = useState<Match[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<Match[]>(`/api/matches${status ? `?status=${status}` : ""}`, role)
      .then(setRows)
      .catch((e: ApiError) => setError(e.message));
  }, [role, status]);
  useEffect(load, [load]);
  useEffect(() => {
    if (!rows?.some((m) => ["queued", "matching", "evaluation_pending", "evaluating"].includes(m.status))) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [rows, load]);

  return (
    <div className="space-y-5">
      <PageHeader
        back={{ href: "/", label: "Tổng quan" }}
        title="Hàng chờ rà soát"
        subtitle="Các cặp ứng viên – vị trí cần HR xem, gộp từ mọi vị trí đang mở. Một ứng viên có thể được ghép với nhiều vị trí."
      />
      <div className="flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            onClick={() => setStatus(f.key)}
            className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 ${status === f.key ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border hover:text-navy"}`}
          >
            {f.label}
          </button>
        ))}
      </div>
      <ErrorText message={error} />
      <Card>{rows === null ? <Loading /> : <MatchTable matches={rows} onChanged={load} />}</Card>
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <MatchesPage />
    </Suspense>
  );
}
