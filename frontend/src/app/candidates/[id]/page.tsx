"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ContactPanel } from "@/components/ContactPanel";
import { MatchTable } from "@/components/MatchTable";
import { EMPTY_PERMISSION, PermissionForm, type PermissionValue } from "@/components/PermissionForm";
import { ConflictNotice, ProfileEditor, ProfileView, VersionCompare, conflictCount, createdByLabel, type Structured } from "@/components/ProfileTools";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { CONTACT_TONE, PERMISSION_TONE, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import { CONTACT_LABEL, type PoolCandidateDetail } from "@/lib/types";

const SIGNAL_LABEL: Record<string, string> = { email: "email", phone: "số điện thoại", name: "họ tên" };

const TABS = [
  { key: "tong-quan", label: "Tổng quan" },
  { key: "ho-so", label: "Kinh nghiệm, kỹ năng, học vấn" },
  { key: "tai-lieu", label: "Tài liệu CV và phiên bản" },
  { key: "quyen", label: "Quyền dữ liệu" },
  { key: "vi-tri", label: "Vị trí phù hợp và đánh giá" },
  { key: "lien-he", label: "Lịch sử liên hệ" },
] as const;
type TabKey = (typeof TABS)[number]["key"];

export default function CandidatePage() {
  const { id } = useParams<{ id: string }>();
  const { role } = useRole();
  const [c, setC] = useState<PoolCandidateDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [perm, setPerm] = useState<PermissionValue>({ ...EMPTY_PERMISSION, status: "granted" });
  const [busy, setBusy] = useState<string | null>(null);
  const [tab, setTab] = useState<TabKey>("tong-quan");
  const [editing, setEditing] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!/^\d+$/.test(id)) return;
    api<PoolCandidateDetail>(`/api/candidates/${id}`, role)
      .then(setC)
      .catch((e: ApiError) => setError(e.message));
  }, [id, role]);
  useEffect(load, [load]);
  useEffect(() => {
    if (!c) return;
    const working = ["uploaded", "queued", "processing"].includes(c.cv_status ?? "") || c.matches.some((m) => ["evaluation_pending", "evaluating", "queued"].includes(m.status));
    if (!working) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [c, load]);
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

  const post = async (key: string, path: string, body: unknown) => {
    setBusy(key);
    setError(null);
    try {
      const out = await api<{ pool_candidate_id?: number } & Partial<PoolCandidateDetail>>(path, role, { method: "POST", body: JSON.stringify(body) });
      if (key.startsWith("identity") && out.pool_candidate_id && String(out.pool_candidate_id) !== id) {
        window.location.href = `/candidates/${out.pool_candidate_id}`;
        return true;
      }
      load();
      return true;
    } catch (e) {
      if (key === "profile") setEditError((e as ApiError).message);
      else setError((e as ApiError).message);
      return false;
    } finally {
      setBusy(null);
    }
  };

  if (role !== "hr") return <Hint>Hồ sơ trong Kho ứng viên chỉ HR xem được.</Hint>;
  if (error && !c) return <ErrorText message={error} />;
  if (!c) return <Loading />;

  const latest = c.profile_versions[0];
  const profile = (latest?.structured ?? {}) as Structured;
  const pendingIdentity = c.identity_matches.filter((m) => m.status === "pending");
  const jobs = [...new Map(c.matches.map((m) => [m.job_id, { id: m.job_id, title: m.job_title }])).values()];
  const cvVersionOf = (vid: number | null) => c.cv_versions.find((v) => v.id === vid)?.version ?? "?";
  const openConflicts = latest?.conflicts && !latest.conflicts.reviewed_at && conflictCount(latest.conflicts) > 0;
  const blocked = c.permission !== "granted";
  const stopping = perm.status === "revoked" || perm.status === "declined" || perm.status === "expired";
  const permBody = {
    status: perm.status,
    scope: perm.status === "granted" ? perm.scope : null,
    method: perm.method || null,
    evidence: perm.evidence || null,
    expires_at: perm.expires_at ? new Date(perm.expires_at).toISOString() : null,
  };
  const evaluated = c.matches.filter((m) => m.evaluation);

  return (
    <div className="space-y-5">
      <PageHeader
        back={{ href: "/candidates", label: "Kho ứng viên" }}
        title={c.full_name || c.code}
        badge={<span className={pill(c.status === "active" ? "green" : c.status === "needs_review" ? "orange" : c.status === "restricted" ? "red" : "gray")}>{c.status_label}</span>}
        subtitle={
          <span>
            <span className="font-mono">{c.code}</span>
            {c.email ? ` · ${c.email}` : ""}
            {c.phone ? ` · ${c.phone}` : ""} · vào kho {fmtTime(c.created_at)}
          </span>
        }
      />
      <ErrorText message={error} />

      {pendingIdentity.map((m) => (
        <div key={m.id} className="space-y-2 rounded-xl border-l-4 border-orange bg-orange/5 p-4">
          <p className="font-bold text-navy">Có thể là cùng một người</p>
          <p className="text-sm">
            CV của <b>{m.new.full_name ?? m.new.code}</b> ({m.new.code}) trùng {m.signals.map((s) => SIGNAL_LABEL[s] ?? s).join(", ")} với{" "}
            <Link href={`/candidates/${m.existing.id}`} className="text-accent hover:underline">
              {m.existing.full_name ?? m.existing.code} ({m.existing.code})
            </Link>
            . Hệ thống không tự gộp khi chỉ trùng một phần. Hãy kiểm tra rồi chọn:
          </p>
          <div className="flex flex-wrap gap-2">
            <ConfirmButton
              loading={busy === `identity-${m.id}-y`}
              confirmTitle="Gộp thành một người?"
              confirmText={`CV mới trở thành phiên bản mới trong hồ sơ ${m.existing.code}. Phiên bản cũ vẫn được giữ.`}
              confirmLabel="Gộp"
              onConfirm={() => post(`identity-${m.id}-y`, `/api/candidates/identity-matches/${m.id}`, { same_person: true })}
            >
              Cùng một người – gộp
            </ConfirmButton>
            <Button variant="secondary" loading={busy === `identity-${m.id}-n`} onClick={() => post(`identity-${m.id}-n`, `/api/candidates/identity-matches/${m.id}`, { same_person: false })}>
              Hai người khác nhau
            </Button>
          </div>
        </div>
      ))}

      {blocked ? (
        <div className="rounded-xl border-l-4 border-red-600 bg-red-50 p-3 text-sm">
          <b>Không được đối sánh hồ sơ này.</b> Quyền xử lý dữ liệu: {c.permission_label.toLowerCase()}. AI không đọc, không đối sánh và không
          đánh giá cho tới khi có xác nhận đồng ý mới.{" "}
          <button type="button" className="font-semibold text-accent hover:underline" onClick={() => go("quyen")}>
            Ghi nhận quyền →
          </button>
        </div>
      ) : null}

      <nav className="flex flex-wrap gap-1 border-b border-border" role="tablist" aria-label="Các phần của hồ sơ ứng viên">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => go(t.key)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === t.key ? "border-accent font-semibold text-navy" : "border-transparent text-muted hover:text-foreground"}`}
          >
            {t.label}
            {t.key === "ho-so" && openConflicts ? <span className="ml-1 text-xs text-orange">(cần xem)</span> : null}
            {t.key === "tai-lieu" ? <span className="ml-1 text-xs text-muted">({c.cv_versions.length})</span> : null}
            {t.key === "vi-tri" && c.matches.length ? <span className="ml-1 text-xs text-muted">({c.matches.length})</span> : null}
            {t.key === "lien-he" && c.contacts.length ? <span className="ml-1 text-xs text-muted">({c.contacts.length})</span> : null}
          </button>
        ))}
      </nav>

      {tab === "tong-quan" ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <Card title="Tình trạng hồ sơ">
            <dl className="grid grid-cols-[10rem_1fr] gap-x-3 gap-y-2 text-sm">
              <dt className="text-muted">Hồ sơ</dt>
              <dd>{c.status_label}</dd>
              <dt className="text-muted">Quyền dữ liệu</dt>
              <dd>
                <span className={pill(PERMISSION_TONE[c.permission] ?? "gray")}>{c.permission_label}</span>
                {c.permission_scope ? <span className="ml-2 text-muted">{c.permission_scope === "talent_pool" ? "Cả vị trí trong tương lai" : "Các vị trí đang mở"}</span> : null}
              </dd>
              <dt className="text-muted">CV mới nhất</dt>
              <dd>
                {c.cv_versions[0] ? `Phiên bản ${c.cv_versions[0].version} · ${c.cv_versions[0].status_label}` : "–"}
              </dd>
              <dt className="text-muted">Hồ sơ chuẩn hóa</dt>
              <dd>{latest ? `Phiên bản ${latest.version} · ${createdByLabel(latest.created_by)}` : "Chưa có"}</dd>
              <dt className="text-muted">Vị trí phù hợp</dt>
              <dd>
                {c.match_count} vị trí · {evaluated.length} đã đánh giá
              </dd>
              <dt className="text-muted">Liên hệ gần nhất</dt>
              <dd>{c.contact ? <span className={pill(CONTACT_TONE[c.contact.status] ?? "gray")}>{CONTACT_LABEL[c.contact.status]}</span> : "Chưa liên hệ"}</dd>
            </dl>
          </Card>
          <Card title="Cần chú ý">
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {pendingIdentity.length ? <li>Có hồ sơ có thể trùng người; HR cần xác minh (ở trên).</li> : null}
              {openConflicts ? (
                <li>
                  CV mới không nhắc lại {conflictCount(latest!.conflicts)} thông tin của hồ sơ cũ.{" "}
                  <button type="button" className="text-accent hover:underline" onClick={() => go("ho-so")}>
                    Xem
                  </button>
                </li>
              ) : null}
              {c.cv_versions.some((v) => v.injection_suspected) ? <li>Có CV chứa câu lệnh nhắm vào AI; HR cần xem.</li> : null}
              {c.matches.some((m) => m.status === "stale") ? (
                <li>
                  Có kết quả dựa trên CV, hồ sơ hoặc rubric cũ (cần đánh giá lại).{" "}
                  <button type="button" className="text-accent hover:underline" onClick={() => go("vi-tri")}>
                    Xem
                  </button>
                </li>
              ) : null}
              {blocked ? <li>Chưa đủ quyền xử lý dữ liệu nên không được đối sánh.</li> : null}
              {!pendingIdentity.length && !openConflicts && !blocked && !c.matches.some((m) => m.status === "stale") && !c.cv_versions.some((v) => v.injection_suspected) ? (
                <li className="list-none text-muted">Không có gì cần xử lý.</li>
              ) : null}
            </ul>
            {profile.summary ? <p className="text-sm text-muted">{profile.summary}</p> : null}
          </Card>
        </div>
      ) : null}

      {tab === "ho-so" ? (
        <div className="space-y-5">
          {latest?.conflicts && conflictCount(latest.conflicts) > 0 ? (
            <ConflictNotice
              conflicts={latest.conflicts}
              busy={busy === "conflicts"}
              onReviewed={() => post("conflicts", `/api/candidates/${id}/profile/review-conflicts`, {})}
              onEdit={() => setEditing(true)}
            />
          ) : null}
          <Card
            title="Hồ sơ chuẩn hóa"
            actions={
              latest && !editing ? (
                <span className="flex gap-2">
                  <Button size="sm" variant="secondary" onClick={() => { setEditError(null); setEditing(true); }}>
                    Sửa dữ liệu
                  </Button>
                  {c.permission === "granted" && c.status === "active" ? (
                    <Button size="sm" variant="secondary" loading={busy === "match"} onClick={() => post("match", `/api/candidates/${id}/matching`, {})}>
                      Đối sánh lại với vị trí đang mở
                    </Button>
                  ) : null}
                </span>
              ) : null
            }
          >
            {!latest ? (
              <Hint>
                {c.permission === "granted"
                  ? "Agent đang chuẩn hóa hồ sơ hoặc chưa đọc được CV."
                  : "Chưa chuẩn hóa: cần ghi nhận ứng viên đồng ý xử lý dữ liệu trước khi AI đọc nội dung CV."}
              </Hint>
            ) : editing ? (
              <ProfileEditor
                key={latest.id}
                data={profile}
                busy={busy === "profile"}
                error={editError}
                onCancel={() => setEditing(false)}
                onSave={async (structured, note) => {
                  setEditError(null);
                  if (await post("profile", `/api/candidates/${id}/profile`, { structured, note })) setEditing(false);
                }}
              />
            ) : (
              <>
                <Hint>
                  Phiên bản {latest.version} · {createdByLabel(latest.created_by)} · từ CV phiên bản {cvVersionOf(latest.source_version_id)} · {fmtTime(latest.created_at)}
                </Hint>
                <ProfileView data={profile} />
              </>
            )}
          </Card>
          <Card title={`Lịch sử hồ sơ (${c.profile_versions.length})`}>
            <ul className="divide-y divide-border text-sm">
              {c.profile_versions.map((p) => (
                <li key={p.id} className="py-2">
                  <b>Phiên bản {p.version}</b> · {createdByLabel(p.created_by)} · từ CV v{cvVersionOf(p.source_version_id)} · {fmtTime(p.created_at)}
                  {p.note ? <span className="block text-muted">Lý do sửa: {p.note}</span> : null}
                  {conflictCount(p.conflicts) ? <span className="block text-orange">CV mới không nhắc lại {conflictCount(p.conflicts)} thông tin cũ{p.conflicts?.reviewed_at ? " (đã xem)" : ""}</span> : null}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      ) : null}

      {tab === "tai-lieu" ? (
        <div className="space-y-5">
          <Card title="Các phiên bản CV">
            <Hint>Mỗi lần tải CV mới là một phiên bản; bản cũ không bị ghi đè. Kết quả đánh giá luôn ghi rõ phiên bản CV đã dùng.</Hint>
            <ul className="divide-y divide-border text-sm">
              {c.cv_versions.map((v) => (
                <li key={v.id} className="flex flex-wrap items-start justify-between gap-2 py-2">
                  <span>
                    <b>Phiên bản {v.version}</b> · {v.original_filename ?? v.file_type.toUpperCase()}
                    {v.source ? <span className="text-muted"> · nguồn: {v.source}</span> : null}
                    <span className="text-muted"> · {fmtTime(v.created_at)}</span>
                    {v.injection_suspected ? <span className="block text-orange">CV có dấu hiệu chứa câu lệnh nhắm vào AI; HR cần xem.</span> : null}
                    {v.error ? <span className="block text-red-600">{v.error}</span> : null}
                  </span>
                  <span className={pill(v.status === "completed" ? "green" : v.status === "failed" ? "red" : v.status === "pending_permission" || v.status === "needs_review" ? "orange" : "gray")}>
                    {v.status_label}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="So sánh hai phiên bản hồ sơ">
            <VersionCompare versions={c.profile_versions} cvVersionOf={cvVersionOf} />
          </Card>
        </div>
      ) : null}

      {tab === "quyen" ? (
        <Card title="Quyền xử lý dữ liệu">
          <div className="flex flex-wrap items-center gap-2">
            <span className={pill(PERMISSION_TONE[c.permission] ?? "gray")}>{c.permission_label}</span>
            {c.permission_scope ? <span className="text-sm text-muted">{c.permission_scope === "talent_pool" ? "Cả vị trí trong tương lai (Talent Pool)" : "Các vị trí đang mở"}</span> : null}
            {c.permissions[0]?.expires_at ? <span className="text-sm text-muted">· hết hạn {fmtTime(c.permissions[0].expires_at)}</span> : null}
          </div>
          <PermissionForm value={perm} onChange={setPerm} />
          {stopping ? (
            <ConfirmButton
              loading={busy === "perm"}
              actionVariant="destructive"
              confirmTitle={`Ghi nhận "${perm.status === "revoked" ? "rút lại quyền" : perm.status === "declined" ? "từ chối" : "hết hạn"}"?`}
              confirmText="Hệ thống sẽ dừng đối sánh và đánh giá hồ sơ này, các kết quả đang chờ chuyển sang dừng, và HR không ghi được liên hệ tuyển dụng mới. Lịch sử vẫn được giữ."
              confirmLabel="Ghi nhận"
              onConfirm={() => post("perm", `/api/candidates/${id}/permissions`, permBody)}
            >
              Ghi nhận quyền
            </ConfirmButton>
          ) : (
            <Button loading={busy === "perm"} disabled={perm.status === "granted" && !perm.method.trim()} onClick={() => post("perm", `/api/candidates/${id}/permissions`, permBody)}>
              Ghi nhận quyền
            </Button>
          )}
          <div className="text-sm">
            <p className="font-semibold">Lịch sử ghi nhận ({c.permissions.length})</p>
            <ul className="mt-2 divide-y divide-border">
              {c.permissions.map((p) => (
                <li key={p.id} className="py-1.5">
                  <b>{p.status_label}</b>
                  {p.scope_label ? ` · ${p.scope_label}` : ""}
                  {p.method ? ` · ${p.method}` : ""} · {p.recorded_by === "hr" ? "HR" : p.recorded_by} ghi lúc {fmtTime(p.created_at)}
                  {p.expires_at ? ` · hết hạn ${fmtTime(p.expires_at)}` : ""}
                  {p.evidence ? <span className="block text-muted">Bằng chứng: {p.evidence}</span> : null}
                </li>
              ))}
            </ul>
          </div>
        </Card>
      ) : null}

      {tab === "vi-tri" ? (
        <div className="space-y-5">
          <Card title="Vị trí phù hợp">
            <MatchTable matches={c.matches} showCandidate={false} onChanged={load} />
          </Card>
          <Card title="Phản hồi của HR về các đánh giá">
            {c.feedback.length ? (
              <ul className="space-y-1 text-sm">
                {c.feedback.map((f) => (
                  <li key={f.id}>
                    <b className={f.agree ? "text-emerald-700" : "text-red-600"}>{f.agree ? "Đồng ý" : "Không đồng ý"}</b> với đánh giá{" "}
                    <span className="font-mono">{f.evaluation_id}</span>
                    {f.reason_category_label ? ` [${f.reason_category_label}]` : ""}
                    {f.reason ? `: ${f.reason}` : ""}{" "}
                    <span className="text-muted">
                      · {fmtTime(f.created_at)}
                      {f.cv_version ? ` · CV v${f.cv_version}` : ""}
                      {f.rubric_version ? ` · rubric v${f.rubric_version}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <Hint>Chưa có phản hồi.</Hint>
            )}
          </Card>
        </div>
      ) : null}

      {tab === "lien-he" ? <ContactPanel candidateId={c.id} jobs={jobs} contacts={c.contacts} onChanged={load} /> : null}
    </div>
  );
}
