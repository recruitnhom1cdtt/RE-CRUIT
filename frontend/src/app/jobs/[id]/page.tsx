"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { VStack } from "@astryxdesign/core/VStack";
import { RunLauncher } from "@/components/RunLauncher";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, StatusBadge, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { cleanFilename } from "@/lib/identity";
import { useRole } from "@/lib/role";
import { PARSE_STATUS_LABEL, type JobDetail, type ParseStatus, type Rubric, type RubricRef } from "@/lib/types";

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
    return sortByScore ? [...list].sort((a, b) => (b.total_score ?? -1) - (a.total_score ?? -1)) : list;
  }, [cands, query, sortByScore, groupSame]);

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
        subtitle={`${job.source_filename ?? ""} · ${uniqueCvs} ứng viên (${cands?.length ?? 0} lượt chấm) · điểm cao nhất ${top !== null ? top.toFixed(1) : "–"}`}
      />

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
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-muted">
                    <tr>
                      <th className="py-2 pr-3">Ứng viên</th>
                      <th className="py-2 pr-3 text-right">Điểm</th>
                      <th className="py-2 pr-3">Cờ Must-have</th>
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
                Điểm chỉ so sánh được giữa các ứng viên chấm theo <b>cùng một phiên bản rubric</b>. Bấm “Lượt #…” để xem shortlist, biểu đồ radar và bảng so sánh của
                lượt đó.
              </Hint>
            </>
          )}
        </Card>
      ) : null}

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
