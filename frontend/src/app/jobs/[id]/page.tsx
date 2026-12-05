"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { AddFromPool } from "@/components/AddFromPool";
import { AgentActivity } from "@/components/AgentActivity";
import { ContactsList } from "@/components/ContactsList";
import { FlowHeader } from "@/components/Flow";
import { JDPanel } from "@/components/JDPanel";
import { MatchTable } from "@/components/MatchTable";
import { PositionAnalytics } from "@/components/PositionAnalytics";
import { SpecialRequirementsPanel } from "@/components/SpecialRequirements";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, StatusBadge, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { nextStep, stageOf } from "@/lib/flow";
import { JOB_TONE, fmtTime, pill } from "@/lib/format";
import { ROLE_LABELS, useRole } from "@/lib/role";
import type { JobDetail, Match } from "@/lib/types";

const TABS = [
  { key: "tong-quan", label: "JD" },
  { key: "rubric", label: "Tiêu chí đánh giá" },
  { key: "ung-vien", label: "Ứng viên" },
  { key: "danh-gia", label: "Đánh giá" },
  { key: "lien-he", label: "Liên hệ" },
] as const;
type TabKey = (typeof TABS)[number]["key"];
// Links from older pages still use the former tab names.
const OLD_TABS: Record<string, TabKey> = { jd: "tong-quan", "lich-su": "tong-quan" };
// What the "Đánh giá" tab lists: candidates the evaluation agent worked on, or should again.
const EVAL_STATUSES = ["evaluated", "evaluating", "evaluation_pending", "stale", "error"];

const LIFECYCLE: { action: string; label: string; from: string[]; confirm: string; danger?: boolean }[] = [
  { action: "pause", label: "Tạm dừng", from: ["open"], confirm: "HR không thêm được ứng viên mới vào vị trí này cho tới khi mở lại. Kết quả hiện có vẫn giữ." },
  { action: "reopen", label: "Mở lại", from: ["paused"], confirm: "Vị trí trở lại trạng thái Đang mở; HR lại thêm được ứng viên từ Candidate Pool." },
  { action: "close", label: "Đóng vị trí", from: ["open", "paused"], confirm: "Vị trí ngừng tuyển. Kết quả đánh giá và lịch sử liên hệ vẫn được giữ để tra cứu." },
  { action: "cancel", label: "Hủy vị trí", from: ["draft", "pending_approval", "paused"], confirm: "Vị trí bị hủy, không mở nữa. Lịch sử vẫn được giữ.", danger: true },
];

