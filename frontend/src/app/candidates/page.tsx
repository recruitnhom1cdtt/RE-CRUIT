"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { EMPTY_PERMISSION, PermissionForm, type PermissionValue } from "@/components/PermissionForm";
import { Button, Card, ErrorText, Hint, Loading, PageHeader, fileInputClass, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { CONTACT_TONE, PERMISSION_TONE, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import { CONTACT_LABEL, PERMISSION_LABEL, type Paged, type PermissionStatus, type PoolCandidateSummary } from "@/lib/types";

type UploadResult = { filename: string; status: string; pool_candidate_id?: number; message?: string };

const PAGE_SIZE = 20;

const STATUS_FILTERS: { key: string; label: string }[] = [
  { key: "", label: "Tất cả" },
  { key: "active", label: "Hoạt động" },
  { key: "needs_review", label: "Cần HR xác minh" },
  { key: "incomplete", label: "Chưa đủ dữ liệu" },
  { key: "restricted", label: "Hạn chế xử lý" },
];

function CandidatesPage() {
  const { role } = useRole();
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [permission, setPermission] = useState<string>(params.get("permission") ?? "");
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
  const [perm, setPerm] = useState<PermissionValue>(EMPTY_PERMISSION);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<UploadResult[] | null>(null);
  const [showUpload, setShowUpload] = useState(false);

  const load = useCallback(() => {
    if (role !== "hr") return;
    const qs = new URLSearchParams();
    if (status) qs.set("status", status);
    if (permission) qs.set("permission", permission);
    if (q.trim()) qs.set("q", q.trim());
    if (skill.trim()) qs.set("skill", skill.trim());
    if (experience.trim()) qs.set("experience", experience.trim());
    if (education.trim()) qs.set("education", education.trim());
    qs.set("page", String(page));
    qs.set("page_size", String(PAGE_SIZE));
    api<Paged<PoolCandidateSummary>>(`/api/candidates?${qs}`, role)
      .then(setData)
      .catch((e: ApiError) => setError(e.message));
  }, [role, status, permission, q, skill, experience, education, page]);
  // A new filter starts again from page 1.
  useEffect(() => setPage(1), [status, permission, q, skill, experience, education]);

  useEffect(load, [load]);
  useEffect(() => {
    if (!rows?.some((r) => ["uploaded", "queued", "processing"].includes(r.cv_status ?? ""))) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [rows, load]);

  const upload = async () => {
    setBusy(true);
    setError(null);
    setResults(null);
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    if (source.trim()) form.append("source", source.trim());
    form.append("permission_status", perm.status);
    if (perm.status === "granted") {
      form.append("permission_scope", perm.scope);
      form.append("permission_method", perm.method);
    }
    if (perm.evidence) form.append("permission_evidence", perm.evidence);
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
        <PageHeader title="Kho ứng viên" />
        <Hint>Kho ứng viên chứa thông tin cá nhân nên chỉ HR xem và quản lý. Hiring Manager xem ứng viên phù hợp ở trang từng vị trí hoặc “Đối sánh & đánh giá”.</Hint>
      </div>
    );
  }

  const grantedNoMethod = perm.status === "granted" && !perm.method.trim();

  return (
    <div className="space-y-5">
      <PageHeader
        title="Kho ứng viên"
        subtitle="Mỗi người là một hồ sơ, có nhiều phiên bản CV. Agent chỉ đối sánh và đánh giá khi đã ghi nhận ứng viên đồng ý cho xử lý dữ liệu, trong đúng phạm vi đã đồng ý."
      />
      <div>
        <Button onClick={() => setShowUpload((v) => !v)} variant={showUpload ? "secondary" : "primary"}>
          {showUpload ? "Đóng" : "+ Tải CV vào kho"}
        </Button>
      </div>

      {showUpload ? (
        <Card title="Tải CV vào kho">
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
          <PermissionForm value={perm} onChange={setPerm} statuses={["pending", "granted"]} />
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={upload} loading={busy} disabled={!files.length || grantedNoMethod}>
              {`Tải ${files.length || ""} CV lên`.replace("  ", " ")}
            </Button>
            {grantedNoMethod ? <span className="text-sm text-orange">Cần ghi phương thức đồng ý.</span> : null}
          </div>
          {results ? (
            <ul className="space-y-1 text-sm">
              {results.map((r, i) => (
                <li key={i}>
                  <b>{r.filename}</b>:{" "}
                  {r.status === "uploaded" ? (
                    <span className="text-emerald-700">đã nhận, agent đang đọc CV</span>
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
        <select className={`${inputClass} w-auto`} value={permission} onChange={(e) => setPermission(e.target.value)} aria-label="Lọc theo quyền dữ liệu">
          <option value="">Mọi trạng thái quyền</option>
          {(Object.keys(PERMISSION_LABEL) as PermissionStatus[]).map((p) => (
            <option key={p} value={p}>
              Quyền: {PERMISSION_LABEL[p]}
            </option>
          ))}
        </select>
      </div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <input className={inputClass} placeholder="Từ khóa: tên, mã, kỹ năng" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Tìm ứng viên" />
        <input className={inputClass} placeholder="Kỹ năng (ví dụ: SQL)" value={skill} onChange={(e) => setSkill(e.target.value)} aria-label="Lọc theo kỹ năng" />
        <input className={inputClass} placeholder="Kinh nghiệm: chức danh, công ty" value={experience} onChange={(e) => setExperience(e.target.value)} aria-label="Lọc theo kinh nghiệm" />
        <input className={inputClass} placeholder="Học vấn: ngành, trường" value={education} onChange={(e) => setEducation(e.target.value)} aria-label="Lọc theo học vấn" />
      </div>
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
                  <th className="py-2 pr-3">Hồ sơ</th>
                  <th className="py-2 pr-3">Quyền xử lý dữ liệu</th>
                  <th className="py-2 pr-3">CV mới nhất</th>
                  <th className="py-2 pr-3">Kỹ năng</th>
                  <th className="py-2 pr-3 text-right">Vị trí phù hợp</th>
                  <th className="py-2 pr-3">Liên hệ</th>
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
                        {r.code} · {fmtTime(r.created_at)}
                      </div>
                    </td>
                    <td className="py-2 pr-3">
                      <span className={pill(r.status === "active" ? "green" : r.status === "needs_review" ? "orange" : r.status === "restricted" ? "red" : "gray")}>{r.status_label}</span>
                    </td>
                    <td className="py-2 pr-3">
                      <span className={pill(PERMISSION_TONE[r.permission] ?? "gray")}>{r.permission_label}</span>
                      {r.permission_scope ? <div className="text-xs text-muted">{r.permission_scope === "talent_pool" ? "Talent Pool" : "Vị trí đang mở"}</div> : null}
                    </td>
                    <td className="py-2 pr-3 text-xs">{r.cv_status_label ?? "–"}</td>
                    <td className="max-w-xs py-2 pr-3 text-xs text-muted">{r.skills.slice(0, 5).join(", ") || "–"}</td>
                    <td className="py-2 pr-3 text-right">{r.match_count}</td>
                    <td className="py-2 pr-3">
                      {r.contact ? <span className={pill(CONTACT_TONE[r.contact.status] ?? "gray")}>{CONTACT_LABEL[r.contact.status]}</span> : <span className="text-xs text-muted">–</span>}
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
