"use client";

import { useMemo, useState } from "react";
import { Button, ErrorText, Hint, inputClass } from "@/components/ui";
import { fmtTime } from "@/lib/format";
import type { ProfileConflicts, ProfileVersion } from "@/lib/types";

type Item = Record<string, unknown>;
export type Structured = {
  summary?: string;
  skills?: string[];
  experience?: Item[];
  education?: Item[];
  projects?: Item[];
};

const EXP_KEYS = ["title", "organization", "period"] as const;
const EDU_KEYS = ["degree", "institution", "period"] as const;
const EXP_LABEL: Record<string, string> = { title: "Chức danh / vai trò", organization: "Tổ chức", period: "Thời gian" };
const EDU_LABEL: Record<string, string> = { degree: "Ngành / bằng cấp", institution: "Trường", period: "Thời gian" };

export function itemLabel(i: unknown): string {
  if (i && typeof i === "object") {
    const o = i as Item;
    return ["title", "organization", "degree", "institution", "name", "period"]
      .map((k) => o[k])
      .filter(Boolean)
      .join(" · ");
  }
  return String(i ?? "");
}

export function createdByLabel(by: string): string {
  return by === "hr" ? "HR sửa tay" : "Agent trích xuất từ CV";
}

/** Read-only view of one profile version. */
export function ProfileView({ data }: { data: Structured }) {
  return (
    <div className="space-y-2 text-sm">
      {data.summary ? <p>{data.summary}</p> : null}
      <p>
        <b>Kỹ năng:</b> {data.skills?.length ? data.skills.join(", ") : <span className="text-muted">chưa có</span>}
      </p>
      <div>
        <b>Kinh nghiệm:</b>
        {data.experience?.length ? (
          <ul className="list-disc pl-5">
            {data.experience.map((e, i) => (
              <li key={i}>{itemLabel(e)}</li>
            ))}
          </ul>
        ) : (
          <span className="text-muted"> chưa có</span>
        )}
      </div>
      <div>
        <b>Học vấn:</b>
        {data.education?.length ? (
          <ul className="list-disc pl-5">
            {data.education.map((e, i) => (
              <li key={i}>{itemLabel(e)}</li>
            ))}
          </ul>
        ) : (
          <span className="text-muted"> chưa có</span>
        )}
      </div>
      {data.projects?.length ? (
        <div>
          <b>Dự án:</b>
          <ul className="list-disc pl-5">
            {data.projects.map((p, i) => (
              <li key={i}>{itemLabel(p)}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function ItemsEditor({
  label,
  items,
  keys,
  names,
  onChange,
}: {
  label: string;
  items: Item[];
  keys: readonly string[];
  names: Record<string, string>;
  onChange: (v: Item[]) => void;
}) {
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-semibold">{label}</legend>
      {items.map((it, i) => (
        <div key={i} className="grid gap-2 sm:grid-cols-[1fr_1fr_10rem_auto]">
          {keys.map((k) => (
            <input
              key={k}
              className={inputClass}
              placeholder={names[k]}
              aria-label={`${label} ${i + 1}: ${names[k]}`}
              value={String(it[k] ?? "")}
              onChange={(e) => onChange(items.map((x, j) => (j === i ? { ...x, [k]: e.target.value } : x)))}
            />
          ))}
          <Button size="sm" variant="secondary" onClick={() => onChange(items.filter((_, j) => j !== i))}>
            Xóa
          </Button>
        </div>
      ))}
      <Button size="sm" variant="secondary" onClick={() => onChange([...items, Object.fromEntries(keys.map((k) => [k, ""]))])}>
        + Thêm dòng
      </Button>
    </fieldset>
  );
}

/** HR corrects what the agent extracted. Saving creates a new profile version with the reason (history kept). */
export function ProfileEditor({
  data,
  busy,
  error,
  onSave,
  onCancel,
}: {
  data: Structured;
  busy: boolean;
  error: string | null;
  onSave: (v: Structured, note: string) => void;
  onCancel: () => void;
}) {
  const [summary, setSummary] = useState(data.summary ?? "");
  const [skills, setSkills] = useState((data.skills ?? []).join(", "));
  const [experience, setExperience] = useState<Item[]>(data.experience ?? []);
  const [education, setEducation] = useState<Item[]>(data.education ?? []);
  const [note, setNote] = useState("");
  return (
    <div className="space-y-3">
      <Hint>Sửa chỗ agent trích xuất sai. Khi lưu, hệ thống tạo phiên bản hồ sơ mới và giữ bản cũ. Các kết quả đánh giá dựa trên dữ liệu cũ chuyển sang “cần đánh giá lại”.</Hint>
      <label className="block text-sm">
        Tóm tắt
        <textarea className={`${inputClass} min-h-[4rem]`} value={summary} onChange={(e) => setSummary(e.target.value)} />
      </label>
      <label className="block text-sm">
        Kỹ năng (cách nhau bằng dấu phẩy)
        <input className={inputClass} value={skills} onChange={(e) => setSkills(e.target.value)} />
      </label>
      <ItemsEditor label="Kinh nghiệm" items={experience} keys={EXP_KEYS} names={EXP_LABEL} onChange={setExperience} />
      <ItemsEditor label="Học vấn" items={education} keys={EDU_KEYS} names={EDU_LABEL} onChange={setEducation} />
      <label className="block text-sm">
        Lý do sửa (bắt buộc, lưu vào lịch sử)
        <input className={inputClass} placeholder="Ví dụ: AI bỏ sót chứng chỉ, đọc nhầm tên trường" value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <ErrorText message={error} />
      <div className="flex flex-wrap gap-2">
        <Button
          loading={busy}
          disabled={note.trim().length < 3}
          onClick={() =>
            onSave(
              {
                summary,
                skills: skills.split(",").map((s) => s.trim()).filter(Boolean),
                experience,
                education,
              },
              note.trim(),
            )
          }
        >
          Lưu phiên bản mới
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          Hủy
        </Button>
      </div>
    </div>
  );
}

const CONFLICT_LABEL: Record<string, string> = { skills: "Kỹ năng", experience: "Kinh nghiệm", education: "Học vấn" };

export function conflictCount(c: ProfileConflicts | null | undefined): number {
  if (!c) return 0;
  return (c.skills?.length ?? 0) + (c.experience?.length ?? 0) + (c.education?.length ?? 0);
}

/** Information of the previous profile that the new CV no longer mentions. Never deleted automatically. */
export function ConflictNotice({ conflicts, busy, onReviewed, onEdit }: { conflicts: ProfileConflicts; busy: boolean; onReviewed: () => void; onEdit: () => void }) {
  const reviewed = Boolean(conflicts.reviewed_at);
  return (
    <div className={`space-y-2 rounded-xl border-l-4 p-4 text-sm ${reviewed ? "border-border bg-background" : "border-orange bg-orange/5"}`}>
      <p className="font-bold text-navy">{reviewed ? "Thông tin mâu thuẫn (đã xem)" : "Cần xem lại: CV mới không nhắc lại một số thông tin cũ"}</p>
      <p>Hệ thống không tự xóa thông tin cũ. Hãy kiểm tra với ứng viên nếu cần, rồi sửa hồ sơ hoặc đánh dấu đã xem.</p>
      <ul className="list-disc pl-5">
        {(["skills", "experience", "education"] as const).map((k) =>
          conflicts[k]?.length ? (
            <li key={k}>
              <b>{CONFLICT_LABEL[k]}:</b> {conflicts[k]!.join("; ")}
            </li>
          ) : null,
        )}
      </ul>
      {reviewed ? (
        <p className="text-muted">Đã xem lúc {fmtTime(conflicts.reviewed_at!)}.</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={onEdit}>
            Sửa hồ sơ
          </Button>
          <Button size="sm" loading={busy} onClick={onReviewed}>
            Đã xem, giữ như hiện tại
          </Button>
        </div>
      )}
    </div>
  );
}

function diffList(a: string[], b: string[]) {
  const norm = (s: string) => s.trim().toLowerCase();
  const sa = new Set(a.map(norm));
  const sb = new Set(b.map(norm));
  return { added: b.filter((x) => !sa.has(norm(x))), removed: a.filter((x) => !sb.has(norm(x))) };
}

/** Compare two profile versions side by side: what was added and what is no longer there. */
export function VersionCompare({ versions, cvVersionOf }: { versions: ProfileVersion[]; cvVersionOf: (id: number | null) => number | string }) {
  const [a, setA] = useState(versions[1]?.id ?? versions[0]?.id);
  const [b, setB] = useState(versions[0]?.id);
  const va = versions.find((v) => v.id === a);
  const vb = versions.find((v) => v.id === b);
  const rows = useMemo(() => {
    if (!va || !vb) return [];
    const sa = va.structured as Structured;
    const sb = vb.structured as Structured;
    return [
      { key: "Kỹ năng", ...diffList(sa.skills ?? [], sb.skills ?? []) },
      { key: "Kinh nghiệm", ...diffList((sa.experience ?? []).map(itemLabel), (sb.experience ?? []).map(itemLabel)) },
      { key: "Học vấn", ...diffList((sa.education ?? []).map(itemLabel), (sb.education ?? []).map(itemLabel)) },
      { key: "Dự án", ...diffList((sa.projects ?? []).map(itemLabel), (sb.projects ?? []).map(itemLabel)) },
    ];
  }, [va, vb]);
  if (versions.length < 2) return <Hint>Mới có một phiên bản hồ sơ; chưa có gì để so sánh.</Hint>;
  const label = (v: ProfileVersion) => `Hồ sơ v${v.version} (CV v${cvVersionOf(v.source_version_id)}, ${createdByLabel(v.created_by)})`;
  const same = rows.every((r) => !r.added.length && !r.removed.length) && (va?.structured as Structured)?.summary === (vb?.structured as Structured)?.summary;
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <select className={`${inputClass} w-auto`} value={a} onChange={(e) => setA(Number(e.target.value))} aria-label="Phiên bản cũ">
          {versions.map((v) => (
            <option key={v.id} value={v.id}>
              {label(v)}
            </option>
          ))}
        </select>
        <span className="text-muted">so với</span>
        <select className={`${inputClass} w-auto`} value={b} onChange={(e) => setB(Number(e.target.value))} aria-label="Phiên bản mới">
          {versions.map((v) => (
            <option key={v.id} value={v.id}>
              {label(v)}
            </option>
          ))}
        </select>
      </div>
      {same ? (
        <Hint>Hai phiên bản giống nhau.</Hint>
      ) : (
        <table className="w-full">
          <thead className="text-left text-muted">
            <tr>
              <th className="py-1 pr-3">Mục</th>
              <th className="py-1 pr-3">Thêm vào</th>
              <th className="py-1 pr-3">Không còn trong bản sau</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-t border-border align-top">
                <td className="py-1.5 pr-3 font-semibold">{r.key}</td>
                <td className="whitespace-pre-line py-1.5 pr-3 text-emerald-700">{r.added.length ? r.added.map((x) => `+ ${x}`).join("\n") : "–"}</td>
                <td className="whitespace-pre-line py-1.5 pr-3 text-red-600">{r.removed.length ? r.removed.map((x) => `− ${x}`).join("\n") : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
