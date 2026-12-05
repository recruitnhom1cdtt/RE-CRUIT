"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { MiniStepper } from "@/components/Flow";
import { ConfirmButton, Card, ErrorText, Hint, Loading, PageHeader, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { nextStep as flowNext, stageOf } from "@/lib/flow";
import { JOB_TONE, fmtTime, pill } from "@/lib/format";
import { ROLE_LABELS, useRole } from "@/lib/role";
import { JOB_STATUS_LABEL, type JobStatus, type Position } from "@/lib/types";

type JobSummary = Position;
const FILTERS: (JobStatus | "all")[] = ["all", "draft", "pending_approval", "open", "paused", "closed", "cancelled"];

function flowOf(j: JobSummary) {
  return { stage: stageOf(j), step: flowNext(j) };
}

export default function JobsPageWrapper() {
  return (
    <Suspense fallback={<Loading />}>
      <JobsPage />
    </Suspense>
  );
}

function JobsPage() {
  const params = useSearchParams();
  const [filter, setFilter] = useState<JobStatus | "all">((params.get("status") as JobStatus) || "all");
  const { role } = useRole();
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");

  const load = useCallback(() => {
    api<JobSummary[]>("/api/jobs", role)
      .then(setJobs)
      .catch((e: ApiError) => {
        setJobs([]);
        setError(e.message);
      });
  }, [role]);

  useEffect(load, [load]);

  const remove = async (j: JobSummary) => {
    setError(null);
    try {
      await api(`/api/jobs/${j.id}`, role, { method: "DELETE" });
      load();
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  const term = q.trim().toLowerCase();
  const shown = (jobs ?? []).filter(
    (j) => (filter === "all" || j.status === filter) && (!term || `${j.display_title ?? j.title} ${j.department ?? ""}`.toLowerCase().includes(term)),
  );
  const countOf = (f: JobStatus | "all") => (jobs ?? []).filter((j) => f === "all" || j.status === f).length;

  return (
    <VStack gap={5}>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <PageHeader title="Nhu cầu tuyển dụng" subtitle="Mỗi vị trí đi qua: Nhu cầu & JD → Tiêu chí → Phê duyệt → Đang mở → HR chọn ứng viên từ Candidate Pool → Rà soát & liên hệ." />
        {role === "hr" ? (
          <Link href="/requisitions/new" className="skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md">
            <span>+ Tạo nhu cầu tuyển dụng</span>
          </Link>
        ) : null}
      </div>

      <ErrorText message={error} />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Lọc theo trạng thái">
          {FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              role="tab"
              aria-selected={filter === f}
              onClick={() => setFilter(f)}
              className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 transition ${filter === f ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border hover:text-navy"}`}
            >
              {f === "all" ? "Tất cả" : JOB_STATUS_LABEL[f]} <span className="tabular-nums opacity-70">{countOf(f)}</span>
            </button>
          ))}
        </div>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm theo tên vị trí, bộ phận" aria-label="Tìm vị trí" className={`${inputClass} max-w-xs`} />
      </div>

      <Card>
        {jobs === null ? (
          <Loading />
        ) : shown.length === 0 ? (
          <Hint>{jobs.length === 0 ? "Chưa có vị trí nào. Bấm “Tạo nhu cầu tuyển dụng” để bắt đầu." : "Không có vị trí nào khớp bộ lọc."}</Hint>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase tracking-wider text-muted">
                <tr>
                  <th className="py-2 pr-3 font-semibold">Vị trí</th>
                  <th className="py-2 pr-3 font-semibold">Trạng thái</th>
                  <th className="py-2 pr-3 font-semibold">Bước tiếp theo</th>
                  <th className="py-2 pr-3 text-right font-semibold">Ứng viên</th>
                  <th className="py-2 pr-3 text-right font-semibold">Đã đánh giá</th>
                  <th className="py-2 pr-3 text-right font-semibold">Đã liên hệ</th>
                  {role === "hr" ? <th className="py-2 pr-3 text-right font-semibold">Thao tác</th> : null}
                </tr>
              </thead>
              <tbody>
                {shown.map((j) => {
                  const { stage, step } = flowOf(j);
                  const ended = j.status === "closed" || j.status === "cancelled";
                  return (
                    <tr key={j.id} className="border-t border-border align-top">
                      <td className="py-3 pr-3">
                        <Link href={`/jobs/${j.id}`} className="font-semibold text-accent hover:underline">
                          {j.display_title || j.title}
                        </Link>
                        <div className="text-xs text-muted">
                          {j.department ? `${j.department} · ` : ""}{j.opened_at ? `mở từ ${fmtTime(j.opened_at)}` : `tạo ${fmtTime(j.created_at)}`}
                        </div>
                      </td>
                      <td className="py-3 pr-3">
                        <span className={pill(JOB_TONE[j.status] ?? "gray")}>{j.status_label}</span>
                        {ended ? null : (
                          <div className="mt-1">
                            <MiniStepper stage={stage} />
                          </div>
                        )}
                      </td>
                      <td className="py-3 pr-3">
                        {ended ? (
                          <span className="text-muted">–</span>
                        ) : (
                          <>
                            <span className={step.who === role ? "font-semibold text-navy" : ""}>{step.title}</span>
                            <div className="text-xs text-muted">{step.who ? `Chờ ${ROLE_LABELS[step.who]}` : "Không cần thao tác"}</div>
                          </>
                        )}
                      </td>
                      <td className="py-3 pr-3 text-right tabular-nums">
                        {j.counts.matches ? (
                          <Link href={`/jobs/${j.id}#ung-vien`} className="text-accent hover:underline">
                            {j.counts.matches}
                          </Link>
                        ) : (
                          <span className="text-muted">0</span>
                        )}
                        {j.counts.needs_hr_review ? <div className="text-xs text-orange">{j.counts.needs_hr_review} cần HR xem</div> : null}
                      </td>
                      <td className="py-3 pr-3 text-right tabular-nums">{j.counts.evaluated}</td>
                      <td className="py-3 pr-3 text-right tabular-nums">{j.counts.contacted}</td>
                      {role === "hr" ? (
                        <td className="py-3 pr-3">
                          <div className="flex items-center justify-end gap-1">
                            <Link href={`/jobs/${j.id}?sua=1`} className="rounded-md px-2.5 py-1 text-sm font-semibold text-accent hover:bg-background">
                              Sửa
                            </Link>
                            <ConfirmButton
                              size="sm"
                              variant="ghost"
                              actionVariant="destructive"
                              confirmTitle={`Xóa vị trí “${j.display_title || j.title}”?`}
                              confirmText="Xóa vĩnh viễn JD, mọi phiên bản tiêu chí, kết quả ghép và đánh giá của vị trí này. Ứng viên trong kho vẫn giữ. Không thể hoàn tác."
                              confirmLabel="Xóa vĩnh viễn"
                              onConfirm={() => remove(j)}
                            >
                              Xóa
                            </ConfirmButton>
                          </div>
                        </td>
                      ) : null}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </VStack>
  );
}
