"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ContactPanel } from "@/components/ContactPanel";
import { PIIReview } from "@/components/PIIReview";
import { MatchTable } from "@/components/MatchTable";
import { ConflictNotice, ProfileEditor, ProfileView, VersionCompare, conflictCount, createdByLabel, type Structured } from "@/components/ProfileTools";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { CANDIDATE_TONE, CONTACT_TONE, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import { CONTACT_LABEL, type PoolCandidateDetail } from "@/lib/types";

const SIGNAL_LABEL: Record<string, string> = { email: "email", phone: "số điện thoại", name: "họ tên" };

const TABS = [
  { key: "tong-quan", label: "Tổng quan" },
  { key: "ho-so", label: "Hồ sơ" },
  { key: "tai-lieu", label: "CV" },
  { key: "vi-tri", label: "Vị trí & đánh giá" },
  { key: "lien-he", label: "Liên hệ" },
  { key: "lich-su", label: "Lịch sử" },
] as const;

const ACTOR_LABEL: Record<string, string> = { hr: "HR", hiring_manager: "Hiring Manager", system: "Hệ thống" };
type TabKey = (typeof TABS)[number]["key"];

export default function CandidatePage() {
  const { id } = useParams<{ id: string }>();
  const { role } = useRole();
  const [c, setC] = useState<PoolCandidateDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [tab, setTab] = useState<TabKey>("tong-quan");
  const [editing, setEditing] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const router = useRouter();
  const [editInfo, setEditInfo] = useState(false);
  const [info, setInfo] = useState({ full_name: "", email: "", phone: "" });
  const [infoError, setInfoError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!/^\d+$/.test(id)) return;
    api<PoolCandidateDetail>(`/api/candidates/${id}`, role)
      .then(setC)
      .catch((e: ApiError) => setError(e.message));
  }, [id, role]);
  useEffect(load, [load]);
  const startEditInfo = useCallback((d: PoolCandidateDetail) => {
    setInfo({ full_name: d.full_name ?? "", email: d.email ?? "", phone: d.phone ?? "" });
    setInfoError(null);
    setEditInfo(true);
  }, []);
  // "Sửa" from the candidates list opens the edit form directly.
  useEffect(() => {
    if (!c || editInfo || !new URLSearchParams(window.location.search).has("sua")) return;
    startEditInfo(c);
    window.history.replaceState(null, "", window.location.pathname + window.location.hash);
  }, [c, editInfo, startEditInfo]);

  const saveInfo = async () => {
    setBusy("info");
    setInfoError(null);
    try {
      const out = await api<PoolCandidateDetail>(`/api/candidates/${id}`, role, { method: "PATCH", body: JSON.stringify(info) });
      setC(out);
      setEditInfo(false);
    } catch (e) {
      setInfoError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  const removeCandidate = async () => {
    setBusy("delete");
    setError(null);
    try {
      await api(`/api/candidates/${id}`, role, { method: "DELETE" });
      router.push("/candidates");
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(null);
    }
  };
  useEffect(() => {
    if (!c) return;
    const working = ["uploaded", "extracting", "queued", "processing"].includes(c.cv_status ?? "") || c.matches.some((m) => ["evaluation_pending", "evaluating", "queued"].includes(m.status));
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
  const blocked = c.status === "restricted" || c.status === "archived";
  const waiting = c.cv_status === "queued";
  const evaluated = c.matches.filter((m) => m.evaluation);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
      <PageHeader
        back={{ href: "/candidates", label: "Candidate Pool" }}
        title={c.full_name || c.code}
        badge={<span className={pill(CANDIDATE_TONE[c.status] ?? "gray")}>{c.status_label}</span>}
        subtitle={
          <span>
            <span className="font-mono">{c.code}</span>
            {c.email ? ` · ${c.email}` : ""}
            {c.phone ? ` · ${c.phone}` : ""} · vào kho {fmtTime(c.created_at)}
          </span>
        }
      />
        {!editInfo ? (
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => startEditInfo(c)}>
              Sửa thông tin
            </Button>
            <ConfirmButton
              variant="ghost"
              actionVariant="destructive"
              confirmTitle={`Xóa ứng viên ${c.full_name || c.code}?`}
              confirmText="Xóa vĩnh viễn thông tin cá nhân, mọi phiên bản CV và file, hồ sơ chuẩn hóa, kết quả ghép, đánh giá và lịch sử liên hệ của ứng viên này. Không thể hoàn tác. Muốn giữ lại thì dùng “Lưu trữ”."
              confirmLabel="Xóa vĩnh viễn"
              loading={busy === "delete"}
              onConfirm={removeCandidate}
            >
              Xóa ứng viên
            </ConfirmButton>
          </div>
        ) : null}
      </div>
      <ErrorText message={error} />

      {editInfo ? (
        <Card title="Sửa thông tin ứng viên">
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-sm">
              Họ và tên
              <input className={inputClass} value={info.full_name} onChange={(e) => setInfo({ ...info, full_name: e.target.value })} />
            </label>
            <label className="text-sm">
              Email
              <input type="email" className={inputClass} value={info.email} onChange={(e) => setInfo({ ...info, email: e.target.value })} />
            </label>
            <label className="text-sm">
              Số điện thoại
              <input className={inputClass} value={info.phone} onChange={(e) => setInfo({ ...info, phone: e.target.value })} />
            </label>
          </div>
          <Hint>Thông tin liên lạc chỉ HR thấy, không gửi cho AI. Kỹ năng, kinh nghiệm, học vấn sửa ở tab “Hồ sơ”; muốn cập nhật CV thì tải CV mới ở danh sách ứng viên.</Hint>
          <ErrorText message={infoError} />
          <div className="flex gap-2">
            <Button size="sm" onClick={saveInfo} loading={busy === "info"}>
              Lưu thay đổi
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setEditInfo(false)}>
              Hủy
            </Button>
          </div>
        </Card>
      ) : null}

      {c.cv_versions
        .filter((v) => v.parse_warnings.includes("pii_redaction_uncertain") && !v.parse_warnings.includes("pii_reviewed_by_hr") && v.status === "needs_review")
        .map((v) => <PIIReview key={v.id} pcId={c.id} versionId={v.id} version={v.version} onDone={load} />)}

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
          <b>Hồ sơ đang {c.status_label.toLowerCase()}.</b> Không đối sánh, không đánh giá và không ghi nhận liên hệ tuyển dụng mới. Kết quả cũ vẫn được giữ để tra cứu.
          {c.restricted_reason ? <span className="block">Lý do: {c.restricted_reason}{c.restricted_at ? ` (${fmtTime(c.restricted_at)})` : ""}</span> : null}
        </div>
      ) : null}
      {waiting && !blocked ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border-l-4 border-orange bg-orange/5 p-3 text-sm">
          <span>CV này đang chờ xử lý (chuyển từ quy trình cũ). Bấm để agent đọc, chuẩn hóa và đối sánh. Việc này dùng lượt gọi AI.</span>
          <Button size="sm" loading={busy === "process"} onClick={() => post("process", `/api/candidates/${id}/process`, {})}>
            Xử lý CV
          </Button>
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
            {t.key === "lich-su" && c.history.length ? <span className="ml-1 text-xs text-muted">({c.history.length})</span> : null}
          </button>
        ))}
      </nav>

      {tab === "tong-quan" ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <Card title="Tình trạng hồ sơ">
            <dl className="grid grid-cols-[10rem_1fr] gap-x-3 gap-y-2 text-sm">
              <dt className="text-muted">Hồ sơ</dt>
              <dd>{c.status_label}</dd>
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
              {blocked ? <li>Hồ sơ đang {c.status_label.toLowerCase()} nên không được đối sánh.</li> : null}
              {!pendingIdentity.length && !openConflicts && !blocked && !c.matches.some((m) => m.status === "stale") && !c.cv_versions.some((v) => v.injection_suspected) ? (
                <li className="list-none text-muted">Không có gì cần xử lý.</li>
              ) : null}
            </ul>
            {profile.summary ? <p className="text-sm text-muted">{profile.summary}</p> : null}
          </Card>
          <Card title="Quản trị dữ liệu hồ sơ">
            <Hint>Dữ liệu ứng viên chỉ dùng cho tuyển dụng, theo chính sách lưu trữ của công ty. Hạn chế khi có yêu cầu hợp lệ hoặc theo chính sách; lưu trữ khi không còn dùng. Mọi thao tác được ghi vào lịch sử.</Hint>
            {blocked ? (
              <ConfirmButton
                variant="secondary"
                loading={busy === "status"}
                confirmTitle="Mở lại hồ sơ?"
                confirmText="Hồ sơ trở lại hoạt động và có thể được đối sánh với các vị trí đang mở."
                confirmLabel="Mở lại"
                onConfirm={() => post("status", `/api/candidates/${id}/status`, { action: "reactivate" })}
              >
                Mở lại hồ sơ
              </ConfirmButton>
            ) : (
              <div className="space-y-2">
                <label className="block text-sm">
                  Lý do (bắt buộc)
                  <input className={inputClass} placeholder="Ví dụ: ứng viên yêu cầu ngừng xử lý; hết thời hạn lưu trữ" value={reason} onChange={(e) => setReason(e.target.value)} />
                </label>
                <div className="flex flex-wrap gap-2">
                  <ConfirmButton
                    variant="secondary"
                    actionVariant="destructive"
                    disabled={reason.trim().length < 3}
                    loading={busy === "status"}
                    confirmTitle="Hạn chế xử lý hồ sơ?"
                    confirmText="Hệ thống dừng đối sánh và đánh giá hồ sơ này, các cặp đang chờ chuyển sang dừng, và không ghi nhận liên hệ tuyển dụng mới. Lịch sử vẫn được giữ."
                    confirmLabel="Hạn chế"
                    onConfirm={async () => {
                      if (await post("status", `/api/candidates/${id}/status`, { action: "restrict", reason })) setReason("");
                    }}
                  >
                    Hạn chế xử lý
                  </ConfirmButton>
                  <ConfirmButton
                    variant="secondary"
                    disabled={reason.trim().length < 3}
                    loading={busy === "status"}
                    confirmTitle="Lưu trữ hồ sơ?"
                    confirmText="Hồ sơ không còn được đối sánh với vị trí mới. Có thể mở lại sau. Lịch sử vẫn được giữ."
                    confirmLabel="Lưu trữ"
                    onConfirm={async () => {
                      if (await post("status", `/api/candidates/${id}/status`, { action: "archive", reason })) setReason("");
                    }}
                  >
                    Lưu trữ
                  </ConfirmButton>
                </div>
              </div>
            )}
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
                  {c.status === "active" ? (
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
                {waiting ? "CV đang chờ xử lý; bấm “Xử lý CV” ở trên." : blocked ? "Hồ sơ bị hạn chế nên không chuẩn hóa." : "Agent đang chuẩn hóa hồ sơ hoặc chưa đọc được CV."}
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
                    {v.uploaded_by ? <span className="text-muted"> · {ACTOR_LABEL[v.uploaded_by] ?? v.uploaded_by} tải lên</span> : null}
                    <span className="text-muted"> · {fmtTime(v.created_at)}</span>
                    {v.injection_suspected ? <span className="block text-orange">CV có dấu hiệu chứa câu lệnh nhắm vào AI; HR cần xem.</span> : null}
                    {v.error ? <span className="block text-red-600">{v.error}</span> : null}
                  </span>
                  <span className={pill(v.status === "completed" ? "green" : v.status === "failed" ? "red" : v.status === "queued" || v.status === "needs_review" ? "orange" : "gray")}>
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

      {tab === "lich-su" ? (
        <Card title="Lịch sử thay đổi">
          <Hint>Ai đã làm gì với hồ sơ này: tải CV, agent xử lý, gộp hồ sơ, sửa dữ liệu, hạn chế / lưu trữ, liên hệ.</Hint>
          {c.history.length === 0 ? (
            <Hint>Chưa có thao tác nào được ghi.</Hint>
          ) : (
            <ul className="divide-y divide-border text-sm">
              {c.history.map((h) => (
                <li key={h.id} className="flex flex-wrap items-start justify-between gap-2 py-2">
                  <span className="min-w-0">
                    <b className="text-navy">{h.is_agent ? "Agent" : ACTOR_LABEL[h.actor] ?? h.actor}</b> · {h.summary}
                  </span>
                  <span className="shrink-0 text-xs text-muted">{fmtTime(h.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}
    </div>
  );
}
