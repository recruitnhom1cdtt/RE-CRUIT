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

export type JobStatus = "draft" | "pending_approval" | "open" | "paused" | "closed" | "cancelled";

export const JOB_STATUS_LABEL: Record<JobStatus, string> = {
  draft: "Nháp",
  pending_approval: "Chờ phê duyệt",
  open: "Đang mở",
  paused: "Tạm dừng",
  closed: "Đã đóng",
  cancelled: "Đã hủy",
};

export type RubricBrief = { id: number; version: number; status: RubricStatus; jd_version_id: number | null };

export type Position = JobSummary & {
  status: JobStatus;
  status_label: string;
  opened_at: string | null;
  locked_rubric: RubricBrief | null;
  jd_version: number | null;
  rubric_outdated: boolean;
  review_comment: string | null;
  counts: { matches: number; evaluated: number; needs_hr_review: number; stale: number; in_progress: number; contacted: number; not_matched?: number };
};

export type ChatMessage = { role: "agent" | "hr" | "hiring_manager"; text: string; at: string; jd_version: number | null; questions: string[] };

export type JobDetail = Position & {
  raw_text: string;
  analysis: Record<string, unknown> | null;
  conversation: ChatMessage[];
  jd_versions: { id: number; version: number; source: string; source_label: string; note: string | null; created_by: string; created_at: string; text: string }[];
  rubrics: { id: number; version: number; status: RubricStatus; created_at: string; approved_at: string | null; jd_version: number | null }[];
  special_requirements?: SpecialRequirement[];
};

// ---------------------------------------------------------------- Candidate Pool
export const CONTACT_LABEL: Record<string, string> = {
  not_contacted: "Chưa liên hệ",
  approved_to_contact: "Được duyệt để liên hệ",
  contacted: "Đã liên hệ",
  interested: "Quan tâm",
  not_interested: "Không quan tâm",
  no_response: "Không phản hồi",
};

export type PoolCandidateSummary = {
  id: number;
  code: string;
  status: string;
  status_label: string;
  full_name: string | null;
  email: string | null;
  phone: string | null;
  restricted_at: string | null;
  restricted_reason: string | null;
  cv_status: string | null;
  cv_status_label: string | null;
  skills: string[];
  match_count: number;
  contact: { status: string; at: string } | null;
  created_at: string;
  updated_at: string;
};

export type Evaluation = {
  id: string;
  run_id: number;
  stale: boolean;
  total_score: number | null;
  must_have_missing: string[];
  feedback: { agree: boolean; reason: string | null } | null;
  error: string | null;
};

export type Match = {
  id: number;
  pool_candidate_id: number;
  candidate_code: string;
  candidate_name: string | null;
  job_id: number;
  job_title: string | null;
  job_status: JobStatus | null;
  status: string;
  status_label: string;
  origin: string;
  origin_label: string;
  fit: "good" | "partial" | "none" | null;
  fit_label: string | null;
  similarity: number | null;
  reason: string | null;
  quotes: { quote: string; segment_id: string }[];
  cv_version: number | null;
  rubric_version: number | null;
  rubric_id: number | null;
  run_id: number | null;
  evaluation: Evaluation | null;
  error: string | null;
  contact: { status: string; at: string } | null;
  updated_at: string;
  special_check?: SpecialCheck | null;
  selection_source?: string | null;
  selection_label?: string | null;
  selected_by?: string | null;
  selected_at?: string | null;
  matching_status?: string;
  matching_status_label?: string;
  evaluation_status?: string;
  evaluation_status_label?: string;
};

export type Contact = {
  id: number | null;
  pool_candidate_id: number;
  candidate_code: string;
  candidate_name?: string | null;
  job_id: number | null;
  job_title: string | null;
  status: string;
  status_label: string;
  channel: string | null;
  summary: string | null;
  role: string | null;
  contacted_at: string | null;
  created_at: string;
  evaluation_href?: string | null;
};

export type FeedbackCategory = "cv_missing_data" | "parsing_error" | "wrong_evidence" | "rubric_unsuitable" | "unreasonable_assessment" | "other";
export const FEEDBACK_CATEGORY_LABEL: Record<FeedbackCategory, string> = {
  cv_missing_data: "CV thiếu dữ liệu",
  parsing_error: "Đọc CV sai",
  wrong_evidence: "Bằng chứng sai",
  rubric_unsuitable: "Rubric chưa phù hợp",
  unreasonable_assessment: "Đánh giá chưa hợp lý",
  other: "Lý do khác",
};
export type HRFeedback = {
  id: number;
  evaluation_id: string;
  agree: boolean;
  reason: string | null;
  reason_category: FeedbackCategory | null;
  reason_category_label: string | null;
  cv_version?: number | null;
  rubric_version?: number | null;
  role: string;
  created_at: string;
};
export type ProfileConflicts = { skills?: string[]; experience?: string[]; education?: string[]; reviewed_by?: string | null; reviewed_at?: string | null };
export type ProfileVersion = { id: number; version: number; source_version_id: number | null; structured: Record<string, unknown>; created_by: string; note: string | null; conflicts: ProfileConflicts | null; created_at: string };
export type Paged<T> = { items: T[]; total: number; page: number; page_size: number };

