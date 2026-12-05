"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, fileInputClass, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { CANDIDATE_TONE, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import type { Paged, PoolCandidateSummary } from "@/lib/types";

type UploadResult = { filename: string; status: string; pool_candidate_id?: number; message?: string };

const PAGE_SIZE = 20;

const STATUS_FILTERS: { key: string; label: string }[] = [
  { key: "", label: "Tất cả" },
  { key: "active", label: "Hoạt động" },
  { key: "needs_review", label: "Cần HR xác minh" },
  { key: "incomplete", label: "Chưa đủ dữ liệu" },
  { key: "restricted", label: "Hạn chế xử lý" },
  { key: "archived", label: "Lưu trữ" },
];

function CandidatesPage() {
  const { role } = useRole();
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [cvStatus, setCvStatus] = useState<string>(params.get("cv_status") ?? "");
  const [q, setQ] = useState("");
  const [skill, setSkill] = useState("");
  const [experience, setExperience] = useState("");
  const [education, setEducation] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Paged<PoolCandidateSummary> | null>(null);
  const rows = data?.items ?? null;
  const [error, setError] = useState<string | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<UploadResult[] | null>(null);
  const [showUpload, setShowUpload] = useState(false);

  const load = useCallback(() => {
    if (role !== "hr") return;
    const qs = new URLSearchParams();
    if (status) qs.set("status", status);
    if (cvStatus) qs.set("cv_status", cvStatus);
    if (q.trim()) qs.set("q", q.trim());
    if (skill.trim()) qs.set("skill", skill.trim());
    if (experience.trim()) qs.set("experience", experience.trim());
    if (education.trim()) qs.set("education", education.trim());
    qs.set("page", String(page));
    qs.set("page_size", String(PAGE_SIZE));
    api<Paged<PoolCandidateSummary>>(`/api/candidates?${qs}`, role)
      .then(setData)
      .catch((e: ApiError) => setError(e.message));
  }, [role, status, cvStatus, q, skill, experience, education, page]);
  // A new filter starts again from page 1.
  useEffect(() => setPage(1), [status, cvStatus, q, skill, experience, education]);

  useEffect(load, [load]);
  useEffect(() => {
    if (!rows?.some((r) => ["uploaded", "extracting", "queued", "processing"].includes(r.cv_status ?? ""))) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [rows, load]);

  const remove = async (id: number) => {
    setError(null);
    try {
      await api(`/api/candidates/${id}`, role, { method: "DELETE" });
      load();
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  const upload = async () => {
    setBusy(true);
    setError(null);
    setResults(null);
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    if (source.trim()) form.append("source", source.trim());
    try {
      const out = await api<UploadResult[]>("/api/candidates/upload", role, { method: "POST", body: form });
      setResults(out);
      setFiles([]);
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  if (role !== "hr") {
    return (
      <div className="space-y-4">
        <PageHeader title="Candidate Pool" />
        <Hint>Kho ứng viên chứa thông tin cá nhân nên chỉ HR xem và quản lý. Hiring Manager xem ứng viên ở tab “Ứng viên” của từng vị trí.</Hint>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Candidate Pool"
        subtitle="Mỗi người là một hồ sơ, có nhiều phiên bản CV. CV tải lên được agent tự đọc và chuẩn hóa thành hồ sơ; CV không tự thuộc vị trí nào. HR chọn ứng viên ở tab “Ứng viên” của từng vị trí, agent mới matching và đánh giá. Dữ liệu chỉ dùng cho tuyển dụng, theo chính sách lưu trữ của công ty."
      />
      <div>
        <Button onClick={() => setShowUpload((v) => !v)} variant={showUpload ? "secondary" : "primary"}>
          {showUpload ? "Đóng" : "+ Thêm ứng viên (tải CV)"}
        </Button>
      </div>

      {showUpload ? (
        <Card title="Thêm ứng viên bằng CV">
          <Hint>PDF hoặc DOCX, tối đa 20 file mỗi lần. Thông tin cá nhân được tách ra trước khi AI đọc. CV của người đã có trong kho (trùng email và số điện thoại) trở thành phiên bản mới, không ghi đè bản cũ.</Hint>
          <input
            type="file"
            multiple
            accept=".pdf,.docx"
            aria-label="Chọn file CV"
            className={fileInputClass}
            onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
          />
          <label className="block text-sm">
            Nguồn CV
            <input className={inputClass} placeholder="Ví dụ: Ngày hội việc làm 11/2026, giới thiệu nội bộ" value={source} onChange={(e) => setSource(e.target.value)} />
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={upload} loading={busy} disabled={!files.length}>
              {`Tải ${files.length || ""} CV lên`.replace("  ", " ")}
            </Button>
          </div>
          {results ? (
            <ul className="space-y-1 text-sm">
              {results.map((r, i) => (
                <li key={i}>
                  <b>{r.filename}</b>:{" "}
                  {r.status === "uploaded" ? (
                    <span className="text-emerald-700">đã tiếp nhận, agent đang đọc và chuẩn hóa hồ sơ (chưa đánh giá cho vị trí nào)</span>
                  ) : (
                    <span className={r.status === "duplicate" ? "text-orange" : "text-red-600"}>{r.message}</span>
                  )}
                  {r.pool_candidate_id ? (
                    <Link href={`/candidates/${r.pool_candidate_id}`} className="ml-2 text-accent hover:underline">
                      Xem hồ sơ
                    </Link>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
        </Card>
      ) : null}

      <input className={`${inputClass} max-w-xl`} placeholder="Tìm ứng viên: tên, mã, kỹ năng…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Tìm ứng viên" />
      <div className="flex flex-wrap items-center gap-2">
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            onClick={() => setStatus(f.key)}
            className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 ${status === f.key ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border hover:text-navy"}`}
          >
            {f.label}
          </button>
        ))}
      </div>
      <details className="text-sm" open={Boolean(skill || experience || education || cvStatus)}>
        <summary className="cursor-pointer text-muted hover:text-navy">
          {`Bộ lọc nâng cao${[skill, experience, education, cvStatus].filter(Boolean).length ? ` (${[skill, experience, education, cvStatus].filter(Boolean).length} đang bật)` : ""}`}
        </summary>
        <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <input className={inputClass} placeholder="Kỹ năng (ví dụ: SQL)" value={skill} onChange={(e) => setSkill(e.target.value)} aria-label="Lọc theo kỹ năng" />
          <input className={inputClass} placeholder="Kinh nghiệm: chức danh, công ty" value={experience} onChange={(e) => setExperience(e.target.value)} aria-label="Lọc theo kinh nghiệm" />
          <input className={inputClass} placeholder="Học vấn: ngành, trường" value={education} onChange={(e) => setEducation(e.target.value)} aria-label="Lọc theo học vấn" />
          <select className={inputClass} value={cvStatus} onChange={(e) => setCvStatus(e.target.value)} aria-label="Lọc theo trạng thái CV">
            <option value="">Mọi trạng thái CV</option>
            <option value="uploaded">Đã tiếp nhận</option>
            <option value="extracting">Đang trích xuất nội dung</option>
            <option value="queued">Chờ chuẩn hóa</option>
            <option value="processing">Đang chuẩn hóa hồ sơ</option>
            <option value="completed">Hồ sơ sẵn sàng</option>
            <option value="needs_review">Cần HR xác minh</option>
            <option value="failed">Xử lý thất bại</option>
          </select>
        </div>
      </details>
      <ErrorText message={error} />

      <Card title={data ? `Ứng viên (${data.total})` : "Ứng viên"}>
        {rows === null ? (
          <Loading />
        ) : rows.length === 0 ? (
          <Hint>Không có ứng viên nào khớp bộ lọc.</Hint>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-muted">
                <tr>
                  <th className="py-2 pr-3">Ứng viên</th>
                  <th className="py-2 pr-3">Kỹ năng nổi bật</th>
                  <th className="py-2 pr-3">Hồ sơ</th>
                  <th className="py-2 pr-3">CV mới nhất</th>
                  <th className="py-2 pr-3 text-right" title="Số vị trí HR đã chọn ứng viên vào (trừ các cặp không phù hợp và đã bỏ).">Vị trí đã ghép</th>
                  <th className="py-2 pr-3">Cập nhật</th>
                  <th className="py-2 pr-3 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} className="border-t border-border align-top">
                    <td className="py-2 pr-3">
                      <Link href={`/candidates/${r.id}`} className="font-medium text-accent hover:underline">
                        {r.full_name || r.code}
                      </Link>
                      <div className="font-mono text-xs text-muted">
                        {r.code}
                      </div>
                    </td>
                    <td className="max-w-xs py-2 pr-3 text-xs text-muted">{r.skills.slice(0, 5).join(", ") || "–"}</td>
                    <td className="py-2 pr-3">
                      <span className={pill(CANDIDATE_TONE[r.status] ?? "gray")}>{r.status_label}</span>
                    </td>
                    <td className="py-2 pr-3 text-xs">{r.cv_status_label ?? "–"}</td>
                    <td className="py-2 pr-3 text-right">{r.match_count}</td>
                    <td className="py-2 pr-3 text-xs text-muted">{fmtTime(r.updated_at)}</td>
                    <td className="py-2 pr-3">
                      <div className="flex items-center justify-end gap-1">
                        <Link href={`/candidates/${r.id}?sua=1`} className="rounded-md px-2.5 py-1 text-sm font-semibold text-accent hover:bg-background">
                          Sửa
                        </Link>
                        <ConfirmButton
                          size="sm"
                          variant="ghost"
                          actionVariant="destructive"
                          confirmTitle={`Xóa ứng viên ${r.full_name || r.code}?`}
                          confirmText="Xóa vĩnh viễn thông tin cá nhân, mọi phiên bản CV và file, hồ sơ chuẩn hóa, kết quả ghép, đánh giá và lịch sử liên hệ của ứng viên này. Không thể hoàn tác."
                          confirmLabel="Xóa vĩnh viễn"
                          onConfirm={() => remove(r.id)}
                        >
                          Xóa
                        </ConfirmButton>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {data && data.total > data.page_size ? (
              <div className="mt-3 flex items-center justify-between gap-2 text-sm">
                <span className="text-muted">
                  {(data.page - 1) * data.page_size + 1}–{Math.min(data.page * data.page_size, data.total)} / {data.total}
                </span>
                <span className="flex gap-2">
                  <Button size="sm" variant="secondary" disabled={data.page <= 1} onClick={() => setPage((p) => p - 1)}>
                    ← Trang trước
                  </Button>
                  <Button size="sm" variant="secondary" disabled={data.page * data.page_size >= data.total} onClick={() => setPage((p) => p + 1)}>
                    Trang sau →
                  </Button>
                </span>
              </div>
            ) : null}
          </div>
        )}
      </Card>
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <CandidatesPage />
    </Suspense>
  );
}
