"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { VStack } from "@astryxdesign/core/VStack";
import { MiniStepper } from "@/components/Flow";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, fileInputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { nextStep as flowNext, stageOf } from "@/lib/flow";
import { ROLE_LABELS, useRole } from "@/lib/role";
import type { JobSummary } from "@/lib/types";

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
  const state = { latestStatus: j.latest_rubric?.status ?? null, hasLocked: j.latest_rubric?.status === "approved_locked", scored: j.scored_count ?? 0, undecided: 0 };
  return { stage: stageOf(state), step: flowNext(state, { jobId: j.id, rubricId: j.latest_rubric?.id }) };
}

export default function JobsPage() {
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

  const shown = (jobs ?? []).filter((j) => !onlyMine || mine.includes(j.id));

  return (
    <VStack gap={6}>
      <PageHeader
        title="Vị trí tuyển dụng"
        subtitle="Mỗi vị trí đi qua 5 bước: JD và rubric nháp → HR rà soát → Hiring Manager khóa rubric → nhận và sàng lọc CV → quyết định ứng viên."
      />

      <div className="flex flex-wrap items-center gap-3">
        <Link href="/requisitions/new" className="skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md">
          <span>+ Mở vị trí mới (agent soạn JD)</span>
        </Link>
        {role === "hr" ? (
          <Button variant="secondary" onClick={() => setShowUpload((v) => !v)}>
            {showUpload ? "Đóng" : "Đã có file JD? Tải lên"}
          </Button>
        ) : null}
      </div>

      {role === "hr" && showUpload ? (
        <div id="tai-jd-moi" className="scroll-mt-4">
          <Card title="Tải file JD có sẵn">
            <Hint>File PDF hoặc DOCX, tối đa 10 MB. Sau khi tải, agent phân tích JD thành rubric nháp như với JD do agent soạn.</Hint>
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

      <Card
        title={jobs ? `Các vị trí (${shown.length})` : "Các vị trí"}
        actions={
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={onlyMine} onChange={(e) => setOnlyMine(e.target.checked)} />
              Chỉ JD tôi tải lên
            </label>
            {role === "hr" ? (
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
                Hiện cả JD đã ẩn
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
                    {j.origin === "jd_agent" ? "JD do agent soạn" : j.source_filename} · {new Date(j.created_at).toLocaleString("vi-VN")}
                  </div>
                  {j.cv_count ? (
                    <div className="mt-1 flex flex-wrap gap-x-4 text-xs">
                      <Link href={`/jobs/${j.id}#ung-vien`} className="text-accent hover:underline">
                        {j.cv_count} CV đã nhận
                      </Link>
                      <span>{j.scored_count ?? 0} đã chấm</span>
                      {j.top_score != null ? <span>Điểm cao nhất: {j.top_score.toFixed(1)}</span> : null}
                      <span className="text-muted">{j.run_count} lượt sàng lọc</span>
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