export type IdentityMatch = {
  id: number;
  status: "pending" | "merged" | "rejected";
  signals: string[];
  new: { id: number; code: string; full_name: string | null };
  existing: { id: number; code: string; full_name: string | null };
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
};

export type PoolCandidateDetail = PoolCandidateSummary & {
  cv_versions: { id: number; version: number; status: string; status_label: string; original_filename: string | null; source: string | null; file_type: string; uploaded_by: string | null; injection_suspected: boolean; parse_warnings: string[]; error: string | null; created_at: string }[];
  profile_versions: ProfileVersion[];
  history: AgentAction[];
  identity_matches: IdentityMatch[];
  matches: Match[];
  contacts: Contact[];
  feedback: HRFeedback[];
};

export type WorkflowEventRow = {
  id: number;
  type: string;
  label: string;
  entity_type: string;
  entity_id: string;
  status: "pending" | "running" | "done" | "failed" | "skipped";
  attempts: number;
  error: string | null;
  result: Record<string, unknown>;
  created_at: string;
  finished_at: string | null;
};

export type AgentRunRow = {
  id: number;
  event_id: number | null;
  agent: string;
  agent_label: string;
  status: "running" | "succeeded" | "failed";
  input_ref: string;
  output_summary: string | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
  duration_ms: number | null;
};

export type DashTask = { kind: string; who: "hr" | "hiring_manager"; title: string; text: string; href: string; count: number };

export type Dashboard = {
  jobs: { by_status: Partial<Record<JobStatus, number>> };
  pool: { total: number; by_status: Record<string, number>; cv_by_status: Record<string, number>; evaluations: number };
  matches: { by_status: Record<string, number> };
  events: { by_status: Record<string, number> };
  feedback: {
    total: number;
    agree: number;
    disagree: number;
    by_category: { category: string; label: string; count: number }[];
    weeks: { week: string; agree: number; disagree: number }[];
  };
  recent_agent_runs: AgentRunRow[];
  tasks: DashTask[];
};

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

export type EvaluationContext = {
  match_id: number;
  match_status: string;
  stale: boolean;
  pool_candidate_id: number;
  candidate_code: string;
  candidate_status: string;
  job_id: number;
  job_title: string | null;
  job_status: JobStatus | null;
  rubric_version: number;
  cv_version: number | null;
  contact_status: string | null;
  special_check?: SpecialCheck | null;
};

export type CandidateDetail = {
  /** Candidate x position this evaluation belongs to; null for legacy batch runs. */
  context?: EvaluationContext | null;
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
  brief?: string | null;
  hiring_manager?: string | null;
  level: "intern" | "fresher" | "junior" | "middle" | "senior" | "lead" | null;
  headcount: number;
  employment_type?: string | null;
  location?: string | null;
  reason?: string | null;
  responsibilities: string;
  must_have: string;
  nice_to_have?: string | null;
  summary?: string | null;
  salary_benefits?: string | null;
  application_deadline?: string | null;
  application_documents?: string | null;
  application_guide?: string | null;
  special_requirements?: SpecialRequirementInput[];
  notes?: string | null;
  language: "vi" | "en";
};

/** Personal attributes. By default nothing uses them; HR may declare special requirements on a position, which
 * then filter CVs (checked by Python, apart from the rubric score). */
export const PROTECTED_ATTRIBUTE_LABEL = {
  gender: "Giới tính",
  age: "Độ tuổi",
  height: "Chiều cao",
  appearance: "Ngoại hình",
  hometown: "Quê quán",
  marital_status: "Tình trạng hôn nhân",
} as const;
export type ProtectedAttribute = keyof typeof PROTECTED_ATTRIBUTE_LABEL;
export type SpecialRequirementInput = {
  attribute: ProtectedAttribute;
  value?: string | null;
  min_value?: number | null;
  max_value?: number | null;
  note?: string | null;
};
export type SpecialRequirement = SpecialRequirementInput & { attribute_label: string; text: string };
export type SpecialCheck = {
  result: "pass" | "fail" | "unknown" | "review";
  result_label: string;
  filtered?: boolean;
  items: { attribute: ProtectedAttribute; requirement: string; value_found: string | null; result: "pass" | "fail" | "unknown" | "review"; result_label: string }[];
};

export const LEVEL_LABEL: Record<NonNullable<Requisition["level"]>, string> = {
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
