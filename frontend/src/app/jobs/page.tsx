"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Button, Card, ErrorText, StatusBadge } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { JobSummary } from "@/lib/types";

export default function JobsPage() {
  const { role } = useRole();
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<JobSummary[]>("/api/jobs", role).then(setJobs).catch((e: ApiError) => setError(e.message));
  }, [role]);

  useEffect(load, [load]);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("file", file);
    try {
      await api("/api/jobs", role, { method: "POST", body: form });
      setFile(null);
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Job Description</h1>

      {role === "hr" ? (
        <Card title="Tải JD mới">
          <p className="mb-3 text-sm text-muted">JD đã được thống nhất với Hiring Manager. Hỗ trợ PDF hoặc DOCX, tối đa 10 MB.</p>
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="file"
              accept=".pdf,.docx"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:py-1.5"
            />
            <Button onClick={upload} disabled={!file || busy}>
              {busy ? "Đang tải…" : "Tải lên"}
            </Button>
          </div>
        </Card>
      ) : (
        <p className="text-sm text-muted">Chỉ HR tải JD lên. Hiring Manager xem và phê duyệt rubric.</p>
      )}

      <ErrorText message={error} />

      <Card title="Danh sách JD">
        {jobs.length === 0 ? (
          <p className="text-sm text-muted">Chưa có JD nào.</p>
        ) : (
          <ul className="divide-y divide-border">
            {jobs.map((j) => (
              <li key={j.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <Link href={`/jobs/${j.id}`} className="font-medium text-accent hover:underline">
                  {j.title}
                </Link>
                <span className="flex items-center gap-2 text-sm text-muted">
                  {j.latest_rubric ? (
                    <>
                      Rubric v{j.latest_rubric.version} <StatusBadge status={j.latest_rubric.status} />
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
    </div>
  );
}
