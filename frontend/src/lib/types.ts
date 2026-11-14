export type RubricStatus = "draft" | "hr_reviewed" | "approved_locked";
export type Priority = "must_have" | "should_have" | "nice_to_have";

export const RUBRIC_STATUS_LABEL: Record<RubricStatus, string> = {
  draft: "Nháp",
  hr_reviewed: "HR đã rà soát",
  approved_locked: "Đã phê duyệt & khóa",
};

export const PRIORITY_LABEL: Record<Priority, string> = {
  must_have: "Must-have",
  should_have: "Should-have",
  nice_to_have: "Nice-to-have",
};

export const EVIDENCE_TYPES = [
  "work",
  "internship",
  "course_project",
  "personal_project",
  "competition",
  "extracurricular",
  "certification",
  "skill_list",
  "other",
] as const;
export type EvidenceType = (typeof EVIDENCE_TYPES)[number];

export const EVIDENCE_LABEL: Record<EvidenceType, string> = {
  work: "Công việc",
  internship: "Thực tập",
  course_project: "Đồ án môn học",
  personal_project: "Dự án cá nhân/nhóm",
  competition: "Cuộc thi",
  extracurricular: "Ngoại khóa",
  certification: "Chứng chỉ",
  skill_list: "Danh sách kỹ năng",
  other: "Khác",
};

export type Criterion = {
  criterion_id: string;
  name: string;
  description: string;
  priority: Priority;
  weight_raw: number;
  weight_normalized: number | null;
  competency_group: string;
  level_descriptors: { supported: string; partial: string };
  accepted_evidence_types: EvidenceType[];
};

export type Rubric = {
  id: number;
  job_id: number;
  version: number;
  status: RubricStatus;
  parent_rubric_id: number | null;
  competency_groups: string[];
  criteria: Criterion[];
  excluded_requirements: { requirement: string; reason: string }[];
  rationale: string | null;
  hr_reviewed_by_role: string | null;
  hr_reviewed_at: string | null;
  approved_by_role: string | null;
  approved_at: string | null;
  created_at: string;
};

export type RubricRef = { id: number; version: number; status: RubricStatus; created_at?: string };

export type JobSummary = {
  id: number;
  title: string;
  source_filename: string | null;
  created_at: string;
  latest_rubric: RubricRef | null;
};

export type JobDetail = JobSummary & { raw_text: string; analysis: Record<string, unknown> | null };

export type ParseStatus = "parsed" | "needs_ocr" | "parse_failed" | "unreadable_file";
export type RunStatus = "pending" | "running" | "completed" | "failed" | "stopped";

export const PARSE_STATUS_LABEL: Record<ParseStatus, string> = {
  parsed: "Đọc thành công",
  needs_ocr: "CV dạng ảnh – cần OCR",
  parse_failed: "Lỗi đọc file",
  unreadable_file: "File không hợp lệ",
};

export const RUN_STATUS_LABEL: Record<RunStatus, string> = {
  pending: "Đang chờ",
  running: "Đang xử lý",
  completed: "Hoàn tất",
  failed: "Lỗi",
  stopped: "Đã dừng",
};

export const WARNING_LABEL: Record<string, string> = {
  multi_column_suspected: "Nghi bố cục nhiều cột",
  needs_review: "Cần HR kiểm tra",
  pii_redaction_uncertain: "Ẩn danh có thể chưa đầy đủ",
  injection_suspected: "Nghi chứa chỉ dẫn giả mạo",
};

export const PARSE_ERROR_LABEL: Record<string, string> = {
  empty_file: "File rỗng",
  file_too_large: "File vượt quá 10 MB",
  unsupported_or_mismatched_type: "Không phải PDF/DOCX hoặc đuôi file không khớp nội dung",
  too_many_pages: "Vượt quá 10 trang",
  encrypted_pdf: "PDF có mật khẩu",
  no_text_layer: "Không có lớp văn bản (CV scan)",
  no_pages: "PDF hỏng cấu trúc",
  pdf_open_failed: "Không mở được PDF",
  docx_open_failed: "Không mở được DOCX",
};

export type RunCandidate = {
  candidate_id: string;
  file_type: string;
  page_count: number | null;
  parse_status: ParseStatus;
  parse_warnings: string[];
  parse_error: string | null;
  structured_summary: { experience: number; skills: number } | null;
};

export type Run = {
  id: number;
  job_id: number;
  rubric_id: number;
  status: RunStatus;
  model_name: string | null;
  error_message: string | null;
  created_at: string;
  finished_at: string | null;
  candidates: RunCandidate[];
};

export type RunRef = { id: number; job_id: number; rubric_id: number; status: RunStatus; created_at: string };

export type Identity = { candidate_id: string; original_filename: string | null; full_name: string | null; email: string | null; phone: string | null };

export type CVSegment = { segment_id: string; page: number | null; paragraph: number | null; text: string };

export type CandidateDetail = {
  candidate_id: string;
  parse_status: ParseStatus;
  parse_warnings: string[];
  page_count: number | null;
  segments: CVSegment[];
  structured: {
    education: { degree_or_major: string | null; period: string | null; details: string[] }[];
    experience: { title: string; kind: string; period: string | null; bullets: string[]; segment_ids: string[] }[];
    skills: string[];
    certifications: string[];
    languages: string[];
  } | null;
  injection_suspected: boolean;
};
