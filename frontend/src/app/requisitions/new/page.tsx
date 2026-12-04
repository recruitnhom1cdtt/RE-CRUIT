"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { Stepper } from "@/components/Flow";
import { Card, ConfirmButton, ErrorText, Hint, PageHeader, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import { LEVEL_LABEL, type Requisition } from "@/lib/types";

const EMPTY: Requisition = {
  title: "",
  department: "",
  level: "intern",
  headcount: 1,
  employment_type: "Toàn thời gian",
  location: "",
  reason: "",
  responsibilities: "",
  must_have: "",
  nice_to_have: "",
  notes: "",
  language: "vi",
};

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1 text-sm">
      <span className="font-medium">{label}</span>
      {children}
      {hint ? <span className="block text-xs text-muted">{hint}</span> : null}
    </label>
  );
}

/** Step 1 of the hiring process: the Hiring Manager (or HR) files a hiring request; the JD agent drafts the JD
 * and the rubric, then stops for human review. */
export default function NewRequisitionPage() {
  const { role } = useRole();
  const router = useRouter();
  const [f, setF] = useState<Requisition>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof Requisition>(k: K, v: Requisition[K]) => setF((x) => ({ ...x, [k]: v }));
  const ready = f.title.trim().length >= 2 && f.must_have.trim().length >= 2;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const body = Object.fromEntries(Object.entries(f).map(([k, v]) => [k, typeof v === "string" && v.trim() === "" ? null : v]));
      const out = await api<{ job_id: number; rubric_id: number | null; analysis_error: string | null }>("/api/requisitions", role, {
        method: "POST",
        body: JSON.stringify({ ...body, responsibilities: f.responsibilities, must_have: f.must_have }),
      });
      router.push(`/jobs/${out.job_id}#jd`);
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(false);
    }
  };

  if (role !== "hr") {
    return <Hint>Yêu cầu tuyển dụng do HR nhập. Đổi vai trò sang HR ở góc trên bên phải.</Hint>;
  }

  return (
    <VStack gap={4}>
      <PageHeader
        back={{ href: "/jobs", label: "Vị trí tuyển dụng" }}
        title="Yêu cầu tuyển dụng mới"
        subtitle="HR nhập nhu cầu tuyển dụng (theo đề nghị của bộ phận). Job Creation Agent soạn JD phiên bản 1 và rubric nháp; vị trí ở trạng thái Nháp. HR trao đổi thêm với agent, gửi phê duyệt; Hiring Manager phê duyệt thì vị trí mở."
      />
      <Stepper stage="jd" />
      <Card title="Thông tin vị trí">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Tên vị trí *">
            <input className={inputClass} value={f.title} onChange={(e) => set("title", e.target.value)} placeholder="VD: Thực tập sinh Business Analyst" />
          </Field>
          <Field label="Bộ phận">
            <input className={inputClass} value={f.department ?? ""} onChange={(e) => set("department", e.target.value)} />
          </Field>
          <Field label="Cấp bậc *">
            <select className={inputClass} value={f.level} onChange={(e) => set("level", e.target.value as Requisition["level"])}>
              {Object.entries(LEVEL_LABEL).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Số lượng cần tuyển *">
            <input type="number" min={1} max={50} className={inputClass} value={f.headcount}
              onChange={(e) => set("headcount", Math.max(1, Math.min(50, Number(e.target.value) || 1)))} />
          </Field>
          <Field label="Hình thức làm việc">
            <input className={inputClass} value={f.employment_type ?? ""} onChange={(e) => set("employment_type", e.target.value)} />
          </Field>
          <Field label="Địa điểm">
            <input className={inputClass} value={f.location ?? ""} onChange={(e) => set("location", e.target.value)} />
          </Field>
          <Field label="Lý do tuyển" hint="VD: thay thế nhân sự nghỉ việc, mở rộng dự án.">
            <input className={inputClass} value={f.reason ?? ""} onChange={(e) => set("reason", e.target.value)} />
          </Field>
          <Field label="Ngôn ngữ JD">
            <select className={inputClass} value={f.language} onChange={(e) => set("language", e.target.value as "vi" | "en")}>
              <option value="vi">Tiếng Việt</option>
              <option value="en">Tiếng Anh</option>
            </select>
          </Field>
        </div>
      </Card>
      <Card title="Nhu cầu công việc">
        <Field label="Nhiệm vụ chính" hint="Mỗi dòng một ý. Ghi ngắn, agent sẽ viết lại cho rõ.">
          <textarea className={`${inputClass} min-h-24`} value={f.responsibilities} onChange={(e) => set("responsibilities", e.target.value)} />
        </Field>
        <Field label="Yêu cầu bắt buộc *" hint="Mỗi dòng một năng lực ứng viên phải có. Agent giữ nguyên các yêu cầu này và không tự thêm yêu cầu bắt buộc.">
          <textarea className={`${inputClass} min-h-24`} value={f.must_have} onChange={(e) => set("must_have", e.target.value)} />
        </Field>
        <Field label="Yêu cầu mong muốn / điểm cộng" hint="Mỗi dòng một ý.">
          <textarea className={`${inputClass} min-h-20`} value={f.nice_to_have ?? ""} onChange={(e) => set("nice_to_have", e.target.value)} />
        </Field>
        <Field label="Ghi chú cho HR">
          <textarea className={`${inputClass} min-h-16`} value={f.notes ?? ""} onChange={(e) => set("notes", e.target.value)} />
        </Field>
        <Hint>
          Không ghi yêu cầu về giới tính, tuổi, ngoại hình, quê quán, tình trạng hôn nhân: agent sẽ loại bỏ và cảnh báo (Bộ luật Lao động 2019,
          Điều 8). Agent không tự viết mức lương, phúc lợi; HR bổ sung khi rà soát.
        </Hint>
        <ErrorText message={error} />
        <div>
          <ConfirmButton
            disabled={!ready}
            loading={busy}
            confirmTitle="Gửi yêu cầu cho JD Agent?"
            confirmText="Agent sẽ soạn JD, tự kiểm tra, rồi phân tích JD thành rubric nháp. Mất khoảng 1 phút và 3–5 lượt gọi Gemini."
            confirmLabel="Gửi yêu cầu"
            onConfirm={submit}
          >
            {busy ? "Agent đang soạn JD và rubric…" : "Gửi yêu cầu tuyển dụng"}
          </ConfirmButton>
        </div>
      </Card>
    </VStack>
  );
}