export default function PositionPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { role } = useRole();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [tab, setTab] = useState<TabKey | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [chosen, setChosen] = useState<number[]>([]);
  const [reeval, setReeval] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
    const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ title: "", department: "" });

  const load = useCallback(() => {
    if (!/^\d+$/.test(id)) return;
    api<JobDetail>(`/api/jobs/${id}`, role).then(setJob).catch((e: ApiError) => setError(e.message));
    api<Match[]>(`/api/jobs/${id}/matches`, role).then(setMatches).catch(() => setMatches([]));
  }, [id, role]);

  useEffect(load, [load]);
  // "Sửa" from the positions list opens the edit form directly.
  useEffect(() => {
    if (!job || editing || !new URLSearchParams(window.location.search).has("sua")) return;
    setForm({ title: job.custom_title ?? job.display_title ?? "", department: job.department ?? "" });
    setEditing(true);
    window.history.replaceState(null, "", window.location.pathname + window.location.hash);
  }, [job, editing]);
  // While agents work on this position (matching / evaluating), refresh every few seconds.
  useEffect(() => {
    if (!job || job.counts.in_progress === 0) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [job, load]);

  useEffect(() => {
    const fromHash = () => {
      const raw = window.location.hash.replace("#", "");
      const h = (OLD_TABS[raw] ?? raw) as TabKey;
      if (TABS.some((t) => t.key === h)) setTab(h);
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);

  const go = (k: TabKey) => {
    setTab(k);
    window.history.replaceState(null, "", `#${k}`);
  };

  const act = async (key: string, path: string, body?: unknown) => {
    setBusy(key);
    setError(null);
    try {
      await api(path, role, { method: path.endsWith(`/api/jobs/${id}`) ? "DELETE" : "POST", body: JSON.stringify(body ?? {}) });
      if (key === "delete") {
        router.push("/jobs");
        return;
      }
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  const reevaluate = async () => {
    setBusy("reeval");
    setError(null);
    try {
      const out = await api<{ requested: number; skipped: { reason: string; candidate_code?: string }[] }>(
        `/api/jobs/${id}/reevaluate`, role, { method: "POST", body: JSON.stringify({ match_ids: chosen }) });
      setReeval(`Đã gửi ${out.requested} ứng viên cho agent đánh giá lại.` +
        (out.skipped.length ? ` Bỏ qua ${out.skipped.length}: ${out.skipped.map((s) => `${s.candidate_code ?? ""} ${s.reason}`).join("; ")}` : ""));
      setChosen([]);
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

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

  if (!/^\d+$/.test(id)) return <ErrorText message="Đường dẫn không hợp lệ." />;
  if (error && !job) return <ErrorText message={error} />;
  if (!job) return <Loading />;

  const step = nextStep(job);
  const latest = job.latest_rubric;
  const current: TabKey = tab ?? step.tab ?? (["open", "paused", "closed"].includes(job.status) ? "ung-vien" : "tong-quan");
  const evaluated = (matches ?? []).filter((m) => EVAL_STATUSES.includes(m.status));
  const stale = evaluated.filter((m) => m.status === "stale");
  const canAdd = role === "hr" && job.status === "open" && !!job.locked_rubric;

  return (
    <VStack gap={5}>
      <div className="flex flex-wrap items-end justify-between gap-3">
      <PageHeader
        back={{ href: "/jobs", label: "Danh sách vị trí" }}
        title={job.display_title || job.title}
        badge={<span className={pill(JOB_TONE[job.status] ?? "gray")}>{job.status_label}</span>}
        subtitle={
          <span>
            {job.department ? `${job.department} · ` : ""}JD phiên bản {job.jd_version ?? 1}
            {job.locked_rubric ? ` · rubric v${job.locked_rubric.version} đã khóa` : ""}
            {job.opened_at ? ` · mở từ ${fmtTime(job.opened_at)}` : ""}
          </span>
        }
      />
        {role === "hr" && !editing ? (
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              onClick={() => {
                setForm({ title: job.custom_title ?? job.display_title ?? "", department: job.department ?? "" });
                setEditing(true);
              }}
            >
              Sửa thông tin
            </Button>
            <ConfirmButton
              variant="ghost"
              actionVariant="destructive"
              confirmTitle="Xóa vĩnh viễn vị trí này?"
              confirmText="Xóa JD, mọi phiên bản tiêu chí, kết quả ghép và đánh giá của vị trí. Ứng viên trong kho vẫn giữ. Không thể hoàn tác. Muốn giữ lịch sử thì dùng “Đóng vị trí”."
              confirmLabel="Xóa vĩnh viễn"
              loading={busy === "delete"}
              onConfirm={() => act("delete", `/api/jobs/${id}`)}
            >
              Xóa vị trí
            </ConfirmButton>
          </div>
        ) : null}
      </div>

      {editing ? (
        <Card title="Sửa thông tin vị trí">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm">
              Tên vị trí
              <input className={inputClass} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </label>
            <label className="text-sm">
              Bộ phận
              <input className={inputClass} value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} />
            </label>
          </div>
          <Hint>Nội dung JD sửa ở tab “JD”; tiêu chí đánh giá ở tab “Tiêu chí đánh giá”.</Hint>
          <div className="flex gap-2">
            <Button size="sm" onClick={savePosition}>
              Lưu thay đổi
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
              Hủy
            </Button>
          </div>
        </Card>
      ) : null}

      <FlowHeader stage={stageOf(job)} step={step} jobId={job.id} onTab={(t) => go(t)} ended={job.status === "closed" || job.status === "cancelled"} />

      <ErrorText message={error} />

      <nav className="flex flex-wrap gap-1 border-b border-border" role="tablist" aria-label="Các phần của vị trí tuyển dụng">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={current === t.key}
            onClick={() => go(t.key)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${current === t.key ? "border-accent font-semibold text-navy" : "border-transparent text-muted hover:text-foreground"}`}
          >
            {t.label}
            {t.key === "ung-vien" && job.counts.matches ? <span className="ml-1 text-xs text-muted">({job.counts.matches})</span> : null}
            {t.key === "danh-gia" && job.counts.evaluated ? <span className="ml-1 text-xs text-muted">({job.counts.evaluated})</span> : null}
            {t.key === "danh-gia" && job.counts.stale ? <span className="ml-1 text-xs text-orange">· {job.counts.stale} cần đánh giá lại</span> : null}
          </button>
        ))}
      </nav>

      {current === "tong-quan" ? <JDPanel key={job.jd_version ?? 0} job={job} onChanged={load} onProposed={() => go("rubric")} /> : null}

      {current === "rubric" ? (
        <Card title="Tiêu chí đánh giá (rubric)">
          {!latest ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-background p-3 text-sm">
              <span>Chưa có rubric. Agent đề xuất rubric từ nội dung JD.</span>
              {role === "hr" ? <Button size="sm" onClick={() => go("tong-quan")}>Mở tab JD để đề xuất rubric</Button> : null}
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-background p-3">
              <div className="space-y-1 text-sm">
                <p>
                  <b className="text-navy">Phiên bản {latest.version}</b> <StatusBadge status={latest.status} />
                </p>
                <p className="text-muted">
                  {latest.status === "draft"
                    ? job.rubric_outdated
                      ? "JD đã đổi sau khi đề xuất rubric. Đề xuất lại ở phần JD hoặc tự chỉnh rubric trước khi gửi."
                      : "Bản nháp. HR rà soát, chỉnh sửa rồi gửi Hiring Manager phê duyệt ngay trên trang rubric."
                    : latest.status === "hr_reviewed"
                      ? `Đang chờ ${ROLE_LABELS.hiring_manager} phê duyệt. Phê duyệt hoặc yêu cầu chỉnh sửa trên trang rubric.`
                      : `Đã phê duyệt và khóa${job.opened_at ? `, vị trí mở từ ${fmtTime(job.opened_at)}` : ""}. Agent dùng bản này để đánh giá.`}
                </p>
              </div>
              <Link href={`/rubrics/${latest.id}`} className="skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md">
                <span>
                  {latest.status === "draft" && role === "hr"
                    ? "Rà soát và gửi phê duyệt →"
                    : latest.status === "hr_reviewed" && role === "hiring_manager"
                      ? "Xem và phê duyệt →"
                      : "Xem rubric →"}
                </span>
              </Link>
            </div>
          )}
          {role === "hr" && latest?.status === "approved_locked" && ["open", "paused"].includes(job.status) ? (
            <div>
              <ConfirmButton
                variant="secondary"
                confirmTitle="Tạo rubric phiên bản mới?"
                confirmText="Rubric đã khóa không sửa được. Hệ thống tạo bản nháp mới từ bản đang dùng; sau khi Hiring Manager duyệt, kết quả theo rubric cũ được giữ và đánh dấu “cần đánh giá lại”."
                confirmLabel="Tạo phiên bản mới"
                loading={busy === "newver"}
                onConfirm={() => act("newver", `/api/jobs/${id}/new-rubric-version`)}
              >
                Thay đổi tiêu chí (tạo phiên bản mới)
              </ConfirmButton>
            </div>
          ) : null}
          {job.rubrics.length > 1 ? (
            <details className="text-sm">
              <summary className="cursor-pointer text-muted">Các phiên bản trước ({job.rubrics.length - 1})</summary>
              <ul className="mt-2 divide-y divide-border">
                {job.rubrics
                  .filter((r) => r.id !== latest?.id)
                  .map((r) => (
                    <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                      <Link href={`/rubrics/${r.id}`} className="text-accent hover:underline">
                        Phiên bản {r.version}
                        <span className="ml-2 text-xs text-muted">
                          {r.jd_version ? `từ JD phiên bản ${r.jd_version} · ` : ""}
                          {fmtTime(r.created_at)}
                        </span>
                      </Link>
                      <StatusBadge status={r.status} />
                    </li>
                  ))}
              </ul>
            </details>
          ) : null}
        </Card>
      ) : null}

      {current === "rubric" ? (
        <SpecialRequirementsPanel key={`sr-${job.id}-${job.rubrics[0]?.status ?? ""}`} jobId={job.id}
          editable={!["closed", "cancelled"].includes(job.status)} onChanged={load} />
      ) : null}

      {current === "ung-vien" ? (
        <Card title="Ứng viên của vị trí">
          {canAdd ? (
            <AddFromPool jobId={job.id} open onAdded={load} inJob={(matches ?? []).map((m) => m.pool_candidate_id)} />
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border-l-4 border-orange bg-orange/5 p-4 text-sm">
              <span>
                {job.status === "paused"
                  ? "Vị trí đang tạm dừng: mở lại vị trí để thêm ứng viên."
                  : job.status === "closed" || job.status === "cancelled"
                    ? "Vị trí đã đóng: không thêm ứng viên mới."
                    : "Vị trí chưa mở. Cần Hiring Manager phê duyệt và khóa rubric trước, rồi HR mới chọn ứng viên."}
              </span>
              {!["open", "paused", "closed", "cancelled"].includes(job.status) ? (
                <Button size="sm" variant="secondary" onClick={() => go("rubric")}>Xem tiêu chí đánh giá</Button>
              ) : null}
            </div>
          )}
          {role === "hr" ? (
            <Hint>
              CV được lưu ở <Link href="/candidates" className="font-semibold text-accent hover:underline">Candidate Pool</Link> (menu trên cùng).
              Tải CV vào đó trước, rồi quay lại đây để chọn. Agent chỉ matching và đánh giá những người HR chọn.
            </Hint>
          ) : null}
          {matches === null ? (
            <Loading />
          ) : (
            <MatchTable matches={matches} showJob={false} onChanged={load} removable
              empty={canAdd ? "Chưa có ứng viên nào. Bấm “+ Thêm ứng viên từ Candidate Pool” ở trên để chọn." : "Chưa có ứng viên nào."} />
          )}
        </Card>
      ) : null}

      {current === "danh-gia" ? (
        <div className="space-y-4">
          <Card title="Kết quả đánh giá theo rubric">
            <Hint>Mỗi kết quả gắn với đúng phiên bản CV và phiên bản rubric. Khi CV hoặc rubric đổi, kết quả cũ được giữ và chuyển sang “Cần đánh giá lại”; HR chọn người cần đánh giá lại.</Hint>
            {role === "hr" && job.status === "open" && evaluated.length ? (
              <div className="flex flex-wrap items-center gap-2 rounded-lg bg-background p-3 text-sm">
                <span className="mr-auto">
                  {chosen.length ? <>Đã chọn <b>{chosen.length}</b> ứng viên.</> : "Tích chọn ứng viên cần đánh giá lại."}
                  {stale.length ? <> {stale.length} kết quả đã cũ (CV hoặc rubric đã đổi).</> : null}
                </span>
                {stale.length ? (
                  <Button size="sm" variant="ghost" onClick={() => setChosen(stale.map((m) => m.id))}>Chọn các kết quả đã cũ</Button>
                ) : null}
                <Button size="sm" disabled={!chosen.length} loading={busy === "reeval"} onClick={reevaluate}>
                  {`Đánh giá lại ${chosen.length || ""} ứng viên đã chọn`}
                </Button>
              </div>
            ) : null}
            {reeval ? <p className="text-sm text-emerald-700">{reeval}</p> : null}
            {matches === null ? (
              <Loading />
            ) : (
              <MatchTable matches={evaluated} showJob={false} onChanged={load}
                selected={chosen} onToggle={role === "hr" ? (m) => setChosen((c) => (c.includes(m.id) ? c.filter((x) => x !== m.id) : [...c, m.id])) : undefined}
                empty="Chưa có ứng viên nào được đánh giá. Thêm ứng viên ở tab “Ứng viên”." />
            )}
          </Card>
          {job.counts.evaluated ? (
            <details className="rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
              <summary className="cursor-pointer font-semibold text-navy">Thống kê và so sánh ứng viên đã đánh giá</summary>
              <div className="mt-4">
                <PositionAnalytics jobId={job.id} />
              </div>
            </details>
          ) : null}
        </div>
      ) : null}

      {current === "lien-he" ? (
        <Card title="Liên hệ ứng viên của vị trí">
          <Hint>HR liên hệ ngoài hệ thống, rồi ghi nhận kết quả ở trang đánh giá của ứng viên. Hệ thống không tự liên hệ ứng viên.</Hint>
          <ContactsList jobId={job.id} showJob={false} />
        </Card>
      ) : null}

      {current === "tong-quan" ? (
        <details className="rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
          <summary className="cursor-pointer font-semibold text-navy">Lịch sử của vị trí (phiên bản JD, agent và con người)</summary>
          <div className="mt-4 space-y-4">
            <ul className="divide-y divide-border text-sm">
              {job.jd_versions.map((v) => (
                <li key={v.id} className="py-2">
                  <b>JD phiên bản {v.version}</b> · {v.source_label} · {fmtTime(v.created_at)}
                  {v.note ? <span className="text-muted"> · “{v.note}”</span> : null}
                </li>
              ))}
            </ul>
            <AgentActivity jobId={job.id} title="Nhật ký của vị trí" />
          </div>
        </details>
      ) : null}

      {role === "hr" && LIFECYCLE.some((l) => l.from.includes(job.status)) ? (
        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-4">
          <span className="mr-auto text-xs text-muted">Trạng thái vị trí</span>
          {LIFECYCLE.filter((l) => l.from.includes(job.status)).map((l) => (
            <ConfirmButton
              key={l.action}
              variant={l.danger ? "ghost" : "secondary"}
              actionVariant={l.danger ? "destructive" : "primary"}
              confirmTitle={`${l.label}?`}
              confirmText={l.confirm}
              confirmLabel={l.label}
              loading={busy === l.action}
              onConfirm={() => act(l.action, `/api/jobs/${id}/${l.action}`, { reason: null })}
            >
              {l.label}
            </ConfirmButton>
          ))}
        </div>
      ) : null}
    </VStack>
  );
}
