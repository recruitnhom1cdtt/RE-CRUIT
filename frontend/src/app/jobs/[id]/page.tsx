"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { RunLauncher } from "@/components/RunLauncher";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, StatusBadge } from "@/components/ui";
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

  if (!/^\d+$/.test(id))
    return (
      <ErrorText message={`Không có trang JD “${id}”. Muốn tải JD mới, vào Danh sách JD và dùng khung “Tải JD mới”.`} />
    );
  if (!job) return error ? <ErrorText message={error} /> : <Loading />;

  const analyzeAction =
    role !== "hr" ? null : rubrics.length === 0 ? (
      <Button onClick={analyze} loading={busy}>
        Phân tích JD và đề xuất rubric
      </Button>
    ) : (
      <ConfirmButton
        variant="secondary"
        loading={busy}
        confirmTitle="Phân tích lại JD?"
        confirmText="AI sẽ tạo một rubric mới (tốn khoảng 2–3 lượt gọi Gemini). Các rubric cũ và kết quả sàng lọc cũ vẫn được giữ nguyên."
        confirmLabel="Phân tích lại"
        onConfirm={analyze}
      >
        Phân tích lại (tạo rubric mới)
      </ConfirmButton>
    );

  return (
    <VStack gap={6}>
      <PageHeader back={{ href: "/jobs", label: "Danh sách JD" }} title={job.display_title || job.title} subtitle={job.source_filename} />

      <ErrorText message={error} />

      <Card title="Rubric" actions={analyzeAction}>
        {busy ? <Hint>AI đang phân tích JD, mất khoảng 1 phút. Vui lòng không đóng trang.</Hint> : null}
        {rubrics.length === 0 ? (
          <Hint>Chưa có rubric. {role === "hr" ? "Bấm “Phân tích JD và đề xuất rubric” để AI đề xuất." : "HR cần phân tích JD trước."}</Hint>
        ) : (
          <ul className="divide-y divide-border">
            {rubrics.map((r) => (
              <li key={r.id} className="flex items-center justify-between py-2">
                <Link href={`/rubrics/${r.id}`} className="text-accent hover:underline">
                  Phiên bản {r.version}
                  {r.created_at ? <span className="ml-2 text-xs text-muted">{new Date(r.created_at).toLocaleString("vi-VN")}</span> : null}
                </Link>
                <StatusBadge status={r.status} />
              </li>
            ))}
          </ul>
        )}
      </Card>

      <RunLauncher jobId={job.id} rubrics={rubrics} />

      <Card title="Nội dung JD đã trích xuất">
        <pre className="max-h-96 overflow-auto whitespace-pre-wrap font-sans text-sm leading-relaxed">{job.raw_text}</pre>
      </Card>
    </VStack>
  );
}
