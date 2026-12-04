"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { Stepper } from "@/components/Flow";
import { POLICY_TEXT, SpecialRequirementsEditor, specialRequirementsProblem } from "@/components/SpecialRequirements";
import { Button, Card, ConfirmButton, ErrorText, Hint, PageHeader, fileInputClass, inputClass } from "@/components/ui";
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
  summary: "",
  salary_benefits: "",
  application_deadline: "",
  application_documents: "",
  application_guide: "",
  special_requirements: [],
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
  const [mode, setMode] = useState<"agent" | "upload">("agent");
  const set = <K extends keyof Requisition>(k: K, v: Requisition[K]) => setF((x) => ({ ...x, [k]: v }));
  const srProblem = specialRequirementsProblem(f.special_requirements ?? []);
  const ready = f.title.trim().length >= 2 && f.must_have.trim().length >= 2 && !srProblem;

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
        title="Tạo nhu cầu tuyển dụng"
        subtitle="Vị trí được tạo ở trạng thái Nháp. HR rà soát JD và tiêu chí, rồi gửi Hiring Manager phê duyệt."
      />
      <Stepper stage="jd" />
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Cách tạo JD">
        {(
          [
            ["agent", "Nhập nhu cầu, agent soạn JD"],
            ["upload", "Đã có file JD"],
          ] as const
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={mode === k}
            onClick={() => setMode(k)}
            className={`rounded-full px-4 py-1.5 text-sm font-semibold ring-1 ${mode === k ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border hover:text-navy"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {mode === "upload" ? <UploadJD /> : null}
      {mode === "agent" ? (
      <>
      <Card title="1. Thông tin vị trí">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Tên vị trí *">
            <input className={inputClass} value={f.title} onChange={(e) => set("title", e.target.value)} placeholder="VD: Thực tập sinh Business Analyst" />
          </Field>
          <Field label="Phòng ban">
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
      <Card title="2. Tổng quan công việc">
        <Field label="Mục đích và vai trò của vị trí" hint="Vị trí này sinh ra để làm gì, đóng góp gì cho nhóm. Để trống thì agent tự viết, HR rà lại.">
          <textarea className={`${inputClass} min-h-16`} value={f.summary ?? ""} onChange={(e) => set("summary", e.target.value)} />
        </Field>
      </Card>
      <Card title="3. Trách nhiệm chính">
        <Field label="Nhiệm vụ và công việc cần thực hiện" hint="Mỗi dòng một ý. Ghi ngắn, agent sẽ viết lại cho rõ.">
          <textarea className={`${inputClass} min-h-24`} value={f.responsibilities} onChange={(e) => set("responsibilities", e.target.value)} />
        </Field>
      </Card>
      <Card title="4. Yêu cầu bắt buộc">
        <Field label="Trình độ, kinh nghiệm, kiến thức, kỹ năng cần có *" hint="Mỗi dòng một yêu cầu. Agent giữ nguyên các yêu cầu này và không tự thêm yêu cầu bắt buộc.">
          <textarea className={`${inputClass} min-h-24`} value={f.must_have} onChange={(e) => set("must_have", e.target.value)} />
        </Field>
      </Card>
      <Card title="5. Yêu cầu ưu tiên">
        <Field label="Năng lực, kinh nghiệm là lợi thế" hint="Mỗi dòng một ý.">
          <textarea className={`${inputClass} min-h-20`} value={f.nice_to_have ?? ""} onChange={(e) => set("nice_to_have", e.target.value)} />
        </Field>
      </Card>
      <Card title="6. Lương và phúc lợi">
        <Field label="Mức lương, thưởng, chế độ đãi ngộ" hint="Mỗi dòng một ý. Agent không tự viết mục này; để trống thì JD ghi “HR bổ sung”.">
          <textarea className={`${inputClass} min-h-20`} value={f.salary_benefits ?? ""} onChange={(e) => set("salary_benefits", e.target.value)} />
        </Field>
      </Card>
      <Card title="7. Thông tin ứng tuyển">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Hạn ứng tuyển" hint="VD: 31/12/2026">
            <input className={inputClass} value={f.application_deadline ?? ""} onChange={(e) => set("application_deadline", e.target.value)} />
          </Field>
          <Field label="Hồ sơ cần nộp" hint="VD: CV, bảng điểm, portfolio">
            <input className={inputClass} value={f.application_documents ?? ""} onChange={(e) => set("application_documents", e.target.value)} />
          </Field>
        </div>
        <Field label="Hướng dẫn ứng tuyển" hint="Nộp ở đâu, tiêu đề email, liên hệ ai.">
          <textarea className={`${inputClass} min-h-16`} value={f.application_guide ?? ""} onChange={(e) => set("application_guide", e.target.value)} />
        </Field>
      </Card>
      <Card title="Yêu cầu đặc thù (không bắt buộc)">
        <Hint>
          {POLICY_TEXT} Yêu cầu đặc thù không được ghi vào JD và không thành tiêu chí rubric. Nếu viết các yêu cầu này vào những mục trên, agent sẽ loại
          bỏ và cảnh báo (Bộ luật Lao động 2019, Điều 8).
        </Hint>
        <SpecialRequirementsEditor value={f.special_requirements ?? []} onChange={(v) => set("special_requirements", v)} />
      </Card>
      <Card>
        <Field label="Ghi chú cho HR">
          <textarea className={`${inputClass} min-h-16`} value={f.notes ?? ""} onChange={(e) => set("notes", e.target.value)} />
        </Field>
        {srProblem ? <p className="text-sm text-amber-700">{srProblem}</p> : null}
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
      </>
      ) : null}
    </VStack>
  );
}

/** Alternative entry: HR already has a JD file. Creates the position (Nháp, JD v1); the rubric is proposed next. */
function UploadJD() {
  const { role } = useRole();
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cvWarning, setCvWarning] = useState<string | null>(null);

  const upload = async (force = false) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    setCvWarning(null);
    const form = new FormData();
    form.append("file", file);
    if (force) form.append("force", "true");
    try {
      const job = await api<{ id: number }>("/api/jobs", role, { method: "POST", body: form });
      router.push(`/jobs/${job.id}#jd`);
    } catch (e) {
      const err = e as ApiError;
      if (err.code === "looks_like_cv") setCvWarning(err.message);
      else setError(err.message);
      setBusy(false);
    }
  };

  return (
    <Card title="Tải file JD có sẵn">
      <Hint>PDF hoặc DOCX, tối đa 10 MB. Sau khi tải, bấm “Đề xuất rubric từ JD” để agent đề xuất tiêu chí.</Hint>
      <div className="flex flex-wrap items-center gap-3">
        <input
          type="file"
          accept=".pdf,.docx"
          aria-label="Chọn file JD"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setCvWarning(null);
          }}
          className={fileInputClass}
        />
        <Button onClick={() => upload()} disabled={!file} loading={busy}>
          Tải lên và mở JD
        </Button>
      </div>
      {cvWarning ? (
        <div className="space-y-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <p>
            <b>Có thể bạn đang tải nhầm CV.</b> {cvWarning}
          </p>
          <Button size="sm" variant="secondary" onClick={() => upload(true)} loading={busy}>
            Đây đúng là JD, vẫn tải lên
          </Button>
        </div>
      ) : null}
      <ErrorText message={error} />
    </Card>
  );
}
