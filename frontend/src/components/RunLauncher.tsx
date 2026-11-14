"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, Card, ErrorText } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import { RUN_STATUS_LABEL, type Run, type RubricRef, type RunRef } from "@/lib/types";

const MAX_CVS = 10;

export function RunLauncher({ jobId, rubrics }: { jobId: number; rubrics: RubricRef[] }) {
  const { role } = useRole();
  const router = useRouter();
  const locked = rubrics.filter((r) => r.status === "approved_locked");
  const [rubricId, setRubricId] = useState<number | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [runs, setRuns] = useState<RunRef[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (rubricId === null && locked.length) setRubricId(locked[0].id);
  }, [locked, rubricId]);

  useEffect(() => {
    api<RunRef[]>(`/api/runs?job_id=${jobId}`, role).then(setRuns).catch(() => undefined);
  }, [jobId, role]);

  const start = async () => {
    if (!rubricId || !files.length) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("rubric_id", String(rubricId));
    files.forEach((f) => form.append("files", f));
    try {
      const run = await api<Run>("/api/runs", role, { method: "POST", body: form });
      router.push(`/runs/${run.id}`);
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(false);
    }
  };

  return (
    <Card title="Sàng lọc CV">
      {locked.length === 0 ? (
        <p className="text-sm text-muted">
          Cần một rubric <b>đã được Hiring Manager phê duyệt và khóa</b> trước khi sàng lọc CV.
        </p>
      ) : role !== "hr" ? (
        <p className="text-sm text-muted">Chỉ HR tải CV và khởi chạy sàng lọc.</p>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <label className="flex items-center gap-2">
              Rubric
              <select
                className="rounded-md border border-border bg-surface px-2 py-1"
                value={rubricId ?? ""}
                onChange={(e) => setRubricId(Number(e.target.value))}
              >
                {locked.map((r) => (
                  <option key={r.id} value={r.id}>
                    Phiên bản {r.version} (đã khóa)
                  </option>
                ))}
              </select>
            </label>
            <input
              type="file"
              multiple
              accept=".pdf,.docx"
              onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
              className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:py-1.5"
            />
            <Button onClick={start} disabled={busy || !files.length || files.length > MAX_CVS}>
              {busy ? "Đang tải lên…" : `Bắt đầu sàng lọc${files.length ? ` (${files.length} CV)` : ""}`}
            </Button>
          </div>
          {files.length > MAX_CVS ? <ErrorText message={`Tối đa ${MAX_CVS} CV mỗi lượt.`} /> : null}
          <p className="text-xs text-muted">PDF/DOCX, ≤ 10 MB và ≤ 10 trang mỗi file. Thông tin cá nhân được tách riêng trước khi AI xử lý.</p>
        </div>
      )}
      <ErrorText message={error} />
      {runs.length ? (
        <div className="mt-4">
          <h3 className="mb-1 text-sm font-medium">Các lượt đã chạy</h3>
          <ul className="divide-y divide-border text-sm">
            {runs.map((r) => (
              <li key={r.id} className="flex justify-between py-1.5">
                <Link href={`/runs/${r.id}`} className="text-accent hover:underline">
                  Lượt #{r.id}
                </Link>
                <span className="text-muted">
                  {RUN_STATUS_LABEL[r.status]} · {new Date(r.created_at).toLocaleString("vi-VN")}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </Card>
  );
}
