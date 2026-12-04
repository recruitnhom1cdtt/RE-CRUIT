"use client";

import { useEffect, useState } from "react";
import { Button, Card, ErrorText, Hint, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import {
  PROTECTED_ATTRIBUTE_LABEL,
  type JobDetail,
  type ProtectedAttribute,
  type SpecialRequirement,
  type SpecialRequirementInput,
} from "@/lib/types";

export const POLICY_TEXT =
  "AI không dùng giới tính, độ tuổi, ngoại hình, quê quán, tình trạng hôn nhân để đánh giá hay lọc CV. " +
  "Chỉ khai báo yêu cầu đặc thù khi công việc thật sự đòi hỏi: HR xác nhận, ghi căn cứ, Hiring Manager phê duyệt. " +
  "Kể cả khi được duyệt, AI vẫn không chấm yêu cầu này; HR kiểm tra thủ công.";

const blank = (): SpecialRequirementInput => ({ attribute: "gender", requirement: "", justification: "", hr_confirmed: false });

/** Editable list of special requirements (used in the hiring request form and on the position). */
export function SpecialRequirementsEditor({
  value,
  onChange,
}: {
  value: SpecialRequirementInput[];
  onChange: (v: SpecialRequirementInput[]) => void;
}) {
  const set = (i: number, patch: Partial<SpecialRequirementInput>) => onChange(value.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  return (
    <div className="space-y-3">
      {value.map((sr, i) => (
        <div key={i} className="space-y-2 rounded-lg border border-border bg-background p-3 text-sm">
          <div className="grid gap-2 sm:grid-cols-[12rem_1fr]">
            <label className="space-y-1">
              <span className="font-medium">Thuộc tính</span>
              <select className={inputClass} value={sr.attribute} onChange={(e) => set(i, { attribute: e.target.value as ProtectedAttribute })}>
                {Object.entries(PROTECTED_ATTRIBUTE_LABEL).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-medium">Yêu cầu</span>
              <input className={inputClass} value={sr.requirement} maxLength={300} placeholder="VD: Chiều cao từ 1m60"
                onChange={(e) => set(i, { requirement: e.target.value })} />
            </label>
          </div>
          <label className="block space-y-1">
            <span className="font-medium">Căn cứ theo tính chất công việc</span>
            <textarea className={`${inputClass} min-h-16`} value={sr.justification} maxLength={1000}
              placeholder="Vì sao công việc này bắt buộc cần yêu cầu trên (ít nhất 10 ký tự)."
              onChange={(e) => set(i, { justification: e.target.value })} />
          </label>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={sr.hr_confirmed} onChange={(e) => set(i, { hr_confirmed: e.target.checked })} />
              <span>HR xác nhận yêu cầu này có căn cứ phù hợp với tính chất công việc</span>
            </label>
            <Button size="sm" variant="ghost" onClick={() => onChange(value.filter((_, j) => j !== i))}>
              Bỏ yêu cầu này
            </Button>
          </div>
        </div>
      ))}
      {value.length < 5 ? (
        <Button size="sm" variant="secondary" onClick={() => onChange([...value, blank()])}>
          + Thêm yêu cầu đặc thù
        </Button>
      ) : null}
    </div>
  );
}

export function specialRequirementsProblem(items: SpecialRequirementInput[]): string | null {
  for (const sr of items) {
    const label = PROTECTED_ATTRIBUTE_LABEL[sr.attribute];
    if (sr.requirement.trim().length < 2) return `Yêu cầu đặc thù “${label}”: ghi rõ yêu cầu.`;
    if (sr.justification.trim().length < 10) return `Yêu cầu đặc thù “${label}”: ghi căn cứ (ít nhất 10 ký tự).`;
    if (!sr.hr_confirmed) return `Yêu cầu đặc thù “${label}”: HR cần tích xác nhận.`;
  }
  return null;
}

function StatusChip({ sr }: { sr: SpecialRequirement }) {
  return sr.status === "approved" ? (
    <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">Đã phê duyệt</span>
  ) : (
    <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-700 ring-1 ring-amber-200">Chờ Hiring Manager phê duyệt</span>
  );
}

export function SpecialRequirementsList({ items }: { items: SpecialRequirement[] }) {
  return (
    <ul className="space-y-2 text-sm">
      {items.map((sr, i) => (
        <li key={i} className="rounded-lg border border-border bg-background p-3">
          <div className="flex flex-wrap items-center gap-2">
            <b className="text-navy">{sr.attribute_label}:</b> <span>{sr.requirement}</span> <StatusChip sr={sr} />
          </div>
          <p className="mt-1 text-muted">Căn cứ: {sr.justification}</p>
        </li>
      ))}
    </ul>
  );
}

/** Special requirements of a position: HR edits them, everyone sees them (the HM approves them with the rubric). */
export function SpecialRequirementsPanel({
  jobId,
  editable = true,
  compact = false,
  onChanged,
}: {
  jobId: number;
  editable?: boolean;
  compact?: boolean;
  onChanged?: () => void;
}) {
  const { role } = useRole();
  const [items, setItems] = useState<SpecialRequirement[] | null>(null);
  const [edit, setEdit] = useState<SpecialRequirementInput[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<JobDetail>(`/api/jobs/${jobId}`, role)
      .then((j) => setItems(j.special_requirements ?? []))
      .catch(() => setItems([]));
  }, [jobId, role]);

  if (items === null) return null;
  if (compact && items.length === 0) return null;
  const canEdit = editable && role === "hr";

  const save = async () => {
    if (!edit) return;
    const problem = specialRequirementsProblem(edit);
    if (problem) return setError(problem);
    setBusy(true);
    setError(null);
    try {
      const j = await api<JobDetail>(`/api/jobs/${jobId}/special-requirements`, role, {
        method: "PUT",
        body: JSON.stringify({ items: edit }),
      });
      setItems(j.special_requirements ?? []);
      setEdit(null);
      onChanged?.();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card
      title="Yêu cầu đặc thù (thuộc tính được bảo vệ)"
      actions={
        canEdit && !edit ? (
          <Button size="sm" variant="secondary"
            onClick={() => setEdit(items.map(({ attribute, requirement, justification }) => ({ attribute, requirement, justification, hr_confirmed: true })))}>
            {items.length ? "Sửa" : "Khai báo"}
          </Button>
        ) : undefined
      }
    >
      <Hint>{POLICY_TEXT}</Hint>
      {edit ? (
        <>
          <SpecialRequirementsEditor value={edit} onChange={setEdit} />
          <ErrorText message={error} />
          <div className="flex gap-2">
            <Button size="sm" loading={busy} onClick={save}>
              Lưu
            </Button>
            <Button size="sm" variant="ghost" onClick={() => (setEdit(null), setError(null))}>
              Hủy
            </Button>
          </div>
        </>
      ) : items.length ? (
        <SpecialRequirementsList items={items} />
      ) : (
        <p className="text-sm">Vị trí này không có yêu cầu đặc thù: AI bỏ qua hoàn toàn các thuộc tính trên khi ghép và đánh giá.</p>
      )}
    </Card>
  );
}
