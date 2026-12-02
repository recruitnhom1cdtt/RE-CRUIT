export type RubricStatus = "draft" | "hr_reviewed" | "approved_locked";
export type Priority = "must_have" | "should_have" | "nice_to_have";

export const RUBRIC_STATUS_LABEL: Record<RubricStatus, string> = {
  draft: "Nháp",
  hr_reviewed: "HR đã rà soát",
  approved_locked: "Đã phê duyệt và khóa",
};

export const PRIORITY_LABEL: Record<Priority, string> = {
  must_have: "Bắt buộc (Must-have)",
  should_have: "Nên có (Should-have)",
  nice_to_have: "Điểm cộng (Nice-to-have)",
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
  personal_project: "Dự án cá nhân hoặc nhóm",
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
  /** JD requirement this criterion comes from; verified verbatim against the JD by the backend. */
  jd_source?: string | null;
  jd_source_verified?: boolean | null;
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
  /** Role title extracted by AI (falls back to the file's first line). Use this for display. */
  display_title?: string;
  source_filename: string | null;
  created_at: string;
  latest_rubric: RubricRef | null;
  archived?: boolean;
  custom_title?: string | null;
  department?: string | null;
  run_count?: number;
  cv_count?: number;
  scored_count?: number;
  top_score?: number | null;
  origin?: "upload" | "jd_agent";
  requisition?: Requisition | null;
  jd_draft?: JDDraft | null;
};

export type JobDetail = JobSummary & { raw_text: string; analysis: Record<string, unknown> | null };

export type ParseStatus = "parsed" | "needs_ocr" | "parse_failed" | "unreadable_file";
export type RunStatus = "pending" | "running" | "completed" | "failed" | "stopped";

export const PARSE_STATUS_LABEL: Record<ParseStatus, string> = {
  parsed: "Đọc thành công",
  needs_ocr: "CV dạng ảnh, cần OCR",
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
  multi_column_suspected: "Nghi ngờ bố cục nhiều cột",
  needs_review: "Cần HR kiểm tra",
  pii_redaction_uncertain: "Ẩn danh có thể chưa đầy đủ",
  injection_suspected: "Nghi ngờ có câu lệnh chèn vào CV",
  low_content: "CV rất ít nội dung",
};

export const PARSE_ERROR_LABEL: Record<string, string> = {
  empty_file: "File rỗng",
  file_too_large: "File vượt quá 10 MB",
  unsupported_or_mismatched_type: "Không phải PDF/DOCX hoặc đuôi file không khớp nội dung",
  too_many_pages: "Vượt quá 10 trang",
  encrypted_pdf: "PDF có mật khẩu",
  no_text_layer: "Không có lớp văn bản (CV dạng ảnh scan)",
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
  total_score: number | null;
  group_scores: Record<string, number> | null;
  must_have_flags: string[];
  screening_error: string | null;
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
  competency_groups?: string[];
  assessments?: Assessment[];
  score?: CandidateScore | null;
};

export type RequirementStatus = "supported" | "partial" | "missing" | "insufficient_information";

export const REQ_STATUS_LABEL: Record<RequirementStatus, string> = {
  supported: "Đáp ứng",
  partial: "Đáp ứng một phần",
  missing: "Không tìm thấy bằng chứng",
  insufficient_information: "Chưa đủ thông tin",
};

export const REQ_STATUS_BADGE: Record<RequirementStatus, "success" | "info" | "neutral" | "warning"> = {
  supported: "success",
  partial: "info",
  missing: "neutral",
  insufficient_information: "warning",
};

export const REQ_STATUS_HINT: Record<RequirementStatus, string> = {
  supported: "Có bằng chứng đã được kiểm chứng, đáp ứng tiêu chí.",
  partial: "Có bằng chứng đã được kiểm chứng, đáp ứng một phần.",
  missing: "CV không có nội dung liên quan. Không khẳng định ứng viên không có năng lực.",
  insufficient_information: "Có nội dung liên quan nhưng mơ hồ hoặc chỉ là mong muốn. Không khẳng định ứng viên không có năng lực.",
};

export type EvidenceItem = {
  quote: string;
  segment_id: string | null;
  page: number | null;
  paragraph: number | null;
  quote_exists: boolean;
  match_type: "exact" | "normalized" | "fuzzy_located" | "not_found";
  support_correct: boolean | null;
  support_reason: string | null;
  retry_count: number;
};

export type Assessment = {
  criterion_id: string;
  name: string;
  priority: Priority | null;
  competency_group: string | null;
  weight_normalized: number | null;
  status: RequirementStatus;
  contribution: number;
  attempts: number;
  downgraded: boolean;
  downgrade_reason: string | null;
  rationale: string | null;
  evidence: EvidenceItem[];
};

export type CandidateScore = {
  total_score: number;
  group_scores: Record<string, number>;
  must_have_flags: string[];
  scoring_version: string;
};

