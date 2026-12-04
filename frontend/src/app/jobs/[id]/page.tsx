"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { AgentActivity } from "@/components/AgentActivity";
import { NextStepCard, Stepper } from "@/components/Flow";
import { JDPanel } from "@/components/JDPanel";
import { MatchTable } from "@/components/MatchTable";
import { PositionAnalytics } from "@/components/PositionAnalytics";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, StatusBadge, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { nextStep, stageOf } from "@/lib/flow";
import { JOB_TONE, fmtTime, pill } from "@/lib/format";
import { ROLE_LABELS, useRole } from "@/lib/role";
import type { JobDetail, Match } from "@/lib/types";

const TABS = [
  { key: "jd", label: "JD và trao đổi với agent" },
  { key: "rubric", label: "Rubric và phê duyệt" },
  { key: "ung-vien", label: "Ứng viên phù hợp" },
  { key: "lich-su", label: "Lịch sử" },
] as const;
type TabKey = (typeof TABS)[number]["key"];

const LIFECYCLE: { action: string; label: string; from: string[]; confirm: string; danger?: boolean }[] = [
  { action: "pause", label: "Tạm dừng", from: ["open"], confirm: "Agent sẽ không đối sánh ứng viên mới cho vị trí này cho tới khi mở lại. Kết quả hiện có vẫn giữ." },
  { action: "reopen", label: "Mở lại", from: ["paused"], confirm: "Vị trí trở lại trạng thái Đang mở và tham gia đối sánh." },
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
  const [error, setError] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ title: "", department: "" });

  const load = useCallback(() => {
    if (!/^\d+$/.test(id)) return;
    api<JobDetail>(`/api/jobs/${id}`, role).then(setJob).catch((e: ApiError) => setError(e.message));
    api<Match[]>(`/api/jobs/${id}/matches`, role).then(setMatches).catch(() => setMatches([]));
  }, [id, role]);

  useEffect(load, [load]);
  // While agents work on this position (matching / evaluating), refresh every few seconds.
  useEffect(() => {
    if (!job || job.counts.in_progress === 0) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [job, load]);

  useEffect(() => {
    const fromHash = () => {
      const h = window.location.hash.replace("#", "") as TabKey;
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
  const current: TabKey = tab ?? step.tab ?? "jd";
  const latest = job.latest_rubric;
  const awaitingApproval = latest?.status === "hr_reviewed";
  const canSubmit = role === "hr" && latest?.status === "draft" && !job.rubric_outdated && ["draft", "open", "paused"].includes(job.status);

  return (
    <VStack gap={5}>
      <PageHeader
        back={{ href: "/jobs", label: "Danh sách vị trí" }}
        title={job.display_title || job.title}
        badge={<span className={pill(JOB_TONE[job.status] ?? "gray")}>{job.status_label}</span>}
        subtitle={
          <span>
            {job.department ? `${job.department} · ` : ""}JD phiên bản {job.jd_version ?? 1}
            {job.locked_rubric ? ` · rubric v${job.locked_rubric.version} đã khóa` : ""}
            {job.opened_at ? ` · mở từ ${fmtTime(job.opened_at)}` : ""}
            {role === "hr" && !editing ? (
              <button
                type="button"
                className="ml-2 text-accent hover:underline"
                onClick={() => {
                  setForm({ title: job.custom_title ?? "", department: job.department ?? "" });
                  setEditing(true);
                }}
              >
                Sửa tên / bộ phận
              </button>
            ) : null}
          </span>
        }
      />

      {editing ? (
        <Card title="Thông tin vị trí">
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
          <div className="flex gap-2">
            <Button size="sm" onClick={savePosition}>
              Lưu
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
              Hủy
            </Button>
          </div>
        </Card>
      ) : null}

      {job.status === "closed" || job.status === "cancelled" ? null : <Stepper stage={stageOf(job)} />}
      <NextStepCard step={step} jobId={job.id} onTab={(t) => go(t)} />

      {job.review_comment ? (
        <div className="rounded-xl border-l-4 border-red-400 bg-red-50 p-4 text-sm text-red-900">
          <b>Hiring Manager yêu cầu chỉnh sửa:</b> {job.review_comment}
        </div>
      ) : null}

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
          </button>
        ))}
      </nav>

      {current === "jd" ? <JDPanel key={job.jd_version ?? 0} job={job} onChanged={load} /> : null}

      {current === "rubric" ? (
        <div className="space-y-4">
          <Card title="Rubric (bộ tiêu chí đánh giá)">
            {job.rubrics.length === 0 ? (
              <Hint>Chưa có rubric. Ở tab “JD và trao đổi với agent”, bấm “Đề xuất rubric từ JD”.</Hint>
            ) : (
              <ul className="divide-y divide-border">
                {job.rubrics.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <Link href={`/rubrics/${r.id}`} className="font-medium text-accent hover:underline">
                      Rubric phiên bản {r.version}
                      <span className="ml-2 text-xs font-normal text-muted">
                        {r.jd_version ? `từ JD phiên bản ${r.jd_version} · ` : ""}
                        {fmtTime(r.created_at)}
                      </span>
                    </Link>
                    <StatusBadge status={r.status} />
                  </li>
                ))}
              </ul>
            )}
            {latest?.status === "draft" ? (
              <Hint>Rubric nháp có thể chỉnh trực tiếp: bấm vào phiên bản {latest.version} để sửa tiêu chí, mức ưu tiên, trọng số.</Hint>
            ) : null}
            {role === "hr" && latest?.status === "approved_locked" && ["open", "paused"].includes(job.status) ? (
              <div>
                <ConfirmButton
                  variant="secondary"
                  confirmTitle="Tạo rubric phiên bản mới?"
                  confirmText="Rubric đã khóa không sửa được. Hệ thống tạo phiên bản nháp mới từ bản đang dùng; sau khi Hiring Manager duyệt, các kết quả theo rubric cũ được giữ lại và đánh dấu “cần đánh giá lại”."
                  confirmLabel="Tạo phiên bản mới"
                  loading={busy === "newver"}
                  onConfirm={() => act("newver", `/api/jobs/${id}/new-rubric-version`)}
                >
                  Thay đổi tiêu chí (tạo phiên bản mới)
                </ConfirmButton>
              </div>
            ) : null}
          </Card>

          <Card title="Phê duyệt">
            {canSubmit ? (
              <div className="space-y-2">
                <p className="text-sm">
                  JD phiên bản {job.jd_version} và rubric v{latest!.version} đã sẵn sàng. Gửi để Hiring Manager phê duyệt.
                </p>
                <ConfirmButton
                  loading={busy === "submit"}
                  confirmTitle="Gửi Hiring Manager phê duyệt?"
                  confirmText="Sau khi gửi, rubric không sửa được nữa trừ khi Hiring Manager yêu cầu chỉnh sửa."
                  confirmLabel="Gửi phê duyệt"
                  onConfirm={() => act("submit", `/api/jobs/${id}/submit-approval`)}
                >
                  Gửi Hiring Manager phê duyệt
                </ConfirmButton>
              </div>
            ) : null}
            {role === "hr" && latest?.status === "draft" && job.rubric_outdated ? (
              <Hint>JD đã đổi sau khi đề xuất rubric. Đề xuất lại rubric ở tab JD (hoặc tự chỉnh rubric) trước khi gửi.</Hint>
            ) : null}
            {awaitingApproval ? (
              role === "hiring_manager" ? (
                <div className="space-y-3">
                  <p className="text-sm">
                    HR đã gửi JD phiên bản {job.jd_version} và rubric v{latest!.version}. Mở rubric để xem chi tiết từng tiêu chí trước khi quyết định.
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <ConfirmButton
                      loading={busy === "approve"}
                      confirmTitle="Phê duyệt và khóa rubric?"
                      confirmText="Rubric bị khóa vĩnh viễn (muốn đổi phải tạo phiên bản mới). Vị trí chuyển sang Đang mở và agent bắt đầu tìm ứng viên phù hợp trong kho."
                      confirmLabel="Phê duyệt"
                      onConfirm={() => act("approve", `/api/jobs/${id}/approve`)}
                    >
                      Phê duyệt và mở vị trí
                    </ConfirmButton>
                    <Link href={`/rubrics/${latest!.id}`} className="self-center text-sm font-semibold text-accent hover:underline">
                      Xem rubric chi tiết →
                    </Link>
                  </div>
                  <label className="block text-sm">
                    Hoặc yêu cầu HR chỉnh sửa (ghi rõ cần sửa gì):
                    <textarea className={`${inputClass} mt-1 min-h-[4rem]`} value={comment} onChange={(e) => setComment(e.target.value)} />
                  </label>
                  <Button
                    variant="secondary"
                    disabled={!comment.trim()}
                    loading={busy === "changes"}
                    onClick={() => act("changes", `/api/jobs/${id}/request-changes`, { comment }).then(() => setComment(""))}
                  >
                    Yêu cầu chỉnh sửa
                  </Button>
                </div>
              ) : (
                <Hint>Đang chờ {ROLE_LABELS.hiring_manager} phê duyệt rubric v{latest!.version}.</Hint>
              )
            ) : null}
            {!canSubmit && !awaitingApproval && latest?.status === "approved_locked" ? (
              <Hint>Rubric v{latest.version} đã được phê duyệt và khóa{job.opened_at ? ` (vị trí mở từ ${fmtTime(job.opened_at)})` : ""}.</Hint>
            ) : null}
            {!latest ? <Hint>Chưa có gì để phê duyệt.</Hint> : null}
          </Card>
        </div>
      ) : null}

      {current === "ung-vien" ? (
        <div className="space-y-4">
          <Card title="Ứng viên phù hợp từ Kho ứng viên">
            <Hint>
              Agent đối sánh ứng viên đang hoạt động trong kho với vị trí này. Phù hợp rõ thì tự đánh giá theo rubric đã khóa; phù hợp một phần thì chờ HR quyết định.
              Đây là gợi ý, không phải hồ sơ ứng tuyển và không phải quyết định tuyển dụng.
            </Hint>
            {matches === null ? <Loading /> : <MatchTable matches={matches} showJob={false} onChanged={load} />}
          </Card>
          {job.counts.evaluated ? <PositionAnalytics jobId={job.id} /> : null}
        </div>
      ) : null}

      {current === "lich-su" ? (
        <div className="space-y-4">
          <Card title="Phiên bản JD">
            <ul className="divide-y divide-border text-sm">
              {job.jd_versions.map((v) => (
                <li key={v.id} className="py-2">
                  <b>Phiên bản {v.version}</b> · {v.source_label} · {fmtTime(v.created_at)}
                  {v.note ? <span className="text-muted"> · “{v.note}”</span> : null}
                </li>
              ))}
            </ul>
          </Card>
          <AgentActivity jobId={job.id} title="Nhật ký của vị trí (agent và con người)" />
        </div>
      ) : null}

      {role === "hr" ? (
        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-4">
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
          <ConfirmButton
            variant="ghost"
            actionVariant="destructive"
            confirmTitle="Xóa vĩnh viễn vị trí này?"
            confirmText="Xóa JD, mọi phiên bản rubric, mọi lượt đánh giá của vị trí. Không thể hoàn tác. Thông thường nên dùng “Đóng” hoặc “Hủy” để giữ lịch sử."
            confirmLabel="Xóa vĩnh viễn"
            loading={busy === "delete"}
            onConfirm={() => act("delete", `/api/jobs/${id}`)}
          >
            Xóa
          </ConfirmButton>
        </div>
      ) : null}
    </VStack>
  );
}
