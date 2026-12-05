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
  brief: "",
  hiring_manager: "",
  level: null,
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
  const ready = f.title.trim().length >= 2 && (f.brief ?? "").trim().length >= 10 && !srProblem;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const body = Object.fromEntries(Object.entries(f).map(([k, v]) => [k, typeof v === "string" && v.trim() === "" ? null : v]));
      const out = await api<{ job_id: number; rubric_id: number | null; analysis_error: string | null }>("/api/requisitions", role, {
        method: "POST",
        body: JSON.stringify({ ...body, responsibilities: f.responsibilities, must_have: f.must_have }),
      });
      router.push(`/jobs/${out.job_id}#tong-quan`);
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
        back={{ href: "/jobs", label: "Nhu cầu tuyển dụng" }}
        title="Tạo nhu cầu tuyển dụng"
        subtitle="Bước 1: nhập thông tin cốt lõi. Bước 2: agent soạn JD và rubric nháp (tách riêng). Bước 3: HR rà soát, sửa. Bước 4: gửi Hiring Manager phê duyệt."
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
      <Card title="Thông tin tuyển dụng">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Tên vị trí *">
            <input className={inputClass} value={f.title} onChange={(e) => set("title", e.target.value)} placeholder="VD: Thực tập sinh Business Analyst" />
          </Field>
          <Field label="Phòng ban">
            <input className={inputClass} value={f.department ?? ""} onChange={(e) => set("department", e.target.value)} />
          </Field>
          <Field label="Số lượng cần tuyển *">
            <input type="number" min={1} max={50} className={inputClass} value={f.headcount}
              onChange={(e) => set("headcount", Math.max(1, Math.min(50, Number(e.target.value) || 1)))} />
          </Field>
          <Field label="Địa điểm làm việc">
            <input className={inputClass} value={f.location ?? ""} onChange={(e) => set("location", e.target.value)} placeholder="VD: Hà Nội" />
          </Field>
          <Field label="Hình thức làm việc">
            <select className={inputClass} value={f.employment_type ?? ""} onChange={(e) => set("employment_type", e.target.value)}>
              {["Toàn thời gian", "Bán thời gian", "Thực tập", "Hợp đồng / thời vụ", "Từ xa"].map((v) => (
                <option key={v} value={v}>{v}</option>
              ))}
            </select>
          </Field>
          <Field label="Người phụ trách / Hiring Manager" hint="Chỉ dùng nội bộ, không đưa vào JD.">
            <input className={inputClass} value={f.hiring_manager ?? ""} onChange={(e) => set("hiring_manager", e.target.value)} />
          </Field>
          <Field label="Thời hạn tuyển dụng" hint="Nếu đã xác định. VD: 31/12/2026">
            <input className={inputClass} value={f.application_deadline ?? ""} onChange={(e) => set("application_deadline", e.target.value)} />
          </Field>
        </div>
        <Field label="Mô tả ngắn nhu cầu tuyển dụng *" hint="Vài câu: cần người làm gì, vì sao cần, yêu cầu chính nếu đã biết. Agent soạn JD đầy đủ từ đây.">
          <textarea className={`${inputClass} min-h-24`} value={f.brief ?? ""} onChange={(e) => set("brief", e.target.value)}
            placeholder="VD: Cần 1 kế toán tổng hợp cho chi nhánh Hà Nội, thay người nghỉ việc. Làm sổ sách, báo cáo thuế hằng tháng; cần biết MISA." />
        </Field>
      </Card>

      <details className="rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
        <summary className="cursor-pointer font-semibold text-navy">Thông tin bổ sung (không bắt buộc)</summary>
        <div className="mt-4 space-y-4">
          <Hint>Chỉ điền khi đã có. Yêu cầu bắt buộc HR ghi ở đây được agent giữ nguyên; agent không tự thêm yêu cầu bắt buộc, lương hay phúc lợi.</Hint>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Cấp bậc">
              <select className={inputClass} value={f.level ?? ""} onChange={(e) => set("level", (e.target.value || null) as Requisition["level"])}>
                <option value="">Để agent đề xuất theo mô tả</option>
                {Object.entries(LEVEL_LABEL).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </Field>
            <Field label="Ngôn ngữ JD">
              <select className={inputClass} value={f.language} onChange={(e) => set("language", e.target.value as "vi" | "en")}>
                <option value="vi">Tiếng Việt</option>
                <option value="en">Tiếng Anh</option>
              </select>
            </Field>
          </div>
          <Field label="Yêu cầu bắt buộc (kinh nghiệm, học vấn, kỹ năng cần có)" hint="Mỗi dòng một yêu cầu.">
            <textarea className={`${inputClass} min-h-20`} value={f.must_have} onChange={(e) => set("must_have", e.target.value)} />
          </Field>
          <Field label="Kỹ năng, kinh nghiệm ưu tiên" hint="Mỗi dòng một ý.">
            <textarea className={`${inputClass} min-h-16`} value={f.nice_to_have ?? ""} onChange={(e) => set("nice_to_have", e.target.value)} />
          </Field>
          <Field label="Nhiệm vụ chính (nếu đã biết)" hint="Mỗi dòng một ý. Để trống thì agent đề xuất, HR rà lại.">
            <textarea className={`${inputClass} min-h-16`} value={f.responsibilities} onChange={(e) => set("responsibilities", e.target.value)} />
          </Field>
          <Field label="Mức lương và chế độ đãi ngộ" hint="Để trống thì JD ghi “HR bổ sung”.">
            <textarea className={`${inputClass} min-h-16`} value={f.salary_benefits ?? ""} onChange={(e) => set("salary_benefits", e.target.value)} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Hồ sơ cần nộp" hint="VD: CV, bảng điểm, portfolio">
              <input className={inputClass} value={f.application_documents ?? ""} onChange={(e) => set("application_documents", e.target.value)} />
            </Field>
            <Field label="Hướng dẫn ứng tuyển" hint="Nộp ở đâu, liên hệ ai.">
              <input className={inputClass} value={f.application_guide ?? ""} onChange={(e) => set("application_guide", e.target.value)} />
            </Field>
          </div>
          <div className="space-y-2">
            <p className="text-sm font-medium">Yêu cầu đặc thù có căn cứ công việc</p>
            <Hint>{POLICY_TEXT}</Hint>
            <SpecialRequirementsEditor value={f.special_requirements ?? []} onChange={(v) => set("special_requirements", v)} />
          </div>
          <Field label="Ghi chú riêng của doanh nghiệp">
            <textarea className={`${inputClass} min-h-16`} value={f.notes ?? ""} onChange={(e) => set("notes", e.target.value)} />
          </Field>
        </div>
      </details>

      <Card>
        {srProblem ? <p className="text-sm text-amber-700">{srProblem}</p> : null}
        <ErrorText message={error} />
        <div className="flex flex-wrap items-center gap-3">
          <ConfirmButton
            disabled={!ready}
            loading={busy}
            confirmTitle="Để agent soạn JD và rubric?"
            confirmText="Agent soạn JD (đánh dấu rõ nội dung đề xuất và phần HR cần bổ sung), tự kiểm tra, rồi đề xuất rubric nháp riêng. Mất khoảng 1 phút và 3–5 lượt gọi Gemini. Sau đó HR rà soát, sửa và gửi Hiring Manager phê duyệt."
            confirmLabel="Soạn JD và rubric"
            onConfirm={submit}
          >
            {busy ? "Agent đang soạn JD và rubric…" : "Để agent soạn JD và rubric"}
          </ConfirmButton>
          {!ready ? <span className="text-xs text-muted">Cần tên vị trí và mô tả ngắn nhu cầu.</span> : null}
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
      router.push(`/jobs/${job.id}#tong-quan`);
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
