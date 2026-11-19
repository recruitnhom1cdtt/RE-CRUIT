"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { VStack } from "@astryxdesign/core/VStack";
import { Comparison } from "@/components/Comparison";
import { RunLauncher } from "@/components/RunLauncher";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, StatusBadge, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { cleanFilename, useIdentities } from "@/lib/identity";
import { useRole } from "@/lib/role";
import { DecisionBadge } from "@/components/DecisionPanel";
import {
  DECISION_LABEL,
  PARSE_STATUS_LABEL,
  type Decision,
  type DecisionStatus,
  type JobDetail,
  type ParseStatus,
  type Rubric,
  type RubricRef,
} from "@/lib/types";

type JobCandidate = {
  candidate_id: string;
  file_sha256: string;
  run_id: number;
  rubric_id: number;
  rubric_version: number;
  created_at: string;
  parse_status: ParseStatus;
  screening_error: string | null;
  total_score: number | null;
  must_have_flags: string[];
  full_name: string | null;
  original_filename: string | null;
  decision: Decision | null;
};

const TABS = [
  { key: "ung-vien", label: "Ứng viên" },
  { key: "rubric", label: "Rubric" },
  { key: "sang-loc", label: "Sàng lọc CV" },
  { key: "noi-dung-jd", label: "Nội dung JD" },
] as const;
type TabKey = (typeof TABS)[number]["key"];

