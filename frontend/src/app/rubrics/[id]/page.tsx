"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Card, ErrorText, StatusBadge } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import {
  EVIDENCE_LABEL,
  EVIDENCE_TYPES,
  PRIORITY_LABEL,
  type Criterion,
  type EvidenceType,
  type Priority,
  type Rubric,
} from "@/lib/types";

type EditCriterion = Omit<Criterion, "criterion_id" | "weight_normalized"> & { key: string; criterion_id?: string };

const input = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";

function toEdit(r: Rubric): { groups: string[]; criteria: EditCriterion[] } {
  return {
    groups: [...r.competency_groups],
    criteria: r.criteria.map((c) => ({ ...c, key: c.criterion_id })),
  };
}

export default function RubricPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { role } = useRole();
  const [rubric, setRubric] = useState<Rubric | null>(null);
  const [groups, setGroups] = useState<string[]>([]);
  const [criteria, setCriteria] = useState<EditCriterion[]>([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  const apply = (r: Rubric) => {
    setRubric(r);
    const e = toEdit(r);
    setGroups(e.groups);
    setCriteria(e.criteria);
    setDirty(false);
  };

  const [wf, setWf] = useState<{ thread_id: string | null; persisted: boolean; next: string[] } | null>(null);
  const load = useCallback(() => {
    api<Rubric>(`/api/rubrics/${id}`, role).then(apply).catch((e: ApiError) => setError(e.message));
    api<{ thread_id: string | null; persisted: boolean; next: string[] }>(`/api/rubrics/${id}/workflow`, role)
      .then(setWf)
      .catch(() => setWf(null));
  }, [id, role]);
  useEffect(load, [load]);

  const locked = rubric?.status === "approved_locked";
  const canEdit = role === "hr" && !locked;

  const totalRaw = useMemo(() => criteria.reduce((s, c) => s + (Number(c.weight_raw) || 0), 0), [criteria]);
  const preview = (w: number) => (totalRaw > 0 ? ((w / totalRaw) * 100).toFixed(1) : "–");

  const update = (key: string, patch: Partial<EditCriterion>) => {
    setCriteria((cs) => cs.map((c) => (c.key === key ? { ...c, ...patch } : c)));
    setDirty(true);
  };

  const addCriterion = () => {
    const key = `new-${Date.now()}`;
    setCriteria((cs) => [
      ...cs,
      {
        key,
        name: "",
        description: "",
        priority: "should_have",
        weight_raw: 1,
        competency_group: groups[0] ?? "",
        level_descriptors: { supported: "", partial: "" },
        accepted_evidence_types: [],
      },
    ]);
    setExpanded(key);
    setDirty(true);
  };

  const removeCriterion = (key: string) => {
    setCriteria((cs) => cs.filter((c) => c.key !== key));
    setDirty(true);
  };

  const addGroup = () => {
    let n = groups.length + 1;
    while (groups.includes(`Nhóm mới ${n}`)) n++;
    setGroups([...groups, `Nhóm mới ${n}`]);
    setDirty(true);
  };

  const removeGroup = (i: number) => {
    setGroups(groups.filter((_, j) => j !== i));
    setDirty(true);
  };

  const groupUsage = (g: string) => criteria.filter((c) => c.competency_group === g).length;

  const act = async (path: string, method: "POST" | "PUT", body?: unknown) => {
    setBusy(true);
    setError(null);
    try {
      const r = await api<Rubric>(`/api/rubrics/${id}${path}`, role, {
        method,
        body: body ? JSON.stringify(body) : undefined,
      });
      return r;
    } catch (e) {
      const err = e as ApiError;
      const details = (err.details?.errors as string[] | undefined)?.join("; ");
      setError(details ? `${err.message} ${details}` : err.message);
      return null;
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    const problems: string[] = [];
    criteria.forEach((c, i) => {
      const label = `C${String(i + 1).padStart(2, "0")}`;
      const missing = [
        !c.name.trim() && "tên",
        !c.description.trim() && "mô tả",
        !c.level_descriptors.supported.trim() && "mức “đáp ứng đầy đủ”",
        !c.level_descriptors.partial.trim() && "mức “đáp ứng một phần”",
        !(Number(c.weight_raw) > 0) && "trọng số > 0",
      ].filter(Boolean);
      if (missing.length) problems.push(`${label} thiếu ${missing.join(", ")}`);
    });
    const empty = groups.filter((g) => !criteria.some((c) => c.competency_group === g));
    if (empty.length) problems.push(`Nhóm chưa có tiêu chí: ${empty.join(", ")}`);
    if (groups.some((g) => !g.trim())) problems.push("Có nhóm năng lực chưa đặt tên");
    if (new Set(groups.map((g) => g.trim())).size !== groups.length) problems.push("Tên nhóm năng lực bị trùng");
    if (problems.length) {
      setError(`Chưa lưu được: ${problems.join("; ")}.`);
      return;
    }
    const r = await act("", "PUT", {
      competency_groups: groups,
      criteria: criteria.map((c) => ({
        name: c.name,
        description: c.description,
        priority: c.priority,
        weight_raw: Number(c.weight_raw),
        competency_group: c.competency_group,
        level_descriptors: c.level_descriptors,
        accepted_evidence_types: c.accepted_evidence_types,
      })),
    });
    if (r) apply(r);
  };

  const transition = async (path: string) => {
    const r = await act(path, "POST");
    if (!r) return;
    if (r.id !== rubric?.id) router.push(`/rubrics/${r.id}`);
    else {
      apply(r);
      load();
    }
  };

  if (!rubric) return <ErrorText message={error} />;

  return (
    <div className="space-y-6">
      <div>
        <Link href={`/jobs/${rubric.job_id}`} className="text-sm text-muted hover:underline">
          ← Về JD
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold">Rubric phiên bản {rubric.version}</h1>
          <StatusBadge status={rubric.status} />
        </div>
        <p className="mt-1 text-sm text-muted">
          {rubric.hr_reviewed_at ? `HR đã rà soát lúc ${new Date(rubric.hr_reviewed_at).toLocaleString("vi-VN")}. ` : ""}
          {rubric.approved_at ? `Hiring Manager phê duyệt lúc ${new Date(rubric.approved_at).toLocaleString("vi-VN")}.` : ""}
        </p>
      </div>

      <div className="rounded-lg border border-border bg-surface p-3 text-sm">
        {wf?.thread_id ? (
          <p className="mb-1 text-xs text-muted">
            Workflow LangGraph <span className="font-mono">{wf.thread_id}</span>:{" "}
            {wf.next.includes("await_rubric_approval")
              ? "đang tạm dừng chờ phê duyệt rubric (trạng thái lưu trong PostgreSQL)."
              : wf.persisted
                ? "đã tiếp tục sau khi rubric được khóa."
                : "không tìm thấy trạng thái đã lưu."}
          </p>
        ) : null}
        {locked ? (
          <>
            Rubric đã khóa và không thể sửa. Có thể dùng để sàng lọc CV. Muốn thay đổi, hãy tạo phiên bản mới
            {role === "hr" ? " bằng nút “Tạo phiên bản mới” bên dưới." : <> (chuyển vai trò sang <b>HR</b> để thấy nút “Tạo phiên bản mới”).</>}
          </>
        ) : rubric.status === "hr_reviewed" ? (
          <>HR đã rà soát. <b>Hiring Manager</b> xác nhận yêu cầu chuyên môn rồi phê duyệt và khóa. Chưa thể sàng lọc CV.</>
        ) : (
          <>Bản nháp do Agent 1 đề xuất. <b>HR</b> rà soát, chỉnh sửa rồi đánh dấu đã rà soát. Chưa thể sàng lọc CV.</>
        )}
      </div>

      <ErrorText message={error} />

      <div className="flex flex-wrap gap-2">
        {canEdit ? (
          <Button onClick={save} disabled={!dirty || busy}>
            Lưu thay đổi
          </Button>
        ) : null}
        {role === "hr" && rubric.status === "draft" ? (
          <Button variant="secondary" onClick={() => transition("/hr-review")} disabled={dirty || busy} title={dirty ? "Lưu thay đổi trước" : ""}>
            Đánh dấu HR đã rà soát
          </Button>
        ) : null}
        {role === "hiring_manager" && rubric.status === "hr_reviewed" ? (
          <Button onClick={() => transition("/approve")} disabled={busy}>
            Phê duyệt & khóa rubric
          </Button>
        ) : null}
        {role === "hr" && locked ? (
          <Button variant="secondary" onClick={() => transition("/new-version")} disabled={busy}>
            Tạo phiên bản mới
          </Button>
        ) : null}
      </div>

      <Card title={`Nhóm năng lực (trục Radar, ${groups.length}/4–7)`}>
        <div className="flex flex-wrap items-center gap-2">
          {groups.map((g, i) => {
            const used = groupUsage(g);
            const removeHint =
              groups.length <= 4 ? "Cần tối thiểu 4 nhóm" : used ? `Còn ${used} tiêu chí thuộc nhóm này — chuyển chúng sang nhóm khác trước` : "Xóa nhóm";
            return (
              <div key={i} className="flex items-center gap-1">
                <input
                  value={g}
                  disabled={!canEdit}
                  onChange={(e) => {
                    const old = groups[i];
                    const next = [...groups];
                    next[i] = e.target.value;
                    setGroups(next);
                    setCriteria((cs) => cs.map((c) => (c.competency_group === old ? { ...c, competency_group: e.target.value } : c)));
                    setDirty(true);
                  }}
                  className={`${input} w-auto min-w-48`}
                  aria-label={`Nhóm ${i + 1}`}
                />
                {canEdit ? (
                  <button
                    type="button"
                    onClick={() => removeGroup(i)}
                    disabled={groups.length <= 4 || used > 0}
                    title={removeHint}
                    aria-label={`Xóa nhóm ${g}`}
                    className="rounded px-1.5 text-muted hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-30"
                  >
                    ×
                  </button>
                ) : null}
              </div>
            );
          })}
          {canEdit && groups.length < 7 ? (
            <button type="button" onClick={addGroup} className="text-sm text-accent hover:underline">
              + Thêm nhóm
            </button>
          ) : null}
        </div>
        {canEdit ? (
          <p className="mt-2 text-xs text-muted">Mỗi nhóm phải có ít nhất một tiêu chí. Thứ tự nhóm là thứ tự trục Radar.</p>
        ) : null}
      </Card>

      <Card title={`Tiêu chí (${criteria.length})`}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-muted">
              <tr>
                <th className="py-2 pr-2">Tiêu chí</th>
                <th className="py-2 pr-2">Mức ưu tiên</th>
                <th className="py-2 pr-2">Nhóm năng lực</th>
                <th className="py-2 pr-2 text-right">Trọng số</th>
                <th className="py-2 text-right">Chuẩn hóa %</th>
                {canEdit ? <th className="py-2" aria-label="Xóa" /> : null}
              </tr>
            </thead>
            <tbody>
              {criteria.map((c, idx) => (
                <FragmentRow
                  key={c.key}
                  c={c}
                  idx={idx}
                  groups={groups}
                  canEdit={canEdit}
                  preview={preview(Number(c.weight_raw) || 0)}
                  expanded={expanded === c.key}
                  onToggle={() => setExpanded(expanded === c.key ? null : c.key)}
                  onChange={(p) => update(c.key, p)}
                  onRemove={criteria.length > 1 ? () => removeCriterion(c.key) : undefined}
                />
              ))}
            </tbody>
          </table>
        </div>
        {canEdit ? (
          <button type="button" onClick={addCriterion} className="mt-2 text-sm text-accent hover:underline">
            + Thêm tiêu chí
          </button>
        ) : null}
        <p className="mt-2 text-xs text-muted">Hệ thống tự chuẩn hóa tổng trọng số về 100 khi lưu. LLM không quyết định trọng số.</p>
      </Card>

      {rubric.excluded_requirements.length ? (
        <Card title="Yêu cầu không đưa vào chấm điểm (đề xuất)">
          <p className="mb-2 text-sm text-muted">Các điều kiện không kiểm chứng được qua CV. HR / Hiring Manager quyết định cách xử lý.</p>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {rubric.excluded_requirements.map((e, i) => (
              <li key={i}>
                {e.requirement} <span className="text-muted">— {e.reason}</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}

function FragmentRow({
  c,
  idx,
  groups,
  canEdit,
  preview,
  expanded,
  onToggle,
  onChange,
  onRemove,
}: {
  c: EditCriterion;
  idx: number;
  groups: string[];
  canEdit: boolean;
  preview: string;
  expanded: boolean;
  onToggle: () => void;
  onChange: (p: Partial<EditCriterion>) => void;
  onRemove?: () => void;
}) {
  const cols = canEdit ? 6 : 5;
  return (
    <>
      <tr className="border-t border-border align-top">
        <td className="py-2 pr-2">
          <div className="flex items-start gap-2">
            <span className="mt-1 text-xs text-muted">C{String(idx + 1).padStart(2, "0")}</span>
            <div className="flex-1">
              <input className={input} value={c.name} disabled={!canEdit} onChange={(e) => onChange({ name: e.target.value })} aria-label="Tên tiêu chí" />
              <button type="button" onClick={onToggle} className="mt-1 text-xs text-accent hover:underline">
                {expanded ? "Ẩn chi tiết" : "Mô tả & mức đáp ứng"}
              </button>
            </div>
          </div>
        </td>
        <td className="py-2 pr-2">
          <select className={input} value={c.priority} disabled={!canEdit} onChange={(e) => onChange({ priority: e.target.value as Priority })} aria-label="Mức ưu tiên">
            {(Object.keys(PRIORITY_LABEL) as Priority[]).map((p) => (
              <option key={p} value={p}>
                {PRIORITY_LABEL[p]}
              </option>
            ))}
          </select>
        </td>
        <td className="py-2 pr-2">
          <select className={input} value={c.competency_group} disabled={!canEdit} onChange={(e) => onChange({ competency_group: e.target.value })} aria-label="Nhóm năng lực">
            {groups.map((g) => (
              <option key={g} value={g}>
                {g}
              </option>
            ))}
          </select>
        </td>
        <td className="py-2 pr-2 text-right">
          <input
            type="number"
            min={0.1}
            step={0.5}
            className={`${input} w-20 text-right`}
            value={c.weight_raw}
            disabled={!canEdit}
            onChange={(e) => onChange({ weight_raw: Number(e.target.value) })}
            aria-label="Trọng số"
          />
        </td>
        <td className="py-2 text-right tabular-nums">{preview}</td>
        {canEdit ? (
          <td className="py-2 pl-2 text-right">
            <button
              type="button"
              onClick={onRemove}
              disabled={!onRemove}
              title={onRemove ? "Xóa tiêu chí" : "Rubric cần ít nhất một tiêu chí"}
              aria-label={`Xóa tiêu chí ${c.name || idx + 1}`}
              className="rounded px-1.5 text-muted hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-30"
            >
              ×
            </button>
          </td>
        ) : null}
      </tr>
      {expanded ? (
        <tr>
          <td colSpan={cols} className="pb-3">
            <div className="grid gap-2 rounded-md bg-background p-3 md:grid-cols-2">
              <label className="md:col-span-2 text-xs text-muted">
                Mô tả
                <textarea className={input} rows={2} value={c.description} disabled={!canEdit} onChange={(e) => onChange({ description: e.target.value })} />
              </label>
              <label className="text-xs text-muted">
                Đáp ứng đầy đủ (supported)
                <textarea
                  className={input}
                  rows={2}
                  value={c.level_descriptors.supported}
                  disabled={!canEdit}
                  onChange={(e) => onChange({ level_descriptors: { ...c.level_descriptors, supported: e.target.value } })}
                />
              </label>
              <label className="text-xs text-muted">
                Đáp ứng một phần (partial)
                <textarea
                  className={input}
                  rows={2}
                  value={c.level_descriptors.partial}
                  disabled={!canEdit}
                  onChange={(e) => onChange({ level_descriptors: { ...c.level_descriptors, partial: e.target.value } })}
                />
              </label>
              <fieldset className="md:col-span-2 text-xs text-muted">
                <legend>Loại bằng chứng được chấp nhận</legend>
                <div className="mt-1 flex flex-wrap gap-3">
                  {EVIDENCE_TYPES.map((t) => (
                    <label key={t} className="flex items-center gap-1 text-foreground">
                      <input
                        type="checkbox"
                        disabled={!canEdit}
                        checked={c.accepted_evidence_types.includes(t)}
                        onChange={(e) =>
                          onChange({
                            accepted_evidence_types: e.target.checked
                              ? [...c.accepted_evidence_types, t]
                              : c.accepted_evidence_types.filter((x: EvidenceType) => x !== t),
                          })
                        }
                      />
                      {EVIDENCE_LABEL[t]}
                    </label>
                  ))}
                </div>
              </fieldset>
            </div>
          </td>
        </tr>
      ) : null}
    </>
  );
}
