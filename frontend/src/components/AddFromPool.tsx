"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Button, ErrorText, Hint, Loading, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import { useRole } from "@/lib/role";
import type { Paged, PoolCandidateDetail, PoolCandidateSummary } from "@/lib/types";

const PAGE_SIZE = 10;

type SelectResult = { added: number; queued: number; reused: number; skipped: { candidate_code: string; reason: string }[] };

/** "Thêm ứng viên từ Candidate Pool": HR searches and filters the pool, previews profiles, ticks several
 * candidates and confirms. Searching never calls the AI; matching starts only after HR confirms. */
export function AddFromPool({ jobId, inJob, open, onAdded }: { jobId: number; inJob: number[]; open: boolean; onAdded: () => void }) {
  const { role } = useRole();
  const [show, setShow] = useState(false);
  const [q, setQ] = useState("");
  const [skill, setSkill] = useState("");
  const [experience, setExperience] = useState("");
  const [education, setEducation] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Paged<PoolCandidateSummary> | null>(null);
  const [picked, setPicked] = useState<Record<number, string>>({});
  const [preview, setPreview] = useState<number | null>(null);
  const [detail, setDetail] = useState<Record<number, PoolCandidateDetail>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SelectResult | null>(null);

  const load = useCallback(() => {
    if (!show) return;
    const qs = new URLSearchParams({ status: "active", cv_status: "completed", page: String(page), page_size: String(PAGE_SIZE) });
    if (q.trim()) qs.set("q", q.trim());
    if (skill.trim()) qs.set("skill", skill.trim());
    if (experience.trim()) qs.set("experience", experience.trim());
    if (education.trim()) qs.set("education", education.trim());
    api<Paged<PoolCandidateSummary>>(`/api/candidates?${qs}`, role).then(setData).catch((e: ApiError) => setError(e.message));
  }, [show, role, q, skill, experience, education, page]);
  useEffect(() => setPage(1), [q, skill, experience, education]);
  useEffect(() => {
    const t = setTimeout(load, 300);
    return () => clearTimeout(t);
  }, [load]);

  const togglePreview = (id: number) => {
    setPreview(preview === id ? null : id);
    if (!detail[id]) {
      api<PoolCandidateDetail>(`/api/candidates/${id}`, role)
        .then((d) => setDetail((x) => ({ ...x, [id]: d })))
        .catch((e: ApiError) => setError(e.message));
    }
  };

  const confirm = async () => {
    setBusy(true);
    setError(null);
    try {
      const ids = Object.keys(picked).map(Number);
      const out = await api<SelectResult>(`/api/jobs/${jobId}/candidates`, role, { method: "POST", body: JSON.stringify({ pool_candidate_ids: ids }) });
      setResult(out);
      setPicked({});
      onAdded();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  if (role !== "hr") return null;
  if (!open) return <Hint>Chỉ thêm được ứng viên khi vị trí đang mở (rubric đã được phê duyệt và khóa).</Hint>;
  const n = Object.keys(picked).length;

  if (!show) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-background p-3 text-sm">
        <span>CV trong Candidate Pool không tự thuộc vị trí nào. HR chọn ứng viên, agent mới matching và đánh giá.</span>
        <Button size="sm" onClick={() => { setShow(true); setResult(null); }}>+ Thêm ứng viên từ Candidate Pool</Button>
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-lg p-4 ring-1 ring-border">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <b className="text-navy">Thêm ứng viên từ Candidate Pool</b>
        <Button size="sm" variant="ghost" onClick={() => setShow(false)}>Đóng</Button>
      </div>
      <div className="grid gap-2 sm:grid-cols-4">
        <input className={inputClass} placeholder="Tìm theo tên, mã UV, kỹ năng…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Tìm ứng viên" />
        <input className={inputClass} placeholder="Kỹ năng (vd. SQL)" value={skill} onChange={(e) => setSkill(e.target.value)} aria-label="Lọc theo kỹ năng" />
        <input className={inputClass} placeholder="Kinh nghiệm (vd. kế toán)" value={experience} onChange={(e) => setExperience(e.target.value)} aria-label="Lọc theo kinh nghiệm" />
        <input className={inputClass} placeholder="Học vấn (vd. kinh tế)" value={education} onChange={(e) => setEducation(e.target.value)} aria-label="Lọc theo học vấn" />
      </div>
      <p className="text-xs text-muted">Chỉ hiện hồ sơ đang hoạt động, CV đã xử lý xong. Tìm kiếm không gọi AI.</p>
      <ErrorText message={error} />
      {data === null ? (
        <Loading />
      ) : data.items.length === 0 ? (
        <Hint>Không có hồ sơ phù hợp bộ lọc. Tải CV vào <Link href="/candidates" className="text-accent hover:underline">Candidate Pool</Link> trước.</Hint>
      ) : (
        <ul className="divide-y divide-border text-sm">
          {data.items.map((c) => {
            const already = inJob.includes(c.id);
            const d = detail[c.id];
            const prof = (d?.profile_versions?.[0]?.structured ?? {}) as { summary?: string; skills?: string[]; experience?: { title?: string; company?: string; duration?: string }[]; education?: { degree?: string; school?: string }[] };
            const cv = d?.cv_versions?.[0];
            return (
              <li key={c.id} className="py-2">
                <div className="flex flex-wrap items-center gap-3">
                  <input
                    type="checkbox"
                    aria-label={`Chọn ${c.code}`}
                    disabled={already}
                    checked={already || c.id in picked}
                    onChange={() => setPicked((p) => {
                      const x = { ...p };
                      if (c.id in x) delete x[c.id];
                      else x[c.id] = c.full_name || c.code;
                      return x;
                    })}
                  />
                  <div className="min-w-0 flex-1">
                    <span className="font-medium">{c.full_name || c.code}</span>
                    <span className="ml-2 font-mono text-xs text-muted">{c.code}</span>
                    {already ? <span className="ml-2 text-xs text-emerald-700">Đã có trong vị trí</span> : null}
                    {c.skills.length ? <div className="truncate text-xs text-muted">{c.skills.slice(0, 8).join(" · ")}</div> : null}
                  </div>
                  <button type="button" className="text-xs text-accent hover:underline" onClick={() => togglePreview(c.id)}>
                    {preview === c.id ? "Ẩn" : "Xem nhanh"}
                  </button>
                </div>
                {preview === c.id ? (
                  <div className="mt-2 space-y-1 rounded-lg bg-background p-3 text-xs">
                    {!d ? (
                      <Loading />
                    ) : (
                      <>
                        {prof.summary ? <p>{prof.summary}</p> : null}
                        {prof.skills?.length ? <p><b>Kỹ năng:</b> {prof.skills.join(", ")}</p> : null}
                        {prof.experience?.length ? (
                          <p><b>Kinh nghiệm:</b> {prof.experience.slice(0, 4).map((e) => [e.title, e.company, e.duration].filter(Boolean).join(" – ")).join("; ")}</p>
                        ) : null}
                        {prof.education?.length ? <p><b>Học vấn:</b> {prof.education.map((e) => [e.degree, e.school].filter(Boolean).join(", ")).join("; ")}</p> : null}
                        {cv ? (
                          <p className="text-muted">
                            CV phiên bản {cv.version}: {cv.original_filename ?? cv.file_type} · tải lên {fmtTime(cv.created_at)}
                            {d.cv_versions.length > 1 ? ` · ${d.cv_versions.length} phiên bản` : ""}
                            {d.matches.filter((m) => m.status !== "removed").length ? ` · đang ở ${d.matches.filter((m) => m.status !== "removed").length} vị trí` : ""}
                          </p>
                        ) : null}
                        <Link href={`/candidates/${c.id}`} target="_blank" className="font-semibold text-accent hover:underline">Mở hồ sơ đầy đủ ↗</Link>
                      </>
                    )}
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
      {data && data.total > PAGE_SIZE ? (
        <div className="flex items-center gap-2 text-xs">
          <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>← Trước</Button>
          <span>Trang {page}/{Math.ceil(data.total / PAGE_SIZE)} · {data.total} hồ sơ</span>
          <Button size="sm" variant="ghost" disabled={page * PAGE_SIZE >= data.total} onClick={() => setPage(page + 1)}>Sau →</Button>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
        <span className="text-sm">
          {n ? <>Đã chọn <b className="text-navy">{n}</b>: {Object.values(picked).join(", ")}</> : "Chưa chọn ai."}
          {n ? <span className="block text-xs text-muted">Mỗi ứng viên tốn khoảng 1 lượt gọi Gemini để matching, thêm vài lượt nếu được đánh giá.</span> : null}
        </span>
        <Button disabled={!n} loading={busy} onClick={confirm}>{`Xác nhận thêm ${n || ""} ứng viên vào vị trí`}</Button>
      </div>
      {result ? (
        <div className="rounded-lg bg-emerald-50 p-3 text-sm">
          Đã thêm {result.added} ứng viên. {result.queued ? `Agent đang matching ${result.queued} người; danh sách tự cập nhật.` : ""}
          {result.reused ? ` ${result.reused} người dùng lại kết quả cũ (CV và rubric không đổi).` : ""}
          {result.skipped.length ? (
            <ul className="mt-1 text-xs text-orange">
              {result.skipped.map((s) => <li key={s.candidate_code}>{s.candidate_code}: {s.reason}</li>)}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
