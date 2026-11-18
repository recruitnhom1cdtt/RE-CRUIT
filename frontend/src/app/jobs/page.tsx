"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { Button, Card, ErrorText, Hint, Loading, PageHeader, StatusBadge, fileInputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { JobSummary } from "@/lib/types";

/** What has to happen next for a JD, so users see where each one stands. */
function nextStep(j: JobSummary): string {
  if (!j.latest_rubric) return "Bước tiếp theo: HR phân tích JD";
  if (j.latest_rubric.status === "draft") return "Bước tiếp theo: HR rà soát rubric";
  if (j.latest_rubric.status === "hr_reviewed") return "Bước tiếp theo: Hiring Manager phê duyệt";
  return "Sẵn sàng sàng lọc CV";
}

export default function JobsPage() {
  const { role } = useRole();
  const router = useRouter();
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<JobSummary[]>("/api/jobs", role)
      .then(setJobs)
      .catch((e: ApiError) => {
        setJobs([]);
        setError(e.message);
      });
  }, [role]);

  useEffect(load, [load]);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("file", file);
    try {
      const job = await api<JobSummary>("/api/jobs", role, { method: "POST", body: form });
      router.push(`/jobs/${job.id}`);
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(false);
    }
  };

  return (
    <VStack gap={6}>
      <PageHeader title="Danh sách JD" subtitle="Mỗi JD (mô tả công việc) có rubric riêng để chấm CV." />

      {role === "hr" ? (
        <Card title="Tải JD mới">
          <Hint>Dùng JD đã thống nhất với Hiring Manager. Hỗ trợ file PDF hoặc DOCX, tối đa 10 MB.</Hint>
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="file"
              accept=".pdf,.docx"
              aria-label="Chọn file JD"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className={fileInputClass}
            />
            <Button onClick={upload} disabled={!file} loading={busy}>
              Tải lên và mở JD
            </Button>
          </div>
        </Card>
      ) : (
        <Hint>Chỉ HR tải JD lên. Hiring Manager mở JD để xem và phê duyệt rubric.</Hint>
      )}

      <ErrorText message={error} />

      <Card title={jobs ? `JD đã tải (${jobs.length})` : "JD đã tải"}>
        {jobs === null ? (
          <Loading />
        ) : jobs.length === 0 ? (
          <Hint>Chưa có JD nào. HR tải JD đầu tiên ở khung phía trên.</Hint>
        ) : (
          <ul className="divide-y divide-border">
            {jobs.map((j) => (
              <li key={j.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <div className="min-w-0">
                  <Link href={`/jobs/${j.id}`} className="font-medium text-accent hover:underline">
                    {j.display_title || j.title}
                  </Link>
                  <div className="text-xs text-muted">
                    {j.source_filename} · tải lên {new Date(j.created_at).toLocaleDateString("vi-VN")} · {nextStep(j)}
                  </div>
                </div>
                <span className="flex items-center gap-2 text-sm text-muted">
                  {j.latest_rubric ? (
                    <>
                      Rubric phiên bản {j.latest_rubric.version} <StatusBadge status={j.latest_rubric.status} />
                    </>
                  ) : (
                    "Chưa có rubric"
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </VStack>
  );
}
