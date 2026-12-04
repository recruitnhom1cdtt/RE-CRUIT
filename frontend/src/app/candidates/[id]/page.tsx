"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ContactPanel } from "@/components/ContactPanel";
import { MatchTable } from "@/components/MatchTable";
import { EMPTY_PERMISSION, PermissionForm, type PermissionValue } from "@/components/PermissionForm";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { PERMISSION_TONE, fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import type { PoolCandidateDetail } from "@/lib/types";

const SIGNAL_LABEL: Record<string, string> = { email: "email", phone: "số điện thoại", name: "họ tên" };

type Structured = {
  summary?: string;
  skills?: string[];
  experience?: { title?: string; organization?: string; period?: string }[];
  education?: { degree?: string; institution?: string; period?: string }[];
  projects?: { name?: string }[];
};

export default function CandidatePage() {
  const { id } = useParams<{ id: string }>();
  const { role } = useRole();
  const [c, setC] = useState<PoolCandidateDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [perm, setPerm] = useState<PermissionValue>({ ...EMPTY_PERMISSION, status: "granted" });
  const [busy, setBusy] = useState<string | null>(null);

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

  const post = async (key: string, path: string, body: unknown) => {
    setBusy(key);
    setError(null);
    try {
      const out = await api<{ pool_candidate_id?: number }>(path, role, { method: "POST", body: JSON.stringify(body) });
      if (key.startsWith("identity") && out.pool_candidate_id && String(out.pool_candidate_id) !== id) {
        window.location.href = `/candidates/${out.pool_candidate_id}`;
        return;
      }
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  if (role !== "hr") return <Hint>Hồ sơ trong Kho ứng viên chỉ HR xem được.</Hint>;
  if (error && !c) return <ErrorText message={error} />;
  if (!c) return <Loading />;

  const profile = (c.profile_versions[0]?.structured ?? {}) as Structured;
  const pendingIdentity = c.identity_matches.filter((m) => m.status === "pending");
  const jobs = [...new Map(c.matches.map((m) => [m.job_id, { id: m.job_id, title: m.job_title }])).values()];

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

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Quyền xử lý dữ liệu">
          <div className="flex flex-wrap items-center gap-2">
            <span className={pill(PERMISSION_TONE[c.permission] ?? "gray")}>{c.permission_label}</span>
            {c.permission_scope ? <span className="text-sm text-muted">{c.permission_scope === "talent_pool" ? "Cả vị trí trong tương lai (Talent Pool)" : "Các vị trí đang mở"}</span> : null}
          </div>
          <PermissionForm value={perm} onChange={setPerm} />
          <Button
            loading={busy === "perm"}
            disabled={perm.status === "granted" && !perm.method.trim()}
            onClick={() =>
              post("perm", `/api/candidates/${id}/permissions`, {
                status: perm.status,
                scope: perm.status === "granted" ? perm.scope : null,
                method: perm.method || null,
                evidence: perm.evidence || null,
                expires_at: perm.expires_at ? new Date(perm.expires_at).toISOString() : null,
              })
            }
          >
            Ghi nhận quyền
          </Button>
          {c.permissions.length ? (
            <details className="text-sm">
              <summary className="cursor-pointer text-muted">Lịch sử ghi nhận ({c.permissions.length})</summary>
              <ul className="mt-2 space-y-1">
                {c.permissions.map((p) => (
                  <li key={p.id}>
                    <b>{p.status_label}</b>
                    {p.scope_label ? ` · ${p.scope_label}` : ""}
                    {p.method ? ` · ${p.method}` : ""} · {fmtTime(p.created_at)}
                    {p.evidence ? <span className="block text-muted">{p.evidence}</span> : null}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </Card>

        <Card
          title="Hồ sơ chuẩn hóa"
          actions={
            c.permission === "granted" && c.status === "active" ? (
              <Button size="sm" variant="secondary" loading={busy === "match"} onClick={() => post("match", `/api/candidates/${id}/matching`, {})}>
                Đối sánh lại với vị trí đang mở
              </Button>
            ) : null
          }
        >
          {c.profile_versions.length === 0 ? (
            <Hint>
              {c.permission === "granted"
                ? "Agent đang chuẩn hóa hồ sơ hoặc chưa đọc được CV."
                : "Chưa chuẩn hóa: cần ghi nhận ứng viên đồng ý xử lý dữ liệu trước khi AI đọc nội dung CV."}
            </Hint>
          ) : (
            <div className="space-y-2 text-sm">
              <Hint>
                Phiên bản hồ sơ {c.profile_versions[0].version}, từ CV phiên bản{" "}
                {c.cv_versions.find((v) => v.id === c.profile_versions[0].source_version_id)?.version ?? "?"} · {fmtTime(c.profile_versions[0].created_at)}
              </Hint>
              {profile.summary ? <p>{profile.summary}</p> : null}
              {profile.skills?.length ? (
                <p>
                  <b>Kỹ năng:</b> {profile.skills.join(", ")}
                </p>
              ) : null}
              {profile.experience?.length ? (
                <div>
                  <b>Kinh nghiệm:</b>
                  <ul className="list-disc pl-5">
                    {profile.experience.map((e, i) => (
                      <li key={i}>{[e.title, e.organization, e.period].filter(Boolean).join(" · ")}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {profile.education?.length ? (
                <div>
                  <b>Học vấn:</b>
                  <ul className="list-disc pl-5">
                    {profile.education.map((e, i) => (
                      <li key={i}>{[e.degree, e.institution, e.period].filter(Boolean).join(" · ")}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          )}
        </Card>
      </div>

      <Card title="Các phiên bản CV">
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

      <Card title="Vị trí phù hợp">
        <MatchTable matches={c.matches} showCandidate={false} onChanged={load} />
      </Card>

      <ContactPanel candidateId={c.id} jobs={jobs} contacts={c.contacts} onChanged={load} />

      {c.feedback.length ? (
        <Card title="Phản hồi của HR về các đánh giá">
          <ul className="space-y-1 text-sm">
            {c.feedback.map((f) => (
              <li key={f.id}>
                <b className={f.agree ? "text-emerald-700" : "text-red-600"}>{f.agree ? "Đồng ý" : "Không đồng ý"}</b> với đánh giá {f.evaluation_id}
                {f.reason ? `: ${f.reason}` : ""} <span className="text-muted">· {fmtTime(f.created_at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}
