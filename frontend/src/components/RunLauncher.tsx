"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Card, ConfirmButton, ErrorText, Hint, fileInputClass, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import { RUN_STATUS_LABEL, type Run, type RubricRef, type RunRef } from "@/lib/types";

const MAX_CVS = 10;
const MAX_MB = 10;

export function RunLauncher({ jobId, rubrics }: { jobId: number; rubrics: RubricRef[] }) {
  const { role } = useRole();
  const router = useRouter();
  const locked = rubrics.filter((r) => r.status === "approved_locked");
  const [rubricId, setRubricId] = useState<number | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [inputKey, setInputKey] = useState(0);
  const [runs, setRuns] = useState<RunRef[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (rubricId === null && locked.length) setRubricId(locked[0].id);
  }, [locked, rubricId]);

  useEffect(() => {
    api<RunRef[]>(`/api/runs?job_id=${jobId}`, role).then(setRuns).catch(() => undefined);
  }, [jobId, role]);

  const addFiles = (list: FileList | null) => {
    const picked = Array.from(list ?? []);
    setFiles((cur) => {
      const names = new Set(cur.map((f) => f.name));
      return [...cur, ...picked.filter((f) => !names.has(f.name))];
    });
    setInputKey((k) => k + 1); // reset the input so the same file can be picked again after removal
  };

  const tooBig = files.filter((f) => f.size > MAX_MB * 1024 * 1024);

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
        <Hint>
          Cần một rubric <b>đã được Hiring Manager phê duyệt và khóa</b> trước khi sàng lọc CV.
        </Hint>
      ) : role !== "hr" ? (
        <Hint>Chỉ HR tải CV và bắt đầu sàng lọc. Hiring Manager xem kết quả ở danh sách lượt bên dưới.</Hint>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <label className="flex items-center gap-2">
              Rubric
              <select className={`${inputClass} w-auto`} value={rubricId ?? ""} onChange={(e) => setRubricId(Number(e.target.value))}>
                {locked.map((r) => (
                  <option key={r.id} value={r.id}>
                    Phiên bản {r.version} (đã khóa)
                  </option>
                ))}
              </select>
            </label>
            <input
              key={inputKey}
              type="file"
              multiple
              accept=".pdf,.docx"
              aria-label="Chọn CV"
              onChange={(e) => addFiles(e.target.files)}
              className={fileInputClass}
            />
          </div>

          {files.length ? (
            <ul className="divide-y divide-border rounded-md border border-border text-sm">
              {files.map((f) => (
                <li key={f.name} className="flex items-center justify-between gap-2 px-3 py-1.5">
                  <span className="truncate">{f.name}</span>
                  <span className="flex shrink-0 items-center gap-3">
                    <span className={f.size > MAX_MB * 1024 * 1024 ? "text-red-700 dark:text-red-400" : "text-muted"}>
                      {(f.size / 1024 / 1024).toFixed(1)} MB
                    </span>
                    <button
                      type="button"
                      onClick={() => setFiles((cur) => cur.filter((x) => x.name !== f.name))}
                      className="text-muted hover:text-red-600"
                      aria-label={`Bỏ ${f.name}`}
                      title="Bỏ file này"
                    >
                      ×
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          ) : null}

          {files.length > MAX_CVS ? <ErrorText message={`Tối đa ${MAX_CVS} CV mỗi lượt. Hãy bỏ bớt ${files.length - MAX_CVS} file.`} /> : null}
          {tooBig.length ? <ErrorText message={`Có ${tooBig.length} file vượt quá ${MAX_MB} MB.`} /> : null}

          <div className="flex flex-wrap items-center gap-3">
            <ConfirmButton
              disabled={!files.length || files.length > MAX_CVS || tooBig.length > 0}
              loading={busy}
              confirmTitle={`Sàng lọc ${files.length} CV?`}
              confirmText={`AI sẽ đánh giá ${files.length} CV theo rubric đã khóa, tốn khoảng ${files.length * 2}–${files.length * 6} lượt gọi Gemini. Thông tin cá nhân được tách riêng trước khi gửi cho AI.`}
              confirmLabel="Bắt đầu sàng lọc"
              onConfirm={start}
            >
              {files.length ? `Bắt đầu sàng lọc (${files.length} CV)` : "Bắt đầu sàng lọc"}
            </ConfirmButton>
            {files.length ? (
              <button type="button" className="text-sm text-muted hover:underline" onClick={() => setFiles([])}>
                Bỏ chọn tất cả
              </button>
            ) : null}
          </div>
          <Hint>Mỗi file PDF hoặc DOCX, tối đa {MAX_MB} MB và 10 trang. Có thể chọn nhiều lần để thêm file.</Hint>
        </div>
      )}
      <ErrorText message={error} />
      {runs.length ? (
        <div>
          <h3 className="mb-1 text-sm font-medium">Các lượt đã chạy</h3>
          <ul className="divide-y divide-border text-sm">
            {runs.map((r) => (
              <li key={r.id} className="flex items-center justify-between py-1.5">
                <Link href={`/runs/${r.id}`} className="text-accent hover:underline">
                  Lượt #{r.id}
                </Link>
                <span className="flex items-center gap-2 text-muted">
                  {new Date(r.created_at).toLocaleString("vi-VN")}
                  <Badge
                    variant={r.status === "completed" ? "success" : r.status === "failed" ? "error" : r.status === "running" ? "info" : "neutral"}
                    label={RUN_STATUS_LABEL[r.status]}
                  />
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </Card>
  );
}
