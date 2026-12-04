"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { VStack } from "@astryxdesign/core/VStack";
import { MiniStepper } from "@/components/Flow";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, fileInputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { nextStep as flowNext, stageOf } from "@/lib/flow";
import { JOB_TONE, fmtTime, pill } from "@/lib/format";
import { ROLE_LABELS, useRole } from "@/lib/role";
import { JOB_STATUS_LABEL, type JobStatus, type Position } from "@/lib/types";

type JobSummary = Position;
const FILTERS: (JobStatus | "all")[] = ["all", "draft", "pending_approval", "open", "paused", "closed", "cancelled"];

/** JDs uploaded from this browser, so a tester can tell their own uploads apart in the shared trial. */
const MINE_KEY = "recruit.myJobs";
function loadMine(): number[] {
  try {
    return JSON.parse(window.localStorage.getItem(MINE_KEY) ?? "[]") as number[];
  } catch {
    return [];
  }
}
function rememberMine(id: number) {
  try {
    window.localStorage.setItem(MINE_KEY, JSON.stringify([...new Set([...loadMine(), id])]));
  } catch {
    /* ignore */
  }
}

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
  const router = useRouter();
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cvWarning, setCvWarning] = useState<string | null>(null);
  const [mine, setMine] = useState<number[]>([]);
  const [onlyMine, setOnlyMine] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [showUpload, setShowUpload] = useState(false);

  const load = useCallback(() => {
    api<JobSummary[]>(`/api/jobs${showArchived ? "?include_archived=true" : ""}`, role)
      .then(setJobs)
      .catch((e: ApiError) => {
        setJobs([]);
        setError(e.message);
      });
  }, [role, showArchived]);

  useEffect(load, [load]);
  useEffect(() => setMine(loadMine()), []);

  const upload = async (force = false) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    setCvWarning(null);
    const form = new FormData();
    form.append("file", file);
    if (force) form.append("force", "true");
    try {
      const job = await api<JobSummary>("/api/jobs", role, { method: "POST", body: form });
      rememberMine(job.id);
      router.push(`/jobs/${job.id}`);
    } catch (e) {
      const err = e as ApiError;
      if (err.code === "looks_like_cv") setCvWarning(err.message);
      else setError(err.message);
      setBusy(false);
    }
  };

  const setArchived = async (j: JobSummary, archived: boolean) => {
    setError(null);
    try {
      await api(`/api/jobs/${j.id}/archive`, role, { method: "POST", body: JSON.stringify({ archived }) });
      load();
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  const shown = (jobs ?? []).filter((j) => (!onlyMine || mine.includes(j.id)) && (filter === "all" || j.status === filter));
  const countOf = (f: JobStatus | "all") => (jobs ?? []).filter((j) => f === "all" || j.status === f).length;

  return (
    <VStack gap={6}>
      <PageHeader
        title="Vị trí tuyển dụng"
        subtitle="Vòng đời vị trí: Nháp → Chờ phê duyệt → Đang mở → Tạm dừng / Đã đóng / Đã hủy. Chỉ vị trí Đang mở được agent đối sánh với Kho ứng viên."
      />

      <div className="flex flex-wrap items-center gap-3">
        {role === "hr" ? (
          <Link href="/requisitions/new" className="skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md">
            <span>+ Mở vị trí mới (agent soạn JD)</span>
          </Link>
        ) : null}
        {role === "hr" ? (
          <Button variant="secondary" onClick={() => setShowUpload((v) => !v)}>
            {showUpload ? "Đóng" : "Đã có file JD? Tải lên"}
          </Button>
        ) : null}
      </div>

      {role === "hr" && showUpload ? (
        <div id="tai-jd-moi" className="scroll-mt-4">
          <Card title="Tải file JD có sẵn">
            <Hint>File PDF hoặc DOCX, tối đa 10 MB. Vị trí được tạo ở trạng thái Nháp với JD phiên bản 1; sau đó trao đổi với agent và đề xuất rubric.</Hint>
            <div className="flex flex-wrap items-center gap-3">
              <input
                type="file"
                accept=".pdf,.docx"
                aria-label="Chọn file JD"
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  setCvWarning(null);
                }}
                className={fileInputClass}
              />
              <Button onClick={() => upload()} disabled={!file} loading={busy}>
                Tải lên và mở JD
              </Button>
            </div>
            {cvWarning ? (
              <div className="space-y-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200">
                <p>
                  <b>Có thể bạn đang tải nhầm CV.</b> {cvWarning}
                </p>
                <Button size="sm" variant="secondary" onClick={() => upload(true)} loading={busy}>
                  Đây đúng là JD, vẫn tải lên
                </Button>
              </div>
            ) : null}
          </Card>
        </div>
      ) : null}

      <ErrorText message={error} />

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
            {f === "all" ? "Tất cả" : JOB_STATUS_LABEL[f]} ({countOf(f)})
          </button>
        ))}
      </div>

      <Card
        title={jobs ? `Các vị trí (${shown.length})` : "Các vị trí"}
        actions={
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={onlyMine} onChange={(e) => setOnlyMine(e.target.checked)} />
              Chỉ vị trí tôi tạo
            </label>
            {role === "hr" ? (
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
                Hiện cả vị trí đã ẩn
              </label>
            ) : null}
          </div>
        }
      >
        {jobs === null ? (
          <Loading />
        ) : shown.length === 0 ? (
          <Hint>{onlyMine ? "Bạn chưa tải JD nào từ trình duyệt này." : "Chưa có vị trí nào. Bấm “Mở vị trí mới” để bắt đầu."}</Hint>
        ) : (
          <ul className="divide-y divide-border">
            {shown.map((j) => (
              <li key={j.id} className={`flex flex-wrap items-center justify-between gap-2 py-3 ${j.archived ? "opacity-60" : ""}`}>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link href={`/jobs/${j.id}`} className="font-medium text-accent hover:underline">
                      {j.display_title || j.title}
                    </Link>
                    <span className={pill(JOB_TONE[j.status] ?? "gray")}>{j.status_label}</span>
                    {mine.includes(j.id) ? <Badge variant="info" label="Bạn tải lên" /> : null}
                    {j.archived ? <Badge variant="neutral" label="Đã ẩn" /> : null}
                  </div>
                  <div className="mt-1">
                    <MiniStepper stage={flowOf(j).stage} />
                    {(() => {
                      const st = flowOf(j).step;
                      return st.who ? <span className="ml-2 text-xs text-muted">· chờ {ROLE_LABELS[st.who]}</span> : null;
                    })()}
                  </div>
                  <div className="text-xs text-muted">
                    {j.origin === "jd_agent" ? "JD do agent soạn" : j.source_filename} · JD phiên bản {j.jd_version ?? 1}
                    {j.locked_rubric ? ` · rubric v${j.locked_rubric.version} đã khóa` : ""} · tạo {fmtTime(j.created_at)}
                  </div>
                  {j.counts.matches ? (
                    <div className="mt-1 flex flex-wrap gap-x-4 text-xs">
                      <Link href={`/jobs/${j.id}#ung-vien`} className="text-accent hover:underline">
                        {j.counts.matches} ứng viên phù hợp
                      </Link>
                      <span>{j.counts.evaluated} đã đánh giá</span>
                      {j.counts.needs_hr_review ? <span className="text-orange">{j.counts.needs_hr_review} cần HR xem</span> : null}
                      <span className="text-muted">{j.counts.contacted} đã liên hệ</span>
                    </div>
                  ) : null}
                </div>
                <span className="flex items-center gap-3 text-sm text-muted">
                  <Link href={`/jobs/${j.id}`} className="font-semibold text-accent hover:underline">
                    Mở →
                  </Link>
                  {role === "hr" ? (
                    j.archived ? (
                      <Button size="sm" variant="ghost" onClick={() => setArchived(j, false)}>
                        Hiện lại
                      </Button>
                    ) : (
                      <ConfirmButton
                        variant="ghost"
                        confirmTitle="Ẩn JD này?"
                        confirmText="JD sẽ không hiện trong danh sách nữa (dùng cho JD tải nhầm hoặc trùng). Không có gì bị xóa: rubric và kết quả sàng lọc vẫn giữ nguyên, và có thể hiện lại bất cứ lúc nào."
                        confirmLabel="Ẩn JD"
                        actionVariant="primary"
                        onConfirm={() => setArchived(j, true)}
                      >
                        Ẩn
                      </ConfirmButton>
                    )
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </VStack>
  );
}
