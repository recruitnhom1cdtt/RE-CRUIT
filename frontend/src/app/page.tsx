"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ErrorText, Loading, PageHeader } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { ROLE_HINT, ROLE_LABELS, useRole } from "@/lib/role";
import type { Dashboard } from "@/lib/types";
import { fmtTime } from "@/lib/format";

function Tile({ value, label, href, tone = "navy" }: { value: number | string; label: string; href?: string; tone?: "navy" | "orange" | "red" | "green" }) {
  const color = { navy: "text-navy", orange: "text-orange", red: "text-red-600", green: "text-emerald-600" }[tone];
  const body = (
    <div className="h-full rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border transition hover:shadow-md">
      <p className={`text-3xl font-extrabold ${color}`}>{value}</p>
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
  const running = (data.events.by_status.pending ?? 0) + (data.events.by_status.running ?? 0);

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <PageHeader
          title="Tổng quan tuyển dụng"
          subtitle={
            <>
              Bạn đang ở vai trò <b className="text-navy">{ROLE_LABELS[role]}</b>. {ROLE_HINT[role]}
            </>
          }
        />
        <div className="flex flex-wrap gap-3">
          {role === "hr" ? (
            <>
              <Link href="/requisitions/new" className="skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md">
                <span>+ Mở vị trí mới</span>
              </Link>
              <Link href="/candidates" className="skew-btn navy-gradient px-5 py-2.5 text-sm text-white shadow-md">
                <span>Tải CV vào kho</span>
              </Link>
            </>
          ) : null}
          <Link href="/gioi-thieu" className="skew-btn bg-white px-5 py-2.5 text-sm text-navy shadow ring-1 ring-border">
            <span>Giới thiệu hệ thống</span>
          </Link>
        </div>
      </div>
      <ErrorText message={error} />

      <section className="space-y-3">
        <h2 className="text-lg font-bold text-navy">Việc của bạn {mine.length ? `(${mine.length})` : ""}</h2>
        {mine.length === 0 ? (
          <p className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-800 ring-1 ring-emerald-200">
            Không có việc nào đang chờ bạn. Agent vẫn tự xử lý CV mới và vị trí mới.
          </p>
        ) : (
          <ul className="grid gap-3 md:grid-cols-2">
            {mine.map((t, i) => (
              <li key={i}>
                <Link href={t.href} className="flex h-full items-start gap-3 rounded-xl border-l-4 border-orange bg-surface p-4 shadow-sm ring-1 ring-border transition hover:shadow-md">
                  <span className="brand-gradient flex h-8 min-w-8 items-center justify-center rounded-full px-2 text-sm font-bold text-white">{t.count}</span>
                  <span className="min-w-0">
                    <span className="block font-bold text-navy">{t.title}</span>
                    <span className="block text-sm text-muted">{t.text}</span>
                  </span>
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
        <h2 className="text-lg font-bold text-navy">Vị trí tuyển dụng</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Tile value={j.open ?? 0} label="Đang mở – agent đang đối sánh" href="/jobs?status=open" tone="green" />
          <Tile value={j.pending_approval ?? 0} label="Chờ Hiring Manager phê duyệt" href="/jobs?status=pending_approval" tone="orange" />
          <Tile value={j.draft ?? 0} label="Nháp – đang soạn JD và rubric" href="/jobs?status=draft" />
          <Tile value={(j.paused ?? 0) + (j.closed ?? 0) + (j.cancelled ?? 0)} label="Tạm dừng / đã đóng / đã hủy" href="/jobs" />
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold text-navy">Kho ứng viên và đối sánh</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Tile value={data.pool.total} label="Ứng viên trong kho" href={role === "hr" ? "/candidates" : undefined} />
          <Tile value={data.pool.by_status.active ?? 0} label="Hồ sơ đang hoạt động" href={role === "hr" ? "/candidates?status=active" : undefined} tone="green" />
          <Tile value={(cv.queued ?? 0) + (cv.processing ?? 0) + (cv.uploaded ?? 0)} label="CV đang chờ hoặc đang xử lý" href={role === "hr" ? "/candidates?cv_status=queued" : undefined} tone="orange" />
          <Tile value={m.evaluated ?? 0} label="Cặp ứng viên – vị trí đã đánh giá" href="/matches?status=evaluated" />
          <Tile value={m.needs_hr_review ?? 0} label="Cần HR xem (AI chưa chắc chắn)" href="/matches?status=needs_hr_review" tone="orange" />
          <Tile value={m.stale ?? 0} label="Kết quả cần đánh giá lại (CV/rubric đã đổi)" href="/matches?status=stale" />
          <Tile value={running} label="Bước tự động đang chạy" href="/workflows" />
          <Tile value={failed} label="Bước tự động bị lỗi" href="/workflows?status=failed" tone={failed ? "red" : "navy"} />
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold text-navy">Phản hồi của HR về kết quả AI</h2>
        <p className="text-sm text-muted">Chỉ dùng để theo dõi chất lượng AI. Phản hồi không tự sửa rubric, điểm hay mô hình.</p>
        {data.feedback.total === 0 ? (
          <p className="text-sm text-muted">Chưa có phản hồi nào. HR ghi phản hồi ở trang kết quả đánh giá của từng ứng viên.</p>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            <div className="space-y-2 rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
              <p className="text-sm">
                <b className="text-2xl text-navy">{Math.round((data.feedback.agree / data.feedback.total) * 100)}%</b> đồng ý với AI
                <span className="text-muted">
                  {" "}
                  ({data.feedback.agree} đồng ý, {data.feedback.disagree} không đồng ý / {data.feedback.total} phản hồi)
                </span>
              </p>
              {data.feedback.weeks.length > 1 ? (
                <ul className="space-y-1 text-xs text-muted">
                  {data.feedback.weeks.map((w) => (
                    <li key={w.week}>
                      Tuần {w.week.split("-W")[1]}/{w.week.split("-W")[0]}: {w.agree} đồng ý, {w.disagree} không đồng ý
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
            <div className="space-y-2 rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
              <p className="text-sm font-semibold text-navy">Lý do không đồng ý</p>
              {data.feedback.by_category.length === 0 ? (
                <p className="text-sm text-muted">Chưa có.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {data.feedback.by_category.map((c) => (
                    <li key={c.category}>
                      <div className="flex justify-between gap-2">
                        <span>{c.label}</span>
                        <b className="tabular-nums">{c.count}</b>
                      </div>
                      <div className="mt-1 h-1.5 rounded-full bg-background">
                        <div className="h-1.5 rounded-full bg-navy" style={{ width: `${(c.count / Math.max(1, data.feedback.disagree)) * 100}%` }} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-navy">Agent vừa làm gì</h2>
          <Link href="/workflows" className="text-sm font-semibold text-orange hover:underline">
            Xem tất cả →
          </Link>
        </div>
        {data.recent_agent_runs.length === 0 ? (
          <p className="text-sm text-muted">Chưa có lượt chạy nào.</p>
        ) : (
          <ul className="divide-y divide-border rounded-xl bg-surface shadow-sm ring-1 ring-border">
            {data.recent_agent_runs.map((r) => (
              <li key={r.id} className="flex flex-wrap items-start justify-between gap-2 px-4 py-3 text-sm">
                <span className="min-w-0">
                  <b className="text-navy">{r.agent_label}</b>
                  <span className="block text-muted">{r.error ?? r.output_summary ?? r.input_ref}</span>
                </span>
                <span className={`shrink-0 text-xs ${r.status === "failed" ? "text-red-600" : "text-muted"}`}>
                  {r.status === "failed" ? "Lỗi · " : r.status === "running" ? "Đang chạy · " : ""}
                  {fmtTime(r.created_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
