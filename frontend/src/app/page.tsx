"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ErrorText, Loading, PageHeader } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { ROLE_HINT, ROLE_LABELS, useRole } from "@/lib/role";
import type { Dashboard } from "@/lib/types";

/** One step of the hiring flow with its count; links to where that work is done. */
function FlowTile({ step, value, label, href, alert = false }: { step: string; value: number; label: string; href?: string; alert?: boolean }) {
  const body = (
    <div className={`h-full rounded-xl bg-surface p-4 shadow-sm ring-1 transition ${href ? "hover:shadow-md" : ""} ${alert && value ? "ring-orange/60" : "ring-border"}`}>
      <p className="text-[11px] font-bold uppercase tracking-wider text-muted">{step}</p>
      <p className={`mt-1 text-3xl font-extrabold tabular-nums ${alert && value ? "text-orange" : "text-navy"}`}>{value}</p>
      <p className="mt-1 text-sm leading-snug text-muted">{label}</p>
    </div>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

export default function DashboardPage() {
  const { role, setRole } = useRole();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<Dashboard>("/api/dashboard", role)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: ApiError) =>
        setError(e.code === "http_error" ? "Không kết nối được máy chủ (backend). Hãy bật lại backend và cơ sở dữ liệu rồi tải lại trang." : e.message),
      );
  }, [role]);

  useEffect(() => {
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [load]);

  if (error && !data) return <ErrorText message={error} />;
  if (!data) return <Loading />;

  const mine = data.tasks.filter((t) => t.who === role);
  const others = data.tasks.filter((t) => t.who !== role);
  const j = data.jobs.by_status;
  const m = data.matches.by_status;
  const cv = data.pool.cv_by_status;
  const failed = data.events.by_status.failed ?? 0;
  const hr = role === "hr";
  const uncontacted = data.tasks.find((t) => t.kind === "contact")?.count ?? 0;
  const fb = data.feedback;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <PageHeader title="Tổng quan tuyển dụng" subtitle={<>Vai trò <b className="text-navy">{ROLE_LABELS[role]}</b>. {ROLE_HINT[role]}</>} />
        {hr ? (
          <div className="flex flex-wrap gap-3">
            <Link href="/candidates" className="rounded-md px-4 py-2.5 text-sm font-semibold text-navy ring-1 ring-border hover:bg-surface">
              Tải CV vào kho
            </Link>
            <Link href="/requisitions/new" className="skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md">
              <span>+ Tạo nhu cầu tuyển dụng</span>
            </Link>
          </div>
        ) : null}
      </div>
      <ErrorText message={error} />

      <section className="space-y-3">
        <h2 className="text-lg font-bold text-navy">Việc cần bạn xử lý {mine.length ? `(${mine.length})` : ""}</h2>
        {mine.length === 0 ? (
          <p className="rounded-xl bg-surface p-4 text-sm text-muted ring-1 ring-border">Không có việc nào đang chờ bạn. Agent tự đọc và chuẩn hóa CV mới; matching chỉ chạy sau khi HR chọn ứng viên từ Candidate Pool vào vị trí.</p>
        ) : (
          <ul className="divide-y divide-border rounded-xl bg-surface shadow-sm ring-1 ring-border">
            {mine.map((t, i) => (
              <li key={i}>
                <Link href={t.href} className="flex items-center gap-3 px-4 py-3 transition hover:bg-background">
                  <span className="flex h-7 min-w-7 items-center justify-center rounded-full bg-orange/10 px-2 text-sm font-bold text-orange">{t.count}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold text-navy">{t.title}</span>
                    <span className="block truncate text-sm text-muted">{t.text}</span>
                  </span>
                  <span className="shrink-0 text-sm font-semibold text-accent">Mở →</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        {others.length ? (
          <details className="rounded-xl bg-surface p-3 text-sm ring-1 ring-border">
            <summary className="cursor-pointer font-semibold text-navy">Việc đang chờ vai trò khác ({others.length})</summary>
            <ul className="mt-2 space-y-2">
              {others.map((t, i) => (
                <li key={i} className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    <b>{t.title}</b> <span className="text-muted">· {ROLE_LABELS[t.who]}</span>
                  </span>
                  <button type="button" className="text-sm font-semibold text-orange hover:underline" onClick={() => setRole(t.who)}>
                    Chuyển sang {ROLE_LABELS[t.who]}
                  </button>
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold text-navy">Tiến độ theo quy trình</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <FlowTile step="JD & tiêu chí" value={j.draft ?? 0} label="Vị trí đang soạn JD và tiêu chí" href="/jobs?status=draft" />
          <FlowTile step="Phê duyệt" value={j.pending_approval ?? 0} label="Chờ Hiring Manager phê duyệt" href="/jobs?status=pending_approval" alert={role === "hiring_manager"} />
          <FlowTile step="Đang mở" value={j.open ?? 0} label="Vị trí đang mở, HR chọn ứng viên từ Candidate Pool" href="/jobs?status=open" />
          <FlowTile
            step="HR rà soát"
            value={(m.needs_hr_review ?? 0) + (m.stale ?? 0)}
            label="Kết quả cần HR rà soát hoặc đánh giá lại"
            href={hr ? "/matches?status=needs_hr_review" : undefined}
            alert={hr}
          />
          <FlowTile step="Liên hệ" value={uncontacted} label="Đã đánh giá, chưa ghi nhận liên hệ" href={hr ? "/contacts?status=not_contacted" : undefined} alert={hr} />
        </div>
        <p className="text-sm text-muted">
          Kho ứng viên: <b className="text-foreground">{data.pool.total}</b> hồ sơ, <b className="text-foreground">{data.pool.by_status.active ?? 0}</b> đang hoạt động
          {(cv.queued ?? 0) + (cv.processing ?? 0) + (cv.uploaded ?? 0) ? `, ${(cv.queued ?? 0) + (cv.processing ?? 0) + (cv.uploaded ?? 0)} CV đang chờ hoặc đang xử lý` : ""}
          {" · "}
          <b className="text-foreground">{m.evaluated ?? 0}</b> cặp ứng viên – vị trí đã đánh giá.
          {hr ? (
            <Link href="/candidates" className="ml-2 font-semibold text-accent hover:underline">
              Mở kho →
            </Link>
          ) : null}
        </p>
        {failed ? (
          <p className="text-sm text-red-700">
            {failed} bước tự động bị lỗi.{" "}
            <Link href="/workflows?status=failed" className="font-semibold underline">
              Xem nhật ký
            </Link>
          </p>
        ) : null}
      </section>

      {hr ? (
        <section className="space-y-3">
          <h2 className="text-lg font-bold text-navy">Chất lượng đánh giá của AI</h2>
          <div className="space-y-3 rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
            {fb.total === 0 ? (
              <p className="text-sm text-muted">Chưa có phản hồi. HR ghi đồng ý hoặc không đồng ý ở trang đánh giá của từng ứng viên.</p>
            ) : (
              <div className="grid gap-4 md:grid-cols-[auto_1fr]">
                <p className="text-sm">
                  <b className="text-3xl text-navy">{Math.round((fb.agree / fb.total) * 100)}%</b>
                  <span className="block text-muted">
                    HR đồng ý ({fb.agree}/{fb.total} phản hồi)
                  </span>
                </p>
                {fb.by_category.length ? (
                  <ul className="space-y-1.5 text-sm">
                    {fb.by_category.map((c) => (
                      <li key={c.category} className="grid grid-cols-[10rem_1fr_2rem] items-center gap-2">
                        <span className="truncate">{c.label}</span>
                        <span className="h-1.5 rounded-full bg-background">
                          <span className="block h-1.5 rounded-full bg-navy" style={{ width: `${(c.count / Math.max(1, fb.disagree)) * 100}%` }} />
                        </span>
                        <b className="text-right tabular-nums">{c.count}</b>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            )}
            <p className="text-xs text-muted">Chỉ để theo dõi. Phản hồi không tự sửa rubric, điểm hay mô hình.</p>
          </div>
        </section>
      ) : null}
    </div>
  );
}