export default function PositionPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [deleting, setDeleting] = useState(false);
  const deleteJob = async () => {
    setDeleting(true);
    setError(null);
    try {
      await api(`/api/jobs/${id}`, role, { method: "DELETE" });
      router.push("/jobs");
    } catch (e) {
      setError((e as ApiError).message);
      setDeleting(false);
    }
  };
  const { role } = useRole();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [rubrics, setRubrics] = useState<RubricRef[]>([]);
  const [cands, setCands] = useState<JobCandidate[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<TabKey>("ung-vien");
  const [query, setQuery] = useState("");
  const [sortByScore, setSortByScore] = useState(true);
  const [groupSame, setGroupSame] = useState(true);
  const [decisionFilter, setDecisionFilter] = useState<DecisionStatus | "all" | "undecided">("all");
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ title: "", department: "" });

  const savePosition = async () => {
    setError(null);
    try {
      await api(`/api/jobs/${id}`, role, { method: "PATCH", body: JSON.stringify(form) });
      setEditing(false);
      load();
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  const load = useCallback(() => {
    if (!/^\d+$/.test(id)) return;
    api<JobDetail>(`/api/jobs/${id}`, role).then(setJob).catch((e: ApiError) => setError(e.message));
    api<RubricRef[]>(`/api/jobs/${id}/rubrics`, role).then(setRubrics).catch(() => undefined);
    api<JobCandidate[]>(`/api/jobs/${id}/candidates`, role).then(setCands).catch(() => setCands([]));
  }, [id, role]);

  useEffect(load, [load]);

  // Tab from the URL hash (#ung-vien, #rubric…) so links can open a specific tab.
  useEffect(() => {
    const fromHash = () => {
      const h = window.location.hash.replace("#", "") as TabKey;
      if (TABS.some((t) => t.key === h)) setTab(h);
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);

  // A new position has no candidates yet: open the step that comes next.
  useEffect(() => {
    if (!job || cands === null || window.location.hash) return;
    if (cands.length === 0) setTab(rubrics.some((r) => r.status === "approved_locked") ? "sang-loc" : "rubric");
  }, [job, cands, rubrics]);

  const go = (k: TabKey) => {
    setTab(k);
    window.history.replaceState(null, "", `#${k}`);
  };

  // How many times each CV file was screened for this position (list is newest first).
  const timesScreened = useMemo(() => {
    const m: Record<string, number> = {};
    (cands ?? []).forEach((c) => (m[c.file_sha256] = (m[c.file_sha256] ?? 0) + 1));
    return m;
  }, [cands]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    let list = (cands ?? []).filter(
      (c) => !q || [c.full_name, c.original_filename, c.candidate_id].some((v) => v?.toLowerCase().includes(q)),
    );
    if (groupSame) {
      const seen = new Set<string>();
      list = list.filter((c) => (seen.has(c.file_sha256) ? false : (seen.add(c.file_sha256), true))); // keep the newest screening
    }
    if (decisionFilter === "undecided") list = list.filter((c) => !c.decision);
    else if (decisionFilter !== "all") list = list.filter((c) => c.decision?.status === decisionFilter);
    return sortByScore ? [...list].sort((a, b) => (b.total_score ?? -1) - (a.total_score ?? -1)) : list;
  }, [cands, query, sortByScore, groupSame, decisionFilter]);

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
    return <ErrorText message={`Không có vị trí “${id}”. Muốn tải JD mới, vào Vị trí tuyển dụng và dùng khung “Tải JD mới”.`} />;
  if (!job) return error ? <ErrorText message={error} /> : <Loading />;

  const scored = (cands ?? []).filter((c) => c.total_score !== null);
  const uniqueCvs = Object.keys(timesScreened).length;
  const top = scored.length ? Math.max(...scored.map((c) => c.total_score ?? 0)) : null;
  const latest = rubrics[0];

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
    <VStack gap={5}>
      <PageHeader
        back={{ href: "/jobs", label: "Vị trí tuyển dụng" }}
        title={job.display_title || job.title}
        badge={latest ? <StatusBadge status={latest.status} /> : <Badge variant="neutral" label="Chưa có rubric" />}
        subtitle={
          <>
            {job.department ? <b>{job.department} · </b> : null}
            {`${job.source_filename ?? ""} · ${uniqueCvs} ứng viên (${cands?.length ?? 0} lượt chấm) · điểm cao nhất ${top !== null ? top.toFixed(1) : "–"}`}
            {role === "hr" && !editing ? (
              <button
                type="button"
                className="ml-3 text-accent hover:underline"
                onClick={() => {
                  setForm({ title: job.custom_title ?? job.display_title ?? "", department: job.department ?? "" });
                  setEditing(true);
                }}
              >
                Sửa tên vị trí, phòng ban
              </button>
            ) : null}
          </>
        }
      />

      {role === "hr" ? (
        <div className="-mt-3 flex justify-end">
          <ConfirmButton
            variant="ghost"
            actionVariant="destructive"
            confirmTitle="Xóa vị trí tuyển dụng này?"
            confirmText="Xóa vĩnh viễn JD, mọi phiên bản rubric (kể cả rubric đã khóa), mọi lượt sàng lọc, CV, điểm, câu hỏi và quyết định của vị trí này. Không thể hoàn tác. Nếu chỉ muốn tạm ẩn, dùng nút “Ẩn” ở danh sách vị trí."
            confirmLabel="Xóa vĩnh viễn"
            loading={deleting}
            onConfirm={deleteJob}
          >
            Xóa vị trí
          </ConfirmButton>
        </div>
      ) : null}

      {editing ? (
        <Card title="Thông tin vị trí tuyển dụng">
          <div className="grid gap-3 md:grid-cols-2">
            <label className="text-sm">
              Tên vị trí
              <input className={inputClass} value={form.title} maxLength={300} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </label>
            <label className="text-sm">
              Phòng ban
              <input
                className={inputClass}
                value={form.department}
                maxLength={200}
                placeholder="Ví dụ: Phòng Phân tích nghiệp vụ"
                onChange={(e) => setForm({ ...form, department: e.target.value })}
              />
            </label>
          </div>
          <div className="flex gap-2">
            <Button size="sm" onClick={savePosition}>
              Lưu
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
              Hủy
            </Button>
          </div>
          <Hint>Để trống tên vị trí thì hệ thống dùng tên do AI đọc từ JD.</Hint>
        </Card>
      ) : null}

      <ErrorText message={error} />

      <nav className="flex flex-wrap gap-1 border-b border-border" role="tablist" aria-label="Các phần của vị trí tuyển dụng">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => go(t.key)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === t.key ? "border-accent font-medium text-foreground" : "border-transparent text-muted hover:text-foreground"}`}
          >
            {t.label}
            {t.key === "ung-vien" && cands?.length ? <span className="ml-1 text-xs text-muted">({uniqueCvs})</span> : null}
          </button>
        ))}
      </nav>

      {tab === "ung-vien" ? (
        <Card title="Ứng viên của vị trí này">
          {cands === null ? (
            <Loading />
          ) : cands.length === 0 ? (
            <Hint>
              Chưa có ứng viên. {latest?.status === "approved_locked" ? "Sang tab “Sàng lọc CV” để tải CV." : "Rubric cần được duyệt và khóa trước (tab “Rubric”)."}
            </Hint>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-3">
                <input
                  className={`${inputClass} max-w-xs`}
                  placeholder="Tìm theo tên, tên file hoặc mã ứng viên"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  aria-label="Tìm ứng viên"
                />
                <label className="flex items-center gap-1.5 text-sm">
                  <input type="checkbox" checked={sortByScore} onChange={(e) => setSortByScore(e.target.checked)} />
                  Sắp xếp theo điểm (cao → thấp)
                </label>
                <label className="flex items-center gap-1.5 text-sm">
                  <input type="checkbox" checked={groupSame} onChange={(e) => setGroupSame(e.target.checked)} />
                  Gộp CV được chấm nhiều lần (chỉ hiện lần mới nhất)
                </label>
                <label className="flex items-center gap-1.5 text-sm">
                  Quyết định:
                  <select
                    className={`${inputClass} w-auto`}
                    value={decisionFilter}
                    onChange={(e) => setDecisionFilter(e.target.value as typeof decisionFilter)}
                  >
                    <option value="all">Tất cả</option>
                    <option value="undecided">Chưa quyết định</option>
                    {(Object.keys(DECISION_LABEL) as DecisionStatus[]).map((s) => (
                      <option key={s} value={s}>
                        {DECISION_LABEL[s]}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-muted">
                    <tr>
                      <th className="py-2 pr-3">Ứng viên</th>
                      <th className="py-2 pr-3 text-right">Điểm</th>
                      <th className="py-2 pr-3">Cờ Must-have</th>
                      <th className="py-2 pr-3">Quyết định</th>
                      <th className="py-2 pr-3">Rubric</th>
                      <th className="py-2 pr-3">Lượt sàng lọc</th>
                      <th className="py-2">Ngày</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map((c) => (
                      <tr key={c.candidate_id} className="border-t border-border align-top">
                        <td className="py-2 pr-3">
                          {c.parse_status === "parsed" ? (
                            <Link href={`/runs/${c.run_id}/candidates/${c.candidate_id}`} className="font-medium text-accent hover:underline">
                              {c.full_name || cleanFilename(c.original_filename) || c.candidate_id}
                            </Link>
                          ) : (
                            <span className="font-medium">{c.full_name || cleanFilename(c.original_filename) || c.candidate_id}</span>
                          )}
                          <div className="text-xs text-muted">
                            <span className="font-mono">{c.candidate_id}</span>
                            {c.original_filename ? ` · ${cleanFilename(c.original_filename)}` : ""}
                            {c.parse_status !== "parsed" ? ` · ${PARSE_STATUS_LABEL[c.parse_status]}` : ""}
                            {c.screening_error ? ` · chưa chấm được` : ""}
                            {groupSame && timesScreened[c.file_sha256] > 1 ? (
                              <span className="text-amber-700 dark:text-amber-400"> · đã chấm {timesScreened[c.file_sha256]} lần (bỏ gộp để xem hết)</span>
                            ) : null}
                          </div>
                        </td>
                        <td className="py-2 pr-3 text-right font-medium tabular-nums">{c.total_score === null ? "—" : c.total_score.toFixed(1)}</td>
                        <td className="py-2 pr-3">
                          {c.total_score === null ? (
                            <span className="text-muted">—</span>
                          ) : c.must_have_flags.length ? (
                            <Badge variant="warning" label={`⚑ ${c.must_have_flags.length} tiêu chí`} />
                          ) : (
                            <Badge variant="neutral" label="Không" />
                          )}
                        </td>
                        <td className="py-2 pr-3" title={c.decision?.note ?? undefined}>
                          <DecisionBadge decision={c.decision} />
                        </td>
                        <td className="py-2 pr-3">
                          <Link href={`/rubrics/${c.rubric_id}`} className="hover:underline">
                            Phiên bản {c.rubric_version}
                          </Link>
                        </td>
                        <td className="py-2 pr-3">
                          <Link href={`/runs/${c.run_id}`} className="text-accent hover:underline">
                            Lượt #{c.run_id}
                          </Link>
                        </td>
                        <td className="py-2 text-muted">{new Date(c.created_at).toLocaleDateString("vi-VN")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Hint>
                Điểm chỉ so sánh được giữa các ứng viên chấm theo <b>cùng một phiên bản rubric</b>. Shortlist và biểu đồ Radar ở ngay bên dưới; bấm “Lượt #…” để xem toàn bộ
                lượt đó.
              </Hint>
            </>
          )}
        </Card>
      ) : null}

      {tab === "ung-vien" && cands ? <RunComparisonPicker cands={cands} /> : null}

      {tab === "rubric" ? (
        <Card title="Rubric (bộ tiêu chí chấm)" actions={analyzeAction}>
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
      ) : null}

      {tab === "sang-loc" ? <RunLauncher jobId={job.id} rubrics={rubrics} /> : null}

      {tab === "noi-dung-jd" ? (
        <Card title="Nội dung JD đã trích xuất">
          <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap font-sans text-sm leading-relaxed">{job.raw_text}</pre>
        </Card>
      ) : null}
    </VStack>
  );
}

/** Radar + shortlist for one screening run of this position (latest by default), so they can be found again later. */
function RunComparisonPicker({ cands }: { cands: JobCandidate[] }) {
  const runIds = useMemo(
    () => [...new Set(cands.filter((c) => c.total_score !== null).map((c) => c.run_id))].sort((a, b) => b - a),
    [cands],
  );
  const [runId, setRunId] = useState<number | null>(null);
  const current = runId ?? runIds[0] ?? null;
  const ids = useIdentities(current);
  if (current === null) return null;
  return (
    <VStack gap={4}>
      <div className="flex flex-wrap items-center gap-3">
        <span className="brand-dash" aria-hidden />
        <h2 className="text-xl font-bold text-navy">So sánh ứng viên và biểu đồ Radar</h2>
        {runIds.length > 1 ? (
          <label className="flex items-center gap-2 text-sm">
            <span className="text-muted">Lượt sàng lọc:</span>
            <select
              value={current}
              onChange={(e) => setRunId(Number(e.target.value))}
              className="rounded-md border border-border bg-surface px-2 py-1"
              aria-label="Chọn lượt sàng lọc để so sánh"
            >
              {runIds.map((r) => (
                <option key={r} value={r}>
                  Lượt #{r}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span className="text-sm text-muted">Lượt #{current}</span>
        )}
      </div>
      <Comparison key={current} runId={current} identities={ids} />
    </VStack>
  );
}
