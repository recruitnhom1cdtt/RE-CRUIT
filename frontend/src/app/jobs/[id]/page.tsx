"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { RunLauncher } from "@/components/RunLauncher";
import { Button, Card, ErrorText, StatusBadge } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { JobDetail, Rubric, RubricRef } from "@/lib/types";

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { role } = useRole();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [rubrics, setRubrics] = useState<RubricRef[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<JobDetail>(`/api/jobs/${id}`, role).then(setJob).catch((e: ApiError) => setError(e.message));
    api<RubricRef[]>(`/api/jobs/${id}/rubrics`, role).then(setRubrics).catch(() => undefined);
  }, [id, role]);

  useEffect(load, [load]);

  const analyze = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ rubric: Rubric }>(`/api/jobs/${id}/analyze`, role, { method: "POST" });
      router.push(`/rubrics/${res.rubric.id}`);
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(false);
    }
  };

  if (!job) return <ErrorText message={error} />;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/jobs" className="text-sm text-muted hover:underline">
          ← Danh sách JD
        </Link>
        <h1 className="mt-1 text-2xl font-semibold">{job.title}</h1>
        <p className="text-sm text-muted">{job.source_filename}</p>
      </div>

      <ErrorText message={error} />

      <Card
        title="Rubric"
        actions={
          role === "hr" ? (
            <Button onClick={analyze} disabled={busy}>
              {busy ? "Agent 1 đang phân tích JD… (~1 phút)" : rubrics.length ? "Phân tích lại → rubric mới" : "Phân tích JD & đề xuất rubric"}
            </Button>
          ) : null
        }
      >
        {rubrics.length === 0 ? (
          <p className="text-sm text-muted">Chưa có rubric. HR bấm “Phân tích JD” để Agent 1 đề xuất.</p>
        ) : (
          <ul className="divide-y divide-border">
            {rubrics.map((r) => (
              <li key={r.id} className="flex items-center justify-between py-2">
                <Link href={`/rubrics/${r.id}`} className="text-accent hover:underline">
                  Phiên bản {r.version}
                </Link>
                <StatusBadge status={r.status} />
              </li>
            ))}
          </ul>
        )}
      </Card>

      <RunLauncher jobId={job.id} rubrics={rubrics} />

      <Card title="Nội dung JD đã trích xuất">
        <pre className="max-h-96 overflow-auto whitespace-pre-wrap text-sm leading-relaxed">{job.raw_text}</pre>
      </Card>
    </div>
  );
}
