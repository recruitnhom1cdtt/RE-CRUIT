"use client";

import { useEffect, useState } from "react";
import { Button, Card, ErrorText, Hint, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import {
  PROTECTED_ATTRIBUTE_LABEL,
  type JobDetail,
  type ProtectedAttribute,
  type SpecialCheck,
  type SpecialRequirement,
  type SpecialRequirementInput,
} from "@/lib/types";

export const POLICY_TEXT =
  "Mặc định AI không dùng giới tính, độ tuổi, chiều cao, ngoại hình, quê quán, tình trạng hôn nhân để ghép hay đánh giá CV. " +
  "Chỉ khai báo yêu cầu có căn cứ công việc và đúng pháp luật. Độ tuổi, chiều cao không đạt thì CV bị lọc; " +
  "giới tính, hôn nhân, quê quán không khớp thì không tự loại, chỉ chuyển HR xem xét. Ngoại hình không đọc được từ CV. " +
  "Tách riêng khỏi điểm rubric năng lực.";

const blank = (attribute: ProtectedAttribute = "gender"): SpecialRequirementInput => ({
  attribute,
  value: attribute === "gender" ? "female" : attribute === "marital_status" ? "single" : "",
  min_value: null,
  max_value: null,
});

const numberOrNull = (v: string) => (v.trim() === "" ? null : Number(v));

/** Editable list of special requirements (hiring request form and position settings). One per attribute. */
export function SpecialRequirementsEditor({
  value,
  onChange,
}: {
  value: SpecialRequirementInput[];
  onChange: (v: SpecialRequirementInput[]) => void;
}) {
  const set = (i: number, patch: Partial<SpecialRequirementInput>) => onChange(value.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const used = new Set(value.map((x) => x.attribute));
  const free = (Object.keys(PROTECTED_ATTRIBUTE_LABEL) as ProtectedAttribute[]).filter((a) => !used.has(a));
  return (
    <div className="space-y-2">
      {value.map((sr, i) => (
        <div key={i} className="flex flex-wrap items-end gap-2 rounded-lg border border-border bg-background p-3 text-sm">
          <label className="space-y-1">
            <span className="block font-medium">Thuộc tính</span>
            <select
              className={inputClass}
              value={sr.attribute}
              onChange={(e) => onChange(value.map((x, j) => (j === i ? blank(e.target.value as ProtectedAttribute) : x)))}
            >
              {(Object.entries(PROTECTED_ATTRIBUTE_LABEL) as [ProtectedAttribute, string][])
                .filter(([k]) => k === sr.attribute || !used.has(k))
                .map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
            </select>
          </label>
          {sr.attribute === "gender" || sr.attribute === "marital_status" ? (
            <label className="space-y-1">
              <span className="block font-medium">Yêu cầu</span>
              <select className={inputClass} value={sr.value ?? ""} onChange={(e) => set(i, { value: e.target.value })}>
                {(sr.attribute === "gender"
                  ? [["female", "Nữ"], ["male", "Nam"]]
                  : [["single", "Độc thân"], ["married", "Đã kết hôn"]]
                ).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          {sr.attribute === "age" || sr.attribute === "height" ? (
            <>
              {(["min_value", "max_value"] as const).map((k) => (
                <label key={k} className="w-32 space-y-1">
                  <span className="block font-medium">
                    {k === "min_value" ? "Từ" : "Đến"} ({sr.attribute === "age" ? "tuổi" : "cm"})
                  </span>
                  <input type="number" min={0} max={300} className={inputClass} value={sr[k] ?? ""}
                    onChange={(e) => set(i, { [k]: numberOrNull(e.target.value) })} />
                </label>
              ))}
            </>
          ) : null}
          {sr.attribute === "hometown" || sr.attribute === "appearance" ? (
            <label className="min-w-60 flex-1 space-y-1">
              <span className="block font-medium">Yêu cầu</span>
              <input className={inputClass} value={sr.value ?? ""} maxLength={300}
                placeholder={sr.attribute === "hometown" ? "VD: Hà Nội, Hải Phòng" : "Mô tả yêu cầu"}
                onChange={(e) => set(i, { value: e.target.value })} />
            </label>
          ) : null}
          <Button size="sm" variant="ghost" onClick={() => onChange(value.filter((_, j) => j !== i))}>
            Bỏ
          </Button>
          {sr.attribute === "appearance" ? (
            <p className="w-full text-xs text-muted">CV thường không ghi ngoại hình: hệ thống không tự đánh giá, HR kiểm tra.</p>
          ) : null}
        </div>
      ))}
      {free.length ? (
        <Button size="sm" variant="secondary" onClick={() => onChange([...value, blank(free[0])])}>
          + Thêm yêu cầu đặc thù
        </Button>
      ) : null}
    </div>
  );
}

export function specialRequirementsProblem(items: SpecialRequirementInput[]): string | null {
  for (const sr of items) {
    const label = PROTECTED_ATTRIBUTE_LABEL[sr.attribute];
    if ((sr.attribute === "age" || sr.attribute === "height") && sr.min_value == null && sr.max_value == null)
      return `${label}: nhập giá trị tối thiểu hoặc tối đa.`;
    if (
      (sr.attribute === "age" || sr.attribute === "height") &&
      sr.min_value != null &&
      sr.max_value != null &&
      sr.min_value > sr.max_value
    )
      return `${label}: giá trị tối thiểu lớn hơn tối đa.`;
    if ((sr.attribute === "hometown" || sr.attribute === "appearance") && (sr.value ?? "").trim().length < 2)
      return `${label}: ghi rõ yêu cầu.`;
  }
  return null;
}

const CHECK_TONE: Record<SpecialCheck["result"], string> = {
  pass: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  fail: "bg-red-50 text-red-700 ring-red-200",
  unknown: "bg-amber-50 text-amber-700 ring-amber-200",
  review: "bg-orange/10 text-orange ring-orange/30",
};

/** Result of the position's special requirements on one CV (shown apart from the score). */
export function SpecialCheckChip({ check }: { check: SpecialCheck }) {
  const title = check.items.map((i) => `${i.requirement}: ${i.result_label}${i.value_found ? ` (CV: ${i.value_found})` : ""}`).join("\n");
  return (
    <span title={title} className={`mr-2 inline-block rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${CHECK_TONE[check.result]}`}>
      Yêu cầu đặc thù: {check.result_label}
    </span>
  );
}

export function SpecialCheckCard({ check }: { check: SpecialCheck }) {
  return (
    <Card title="Yêu cầu đặc thù của vị trí">
      <p className="text-sm">
        <SpecialCheckChip check={check} />
        <span className="text-muted">Theo yêu cầu HR khai báo, tách riêng khỏi điểm rubric. Giới tính, hôn nhân, quê quán không khớp thì chỉ chuyển HR xem xét.</span>
      </p>
      <ul className="space-y-1 text-sm">
        {check.items.map((i) => (
          <li key={i.attribute}>
            <b className="text-navy">{i.requirement}</b> → {i.result_label}
            {i.value_found ? <span className="text-muted"> (CV ghi: {i.value_found})</span> : null}
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** Special requirements of a position: HR declares them directly; they filter CVs at once. */
export function SpecialRequirementsPanel({
  jobId,
  editable = true,
  onChanged,
}: {
  jobId: number;
  editable?: boolean;
  onChanged?: () => void;
}) {
  const { role } = useRole();
  const [items, setItems] = useState<SpecialRequirement[] | null>(null);
  const [edit, setEdit] = useState<SpecialRequirementInput[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    api<JobDetail>(`/api/jobs/${jobId}`, role)
      .then((j) => setItems(j.special_requirements ?? []))
      .catch(() => setItems([]));
  }, [jobId, role]);

  if (items === null) return null;
  const canEdit = editable && role === "hr";

  const save = async () => {
    if (!edit) return;
    const problem = specialRequirementsProblem(edit);
    if (problem) return setError(problem);
    setBusy(true);
    setError(null);
    try {
      const j = await api<JobDetail & { special_filter?: { filtered: number; restored: number } }>(
        `/api/jobs/${jobId}/special-requirements`,
        role,
        { method: "PUT", body: JSON.stringify({ items: edit }) },
      );
      setItems(j.special_requirements ?? []);
      setEdit(null);
      const f = j.special_filter;
      setNotice(
        f && (f.filtered || f.restored)
          ? `Đã lọc lại ứng viên: ${f.filtered} không đạt, ${f.restored} trở lại hàng chờ HR.`
          : "Đã lưu. Áp dụng ngay cho các CV ghép vào vị trí này.",
      );
      onChanged?.();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card
      title="Yêu cầu đặc thù"
      actions={
        canEdit && !edit ? (
          <Button size="sm" variant="secondary"
            onClick={() => (setNotice(null), setEdit(items.map(({ attribute, value, min_value, max_value }) => ({ attribute, value, min_value, max_value }))))}>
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
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {items.map((sr) => (
            <li key={sr.attribute}>{sr.text}</li>
          ))}
        </ul>
      ) : (
        <p className="text-sm">Không có. AI bỏ qua hoàn toàn các thuộc tính trên khi ghép và đánh giá CV.</p>
      )}
      {notice ? <p className="text-sm text-emerald-700">{notice}</p> : null}
    </Card>
  );
}