export type ComparisonCell = { criterion_id: string; status: RequirementStatus; weight_normalized: number; contribution: number };
export type ComparisonRow = {
  candidate_id: string;
  rank: number;
  total_score: number;
  must_have_flags: string[];
  gaps: string[];
  explanation: string;
  cells: ComparisonCell[];
};
export type RunResults = {
  run_id: number;
  rubric_id: number;
  competency_groups: string[];
  criteria: { criterion_id: string; name: string; priority: Priority; weight_normalized: number; competency_group: string }[];
  rows: ComparisonRow[];
  group_scores: Record<string, Record<string, number>>;
  notice: string;
};
/** Human decision on a candidate (HR / Hiring Manager). Never set by the AI. */
export type DecisionStatus = "considering" | "interview" | "not_suitable";
export type Decision = { status: DecisionStatus; note: string | null; decided_by_role: string; decided_at: string };
export const DECISION_LABEL: Record<DecisionStatus, string> = {
  considering: "Cần cân nhắc",
  interview: "Mời phỏng vấn",
  not_suitable: "Không phù hợp",
};
export const DECISION_BADGE: Record<DecisionStatus, "info" | "success" | "neutral"> = {
  considering: "info",
  interview: "success",
  not_suitable: "neutral",
};

export type InterviewQuestion = {
  id: number;
  criterion_id: string;
  question: string;
  purpose: string | null;
  look_for?: string | null;
  question_bank_ref: string | null;
  guardrail_reason: string | null;
};
export type QuestionsResponse = { questions: InterviewQuestion[]; rejected: InterviewQuestion[] };

export type AnswerSignal = { signal: string; met: boolean; quote: string | null; reason: string; verified: boolean };
export type InterviewAnswer = {
  id: number;
  target_type: "question" | "clarification";
  target_id: number;
  notes: string;
  signals: AnswerSignal[];
  follow_up: string | null;
  suggested_rating: number | null;
  human_rating: number | null;
  rated_by_role: string | null;
  evaluated_at: string | null;
};
export type AnswersResponse = { answers: InterviewAnswer[]; summary: { rated: number; average: number | null } };
export type ClarificationQuote = { quote: string; segment_id: string | null; page: number | null; match_type: string };
export type Clarification = {
  id: number;
  issue_type: "timeline" | "unsupported_claim" | "vague_result" | "role_unclear" | "inconsistency";
  description: string;
  quotes: ClarificationQuote[];
  question: string;
  look_for: string | null;
  signals: string[];
  guardrail_reason: string | null;
};
export type ClarificationsResponse = { generated: boolean; items: Clarification[]; rejected: Clarification[] };
export const ISSUE_LABEL: Record<Clarification["issue_type"], string> = {
  timeline: "Mốc thời gian",
  unsupported_claim: "Tự nhận chưa có ví dụ",
  vague_result: "Kết quả chưa rõ",
  role_unclear: "Vai trò chưa rõ",
  inconsistency: "Chưa nhất quán",
};

// ---------------------------------------------------------------- agentic layer
export type Requisition = {
  title: string;
  department?: string | null;
  level: "intern" | "fresher" | "junior" | "middle" | "senior" | "lead";
  headcount: number;
  employment_type?: string | null;
  location?: string | null;
  reason?: string | null;
  responsibilities: string;
  must_have: string;
  nice_to_have?: string | null;
  notes?: string | null;
  language: "vi" | "en";
};

export const LEVEL_LABEL: Record<Requisition["level"], string> = {
  intern: "Thực tập sinh",
  fresher: "Fresher",
  junior: "Junior",
  middle: "Middle",
  senior: "Senior",
  lead: "Trưởng nhóm",
};

export type JDDraftNote = { type: string; text: string };
export type JDDraft = {
  rounds: number;
  notes: JDDraftNote[];
  requirements: { text: string; priority: "must_have" | "should_have" | "nice_to_have"; from_request: boolean }[];
  open_questions: string[];
};

export type AgentAction = {
  id: number;
  actor: string;
  is_agent: boolean;
  action: string;
  job_id: number | null;
  entity_type: string | null;
  entity_id: string | null;
  summary: string;
  created_at: string;
};

export type WorkTask = { kind: string; priority: number; job_id: number | null; href: string; title: string; detail: string };

export type PipelineRow = {
  job_id: number;
  title: string;
  origin: string;
  stage: string;
  rubric_status: RubricStatus;
  headcount: number | null;
  cv_count: number;
  scored: number;
  interview: number;
  considering: number;
  not_suitable: number;
};

export type InboxStatus = "processing" | "screened" | "needs_review" | "talent_pool" | "duplicate" | "failed" | "dismissed";
export type RouteMatch = {
  job_id: number;
  rubric_id: number;
  title: string;
  fit: "good" | "partial";
  reason: string;
  quotes: { quote: string; segment_id: string | null }[];
};
export type InboxItem = {
  id: number;
  batch_id: string;
  original_filename: string | null;
  status: InboxStatus;
  status_label: string;
  reason: string | null;
  autonomy: "auto" | "suggest";
  injection_suspected: boolean;
  summary: string | null;
  matches: RouteMatch[];
  notes: string[];
  ranking: { job_id: number; rubric_id: number; title: string; similarity: number }[];
  similarity_method: string | null;
  suggested: { job_id: number; title: string }[];
  run_ids: number[];
  created_at: string;
};
