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
