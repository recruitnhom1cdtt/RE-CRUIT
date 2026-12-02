"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { VStack } from "@astryxdesign/core/VStack";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, StatusBadge, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { Stepper } from "@/components/Flow";
import { ROLE_LABELS, useRole } from "@/lib/role";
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

const input = inputClass;

function toEdit(r: Rubric): { groups: string[]; criteria: EditCriterion[] } {
  return {
    groups: [...r.competency_groups],
    criteria: r.criteria.map((c) => ({ ...c, key: c.criterion_id })),
  };
}

export default function RubricPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { role, setRole } = useRole();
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

  // Warn before closing/reloading the tab with unsaved edits.
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const leave = (href: string) => {
    if (dirty && !window.confirm("Bạn có thay đổi chưa lưu. Rời trang và bỏ các thay đổi này?")) return;
    router.push(href);
  };

  const totalRaw = useMemo(() => criteria.reduce((s, c) => s + (Number(c.weight_raw) || 0), 0), [criteria]);

  // Rubric sanity hints (from trial feedback). Advisory only: HR and the Hiring Manager decide.
  const qualityWarnings = useMemo(() => {
    const out: string[] = [];
    const label = (i: number) => `C${String(i + 1).padStart(2, "0")}`;
    if (criteria.length < 5)
      out.push(
        `Rubric chỉ có ${criteria.length} tiêu chí. JD có thể chưa nêu rõ yêu cầu ứng viên. HR nên bổ sung JD (kỹ năng, kinh nghiệm, học vấn cần có) rồi phân tích lại, hoặc tự thêm tiêu chí trước khi khóa.`,
      );
    if (!criteria.some((c) => c.priority === "must_have"))
      out.push("Rubric chưa có tiêu chí Bắt buộc nào, nên sẽ không có cờ Must-have. Kiểm tra lại JD hoặc mức ưu tiên.");
    const must = criteria.map((c, i) => ({ c, i })).filter(({ c }) => c.priority === "must_have");
    const minMust = must.length ? Math.min(...must.map(({ c }) => Number(c.weight_raw) || 0)) : 0;
    criteria.forEach((c, i) => {
      if (c.priority !== "must_have" && must.length && (Number(c.weight_raw) || 0) > minMust)
        out.push(`${label(i)} “${c.name}” chỉ là ${c.priority === "should_have" ? "Nên có" : "Điểm cộng"} nhưng trọng số cao hơn một tiêu chí Bắt buộc.`);
      if (c.priority === "must_have" && /\b(link|đính kèm|liên kết|portfolio|attach)/i.test(c.level_descriptors.supported))
        out.push(`${label(i)} “${c.name}” là Bắt buộc nhưng mức “đáp ứng đầy đủ” đòi link/đính kèm. CV mô tả rất chi tiết vẫn chỉ được “một phần”. Kiểm tra JD có thật sự bắt buộc điều này không.`);
    });
    return out;
  }, [criteria]);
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
        !c.level_descriptors.supported.trim() && "mô tả mức “đáp ứng đầy đủ”",
        !c.level_descriptors.partial.trim() && "mô tả mức “đáp ứng một phần”",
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
        jd_source: c.jd_source ?? null,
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

  if (!rubric) return error ? <ErrorText message={error} /> : <Loading />;

  const nextStepText = locked ? (
    <>
      Rubric đã khóa nên không sửa được nữa, và đã dùng được để sàng lọc CV. Muốn thay đổi, hãy tạo phiên bản mới
      {role === "hr" ? " bằng nút “Tạo phiên bản mới”." : <> (chuyển vai trò sang <b>HR</b> để thấy nút “Tạo phiên bản mới”).</>}
    </>
  ) : rubric.status === "hr_reviewed" ? (
    role === "hiring_manager" ? (
      <>HR đã rà soát. Bạn kiểm tra yêu cầu chuyên môn, rồi bấm <b>Phê duyệt và khóa rubric</b>. Chưa thể sàng lọc CV.</>
    ) : (
      <>HR đã rà soát. Chờ <b>Hiring Manager</b> phê duyệt và khóa (đổi vai trò ở góc trên bên phải). Chưa thể sàng lọc CV.</>
    )
  ) : role === "hr" ? (
    <>Bản nháp do AI đề xuất. Bạn rà soát, chỉnh sửa, bấm <b>Lưu thay đổi</b>, rồi <b>Đánh dấu HR đã rà soát</b>. Chưa thể sàng lọc CV.</>
  ) : (
    <>Bản nháp do AI đề xuất, đang chờ <b>HR</b> rà soát. Chưa thể sàng lọc CV.</>
  );

  return (
    <VStack gap={6}>
      <div>
        <button type="button" onClick={() => leave(`/jobs/${rubric.job_id}#rubric`)} className="text-sm text-muted hover:text-foreground hover:underline">
          ← Về vị trí tuyển dụng
        </button>
        <PageHeader
          title={`Rubric phiên bản ${rubric.version}`}
          badge={<StatusBadge status={rubric.status} />}
          subtitle={
            <>
              {rubric.hr_reviewed_at ? `HR đã rà soát lúc ${new Date(rubric.hr_reviewed_at).toLocaleString("vi-VN")}. ` : ""}
              {rubric.approved_at ? `Hiring Manager phê duyệt lúc ${new Date(rubric.approved_at).toLocaleString("vi-VN")}.` : ""}
              <button type="button" onClick={() => leave(`/jobs/${rubric.job_id}#noi-dung-jd`)} className="ml-2 text-accent hover:underline">
                Đối chiếu với JD
              </button>
            </>
          }
        />
      </div>

      <Stepper stage={locked ? "screen" : rubric.status === "hr_reviewed" ? "approve" : "review"} />

      <div className="flex flex-col gap-3 rounded-xl border-l-4 border-orange bg-orange/5 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <p className="text-xs font-bold uppercase tracking-wider text-orange">{locked ? "Rubric đã khóa" : "Bước tiếp theo"}</p>
          <p className="text-sm">{nextStepText}</p>
        </div>
        {locked ? (
          <Link href={`/jobs/${rubric.job_id}#sang-loc`} className="skew-btn brand-gradient shrink-0 px-5 py-2.5 text-sm text-white shadow-md">
            <span>Sang bước sàng lọc CV →</span>
          </Link>
        ) : rubric.status === "hr_reviewed" && role === "hr" ? (
          <button type="button" className="skew-btn brand-gradient shrink-0 px-5 py-2.5 text-sm text-white shadow-md" onClick={() => setRole("hiring_manager")}>
            <span>Chuyển sang vai trò {ROLE_LABELS.hiring_manager}</span>
          </button>
        ) : rubric.status === "draft" && role === "hiring_manager" ? (
          <button type="button" className="skew-btn brand-gradient shrink-0 px-5 py-2.5 text-sm text-white shadow-md" onClick={() => setRole("hr")}>
            <span>Chuyển sang vai trò {ROLE_LABELS.hr}</span>
          </button>
        ) : null}
      </div>

      <ErrorText message={error} />

      {dirty ? <Banner status="warning" title="Có thay đổi chưa lưu" description="Bấm “Lưu thay đổi” trước khi rời trang hoặc đánh dấu đã rà soát." collapsible={false} /> : null}

      <div className="flex flex-wrap gap-2">
        {canEdit ? (
          <Button onClick={save} disabled={!dirty} loading={busy}>
            Lưu thay đổi
          </Button>
        ) : null}
        {role === "hr" && rubric.status === "draft" ? (
          <ConfirmButton
            variant="secondary"
            disabled={dirty || busy}
            title={dirty ? "Lưu thay đổi trước" : undefined}
            confirmTitle="Đánh dấu HR đã rà soát?"
            confirmText="Sau bước này, HR không sửa rubric được nữa. Rubric chuyển sang Hiring Manager để phê duyệt và khóa."
            confirmLabel="Xác nhận đã rà soát"
            onConfirm={() => transition("/hr-review")}
          >
            Đánh dấu HR đã rà soát
          </ConfirmButton>
        ) : null}
        {role === "hiring_manager" && rubric.status === "draft" ? (
          <Button disabled title="HR cần rà soát và bấm “Đánh dấu HR đã rà soát” trước, sau đó nút này mới dùng được.">
            Phê duyệt và khóa rubric
          </Button>
        ) : null}
        {role === "hiring_manager" && rubric.status === "hr_reviewed" ? (
          <ConfirmButton
            disabled={busy}
            confirmTitle="Phê duyệt và khóa rubric?"
            confirmText="Rubric đã khóa không thể sửa hay mở khóa. Mọi CV sẽ được chấm theo đúng các tiêu chí và trọng số này. Muốn thay đổi sau này phải tạo phiên bản mới."
            confirmLabel="Phê duyệt và khóa"
            actionVariant="destructive"
            onConfirm={() => transition("/approve")}
          >
            Phê duyệt và khóa rubric
          </ConfirmButton>
        ) : null}
        {role === "hr" && locked ? (
          <ConfirmButton
            variant="secondary"
            disabled={busy}
            confirmTitle="Tạo phiên bản mới?"
            confirmText="Hệ thống tạo bản nháp mới, sao chép từ rubric này để chỉnh sửa. Rubric hiện tại và các kết quả đã chấm vẫn giữ nguyên."
            confirmLabel="Tạo phiên bản mới"
            onConfirm={() => transition("/new-version")}
          >
            Tạo phiên bản mới
          </ConfirmButton>
        ) : null}
      </div>

      <Card title={`Nhóm năng lực (${groups.length} nhóm, cần từ 4 đến 7)`}>
        <div className="flex flex-wrap items-center gap-2">
          {groups.map((g, i) => {
            const used = groupUsage(g);
            const removeHint =
              groups.length <= 4 ? "Cần tối thiểu 4 nhóm" : used ? `Còn ${used} tiêu chí thuộc nhóm này, hãy chuyển chúng sang nhóm khác trước` : "Xóa nhóm";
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
          <p className="mt-2 text-xs text-muted">Mỗi nhóm phải có ít nhất một tiêu chí. Mỗi nhóm là một trục của biểu đồ radar, theo đúng thứ tự này.</p>
        ) : null}
      </Card>

      {qualityWarnings.length ? (
        <Banner
          status="warning"
          title="Nên xem lại trước khi khóa"
          description={
            <ul className="list-disc space-y-1 pl-5">
              {qualityWarnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          }
          collapsible={false}
        />
      ) : null}

      <Card title={`Tiêu chí (${criteria.length})`}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-muted">
              <tr>
                <th className="py-2 pr-2">Tiêu chí</th>
                <th className="py-2 pr-2">Mức ưu tiên</th>
                <th className="py-2 pr-2">Nhóm năng lực</th>
                <th className="py-2 pr-2 text-right">Trọng số</th>
                <th className="py-2 text-right">Tỷ trọng (%)</th>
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
        <p className="mt-2 text-xs text-muted">
          Hệ thống tự quy đổi tổng trọng số về 100% khi lưu. Trọng số do con người quyết định, AI không tự đặt trọng số.
        </p>
      </Card>

      {rubric.excluded_requirements.length ? (
        <Card title="Yêu cầu không đưa vào chấm điểm (AI đề xuất)">
          <Hint>
            Các điều kiện không kiểm chứng được qua CV (địa điểm, thời gian làm việc…) hoặc không được dùng để chấm (giới tính, tuổi…). HR và Hiring
            Manager trao đổi trực tiếp với ứng viên khi phỏng vấn.
          </Hint>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {rubric.excluded_requirements.map((e, i) => (
              <li key={i}>
                {e.requirement} <span className="text-muted">— {e.reason}</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {wf?.thread_id ? (
        <details className="text-xs text-muted">
          <summary className="cursor-pointer">Thông tin kỹ thuật</summary>
          <p className="mt-1">
            Luồng xử lý LangGraph <span className="font-mono">{wf.thread_id}</span>:{" "}
            {wf.next.includes("await_rubric_approval")
              ? "đang tạm dừng chờ phê duyệt rubric (trạng thái lưu trong PostgreSQL)."
              : wf.persisted
                ? "đã tiếp tục sau khi rubric được khóa."
                : "không tìm thấy trạng thái đã lưu."}
          </p>
        </details>
      ) : null}
    </VStack>
  );
}

/** Traceability badge: was this criterion's JD requirement found verbatim in the JD (checked by the backend)? */
function JdSourceTag({ c }: { c: EditCriterion }) {
  if (!c.jd_source || c.jd_source_verified == null) return null;
  return c.jd_source_verified ? (
    <span className="rounded bg-green-100 px-1.5 py-0.5 text-[11px] text-green-800 dark:bg-green-900/40 dark:text-green-200" title={c.jd_source}>
      ✓ Có căn cứ trong JD
    </span>
  ) : (
    <span
      className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] text-amber-800 dark:bg-amber-900/40 dark:text-amber-200"
      title="Đoạn căn cứ AI đưa ra không khớp nguyên văn với JD. HR nên kiểm tra tiêu chí này có thật sự xuất phát từ JD không."
    >
      ⚠ Căn cứ chưa khớp JD
    </span>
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
              <div className="mt-1 flex flex-wrap items-center gap-2">
                <button type="button" onClick={onToggle} className="text-xs text-accent hover:underline">
                  {expanded ? "Ẩn chi tiết" : "Xem mô tả, mức đáp ứng và căn cứ JD"}
                </button>
                <JdSourceTag c={c} />
              </div>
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
              title={onRemove ? "Xóa tiêu chí (chỉ có hiệu lực sau khi lưu)" : "Rubric cần ít nhất một tiêu chí"}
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
              <div className="md:col-span-2 text-xs text-muted">
                Căn cứ trong JD{" "}
                {c.jd_source ? (
                  <>
                    <JdSourceTag c={c} />
                    <blockquote className="mt-1 rounded-md border-l-4 border-border bg-surface px-2 py-1 text-sm text-foreground">“{c.jd_source}”</blockquote>
                  </>
                ) : (
                  <span>– không có (tiêu chí do HR thêm hoặc rubric tạo trước khi có tính năng truy vết).</span>
                )}
              </div>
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
