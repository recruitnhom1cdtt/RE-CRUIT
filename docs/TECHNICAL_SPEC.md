# TECHNICAL SPECIFICATION

## RE:CRUIT — AI Agent sàng lọc CV dựa trên bằng chứng (MVP)

> **Phiên bản:** 1.3 (20/11/2026, bản hoàn thiện; v1.2 ngày 19/11, v1.1 ngày 15/11/2026)\
> **Trạng thái:** Khớp với mã nguồn trên nhánh `main`\
> **Bản trước:** [docs/history/TECHNICAL_SPEC_v1.0.md](history/TECHNICAL_SPEC_v1.0.md) (giữ nguyên, không sửa)\
> **Thứ tự ưu tiên khi tài liệu mâu thuẫn** (PROJECT_CONTEXT §0): Context §7 → Proposal → Tracker → Spec.

------------------------------------------------------------------------

## 0. Lịch sử thay đổi

v1.1 cập nhật Spec cho khớp Proposal, PROJECT_CONTEXT và Tracker, theo quyết định **CXN-5** (IMPLEMENTATION_PLAN §11, §14). Bản cập nhật không mở rộng phạm vi MVP.

| Mã | Mục v1.0 | v1.0 | v1.1 | Căn cứ |
|---|---|---|---|---|
| M1 | §2, §3 | React + TypeScript | **Next.js 15** (App Router) + TypeScript + Tailwind + Recharts | Proposal §6, Context §7.10 |
| M2 | §1.3, §8, §10.2 | Đăng nhập, mật khẩu, RBAC production | **Không có đăng nhập.** Chọn vai trò trên UI, gửi qua header `X-Role`; backend kiểm tra cho các thao tác nhạy cảm | Context §3, §5.2 |
| M3 | §1.3, §4, §6 | Vai trò Interviewer, bảng `interviews`, lịch phỏng vấn | Bỏ | Proposal §3, §9 |
| M4 | §1.2, §4, §8 | Tạo/quản lý Job Requisition | Chỉ **tải JD** đã thống nhất | Proposal §3 |
| M5 | §5.3, §10.1 | `meets`/`partial`/`insufficient_evidence`, điểm 85/60 | **Đúng 4 trạng thái** `supported`/`partial`/`missing`/`insufficient_information`; đóng góp 100/50/0/0 | Context §7.1–7.2 |
| M6 | §5.2–5.3 | LLM tổng hợp `overall_score` | **Chỉ Python** tính điểm (`calculate_score`) | Context §7.2 |
| M7 | §4.1 | PII chung bảng `candidates` | `candidates` không chứa PII; `candidate_identities` riêng, chỉ HR | Context §7.6 |
| M8 | §4, §5 | Không có rubric | `rubrics` + `rubric_criteria`, vòng đời `draft → hr_reviewed → approved_locked`, có phiên bản, bất biến khi khóa | Context §7.9 |
| M9 | §5.1 | Workflow theo từng application | **Một** LangGraph cho 4 Agent, HITL trước sàng lọc, vòng kiểm chứng ≤ N | Proposal §6 |
| M10 | §6.2 | Trạng thái application/phỏng vấn | 4 trạng thái đọc CV: `parsed`/`needs_ocr`/`parse_failed`/`unreadable_file`; `needs_review` là **cờ** | Context §6 |
| M11 | §7.1 | RAG mọi tài liệu, chunking | **Chỉ 3 nguồn** có cấu trúc; CV không bao giờ được index | Context §7.5 |
| M12 | §3 | PyMuPDF/pdfplumber | PyMuPDF + python-docx | Proposal, Context |
| M13 | §3, §12 | `LLM_PROVIDER/LLM_MODEL/LLM_API_KEY` | Chỉ Gemini; `GEMINI_API_KEY`, `GEMINI_MODEL` | Context §8 |
| M14 | §4.1, §6.3 | Audit log mọi thao tác | `audit_events` tối giản: rubric và truy cập PII | Context §3 |
| M15 | §1.2, §4.1, §8 | HM ghi quyết định shortlist trong hệ thống | Ban đầu không xây (CXN-10). **Cập nhật 19/11/2026:** thêm bảng `candidate_decisions` để HR/HM tự ghi quyết định (Cần cân nhắc / Mời phỏng vấn / Không phù hợp); AI không bao giờ ghi hay đề xuất quyết định | Proposal, Tracker |
| M16 | §11 | Repo `recruitment-ai-agent/`, Spec trong `docs/` | Giữ cấu trúc hiện tại (§11) | — |
| M17 | §10.2 | HTTPS, sao lưu, chính sách xóa CV | Sao lưu và chính sách **tự động** xóa theo thời hạn vẫn ngoài phạm vi. **Cập nhật 19/11/2026:** HR xóa thủ công được từng CV hoặc cả vị trí (M19); bản web chạy HTTPS (Vercel/Render) | Context §5.2 |
| M18 | §5.6 | Câu hỏi chỉ cho tiêu chí chưa đủ bằng chứng | **v1.2:** mỗi ứng viên tối thiểu 4 câu. Tiêu chí thiếu bằng chứng được ưu tiên ("Xác minh", tối đa 6); nếu ít hơn 4, thêm tiêu chí `supported` quan trọng nhất ("Đào sâu") để kiểm chứng điều CV nêu. Guardrail nhận danh sách tiêu chí được chọn cho từng ứng viên. Prompt `interview_questions_v3`; HR tạo lại câu hỏi cho cả lượt (`POST /api/runs/{id}/questions`) | Phản hồi người dùng 19/11 |
| M20 | §5, §9 | Không có thống kê vị trí; Radar theo từng lượt | **v1.3:** `GET /api/jobs/{id}/analytics` thống kê mọi ứng viên của một phiên bản rubric (CV chấm nhiều lần tính một lần): phân bố điểm, tỷ lệ đáp ứng từng tiêu chí, trung bình nhóm năng lực; Radar chọn tự do tối đa 3 ứng viên so với trung bình | Phản hồi người dùng 20/11 |
| M21 | §5.6, §10 | AI chỉ gợi ý câu hỏi | **v1.3:** (a) `cv_clarifications_v1`: AI rà CV đã ẩn danh tìm tối đa 5 điểm cần làm rõ; mỗi điểm phải có trích dẫn qua `check_quote_existence`, câu hỏi qua Output Guardrail. (b) `answer_evaluation_v1`: ghi chú phỏng vấn được che PII; dấu hiệu do Python tách từ `look_for`; AI nhận định từng dấu hiệu kèm trích dẫn từ ghi chú (không khớp → chưa đạt); điểm gợi ý = 1 + round(4 × đạt/tổng) do Python tính; điểm cuối do người chấm. Bảng `cv_clarifications`, `interview_answers` (migration 0011) | Phản hồi người dùng 20/11 |
| M19 | §4, §8 | Không có chức năng xóa | **v1.2:** `DELETE /api/runs/{id}/candidates/{cid}` (xóa một CV và mọi dữ liệu suy ra) và `DELETE /api/jobs/{id}` (xóa cả vị trí). Chỉ HR, có audit. Migration 0010: trigger vẫn chặn UPDATE rubric đã khóa; DELETE chỉ được phép trong giao dịch bật `recruit.purge` (chỉ dịch vụ xóa vị trí dùng) | Phản hồi người dùng 19/11; Luật 91/2025/QH15 |
| — | §5, §9 | — | Bổ sung: Evidence Validator 2 lớp, Interview Copilot + Output Guardrail, Radar Chart, PostgreSQL checkpointer, Langfuse chỉ gửi siêu dữ liệu | Proposal §6, Tracker F16–F28, F31 |

------------------------------------------------------------------------

## 1. Tổng quan

### 1.1. Mục tiêu

RE:CRUIT hỗ trợ HR sàng lọc CV theo **từng tiêu chí** của một rubric đã được phê duyệt. Mỗi kết luận phải dựa trên **trích dẫn có thật trong CV** đã qua kiểm chứng. Với những tiêu chí chưa đủ bằng chứng, hệ thống đề xuất câu hỏi phỏng vấn.

> **AI đề xuất – hệ thống kiểm chứng – con người quyết định.** Hệ thống không tự động tuyển hay loại ứng viên.

### 1.2. Phạm vi MVP

**Trong phạm vi**
- Tải JD (DOCX/PDF). Agent 1 phân tích JD và đề xuất rubric.
- HR rà soát và chỉnh sửa rubric; Hiring Manager phê duyệt và khóa.
- Tải tối đa 10 CV (PDF/DOCX) mỗi lượt; đọc, chuẩn hóa, ẩn danh PII và gán `CAND-xxx`.
- Đánh giá từng tiêu chí với 4 trạng thái, có trích dẫn đã qua kiểm chứng 2 lớp.
- Python tính điểm; cờ Must-have hiển thị riêng.
- Shortlist tham khảo, bảng so sánh, Radar Chart (tối đa 3 ứng viên mỗi biểu đồ).
- Câu hỏi phỏng vấn cho mọi ứng viên ("Xác minh" tiêu chí thiếu bằng chứng, "Đào sâu" tiêu chí đã có bằng chứng), qua Output Guardrail.
- RAG trên 3 nguồn tri thức.
- Langfuse trace (chỉ siêu dữ liệu), bộ test, script eval.

**Ngoài phạm vi:** đăng tin, tạo requisition, gửi email, lịch phỏng vấn, đăng nhập/RBAC production, OCR, HTTPS/sao lưu/chính sách lưu trữ, tích hợp ATS/HRIS, MCP.

### 1.3. Vai trò

| Vai trò | Trách nhiệm | Thao tác backend chỉ cho phép vai trò này |
|---|---|---|
| HR / Recruiter | Vận hành hệ thống, rà soát rubric và kết quả | Tải JD, phân tích JD, sửa rubric, đánh dấu HR đã rà soát, tạo phiên bản rubric mới, tải CV, chấm lại CV lỗi, tạo lại câu hỏi, sửa/ẩn/xóa vị trí, xóa CV, xem email và số điện thoại |
| Hiring Manager | Xác nhận yêu cầu chuyên môn, quyết định shortlist (ghi quyết định trong hệ thống, cùng HR) | Phê duyệt và khóa rubric |

Vai trò được chọn trên UI và gửi qua header `X-Role`. Đây là **mô phỏng cho demo, không phải bảo mật**.

------------------------------------------------------------------------

## 2. Kiến trúc

### 2.1. Sơ đồ

``` mermaid
flowchart TB
    U[HR / Hiring Manager] --> FE[Next.js frontend :3000]
    FE -->|HTTP + X-Role| API[FastAPI :8000]
    API --> SVC[Services: rubrics, runs, results, pii, validator, scoring]
    API --> WF[LangGraph workflow]
    WF --> A1[Agent 1 Job Analysis]
    WF --> A2[Agent 2 CV Parsing & Privacy]
    WF --> A3[Agent 3 Screening & Evidence]
    WF --> A4[Agent 4 Comparison & Copilot]
    WF <--> TOOLS[Tool registry]
    WF <--> LLM[Gemini Flash<br/>chỉ nhận văn bản đã ẩn danh]
    TOOLS --> RAG[retrieve_knowledge]
    RAG --> PG[(PostgreSQL 16 + pgvector)]
    SVC --> PG
    WF -->|checkpointer| PG
    LLM -.->|siêu dữ liệu| LF[Langfuse Cloud]
```

### 2.2. Các lớp

| Lớp | Thành phần | Thư mục |
|---|---|---|
| Presentation | Next.js 15, TypeScript, Tailwind, Recharts | `frontend/src` |
| API | FastAPI, envelope lỗi thống nhất, kiểm tra `X-Role` | `backend/app/api`, `app/core` |
| Orchestration | LangGraph `StateGraph`, `Send` fan-out, `interrupt` | `backend/app/agents` |
| Nghiệp vụ | Dịch vụ thuần Python, kiểm thử được độc lập | `backend/app/services` |
| Tools | Registry có schema: `parse_document`, `validate_evidence`, `calculate_score`, `retrieve_knowledge`, `build_comparison`, `generate_radar_data` | `backend/app/tools` |
| LLM | Gemini qua `google-genai`, Structured Output (Pydantic `response_schema`) | `app/services/llm.py` |
| Retrieval | pgvector, `gemini-embedding-001` (768 chiều) | `backend/app/rag` |
| Persistence | PostgreSQL 16, SQLAlchemy 2, Alembic (kèm trigger) | `app/db`, `migrations` |
| Observability | Langfuse v3 (bật trên bản web; tùy chọn khi chạy local) | `app/core/tracing.py` |
| Đóng gói | Docker Compose (pgvector/pgvector:pg16, backend, frontend) | `docker-compose.yml` |

### 2.3. Luồng dữ liệu

1. HR tải JD → lưu `jobs.raw_text`.
2. HR bấm **Phân tích JD** → Agent 1 trích xuất JD (Structured Output) → RAG gợi ý → đề xuất rubric → Python kiểm tra cấu trúc và chuẩn hóa trọng số → lưu rubric `draft` → workflow **dừng tại HITL**. Trạng thái dừng được lưu trong PostgreSQL.
3. HR chỉnh sửa → `hr_reviewed`. Hiring Manager phê duyệt → `approved_locked`. Workflow được tiếp tục; cổng sàng lọc đọc lại trạng thái rubric từ DB.
4. HR tải CV → tạo `screening_run` (409 nếu rubric chưa khóa) → chạy nền.
5. Với mỗi CV (song song tối đa `MAX_PARALLEL_CVS`): Agent 2 đọc file → chuẩn hóa → **tách PII bằng luật** → gắn cờ prompt injection. Chỉ CV `parsed` mới đi tiếp.
6. Agent 3: LLM gán trạng thái và trích dẫn cho mọi tiêu chí → Lớp 1 (Quote Existence) → Lớp 2 (luật + LLM kiểm chứng độc lập) → hỏi lại các tiêu chí bị bác, tối đa 2 lần → hạ trạng thái nếu vẫn sai → Python tính điểm.
7. Agent 4: bảng so sánh, shortlist tham khảo, Radar; Interview Copilot sinh câu hỏi → Output Guardrail.
8. UI hiển thị kết quả kèm tên ứng viên cho HR và Hiring Manager (đọc từ bảng danh tính, có ghi audit; email/điện thoại chỉ HR). Từ 19/11/2026 theo quyết định của nhóm.

------------------------------------------------------------------------

## 3. Technology stack

| Hạng mục | Công nghệ (đã cố định) |
|---|---|
| Backend | Python 3.11, FastAPI, Pydantic v2, pydantic-settings |
| Orchestration | LangGraph 1.x, `langgraph-checkpoint-postgres` |
| LLM | Gemini Flash qua `google-genai`; tên model chỉ lấy từ `GEMINI_MODEL` (đang dùng `gemini-3.5-flash`; phiên bản thực tế được ghi theo `model_version` trả về). Nhiệt độ 0.1 (giới hạn 0–0.2) |
| Embedding | `gemini-embedding-001`, 768 chiều |
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind, Recharts |
| Database | PostgreSQL 16 + pgvector 0.8, SQLAlchemy 2, Alembic, psycopg 3 |
| Đọc tài liệu | PyMuPDF, python-docx |
| Observability | Langfuse Cloud (bật trên bản web; `/api/health` báo `langfuse_auth`) |
| Test | pytest (LLM giả, DB `recruit_test`) |
| Đóng gói | Docker Compose |

Không dùng Redis/Celery. Lượt sàng lọc chạy bằng FastAPI `BackgroundTasks`; mỗi nhánh CV dùng session DB riêng.

------------------------------------------------------------------------

## 4. Database

### 4.1. Bảng

| Bảng | Mục đích | Trường chính |
|---|---|---|
| `jobs` | JD đã tải | `title`, `source_filename`, `raw_text`, `language` |
| `jd_analyses` | Kết quả Agent 1 | `analysis` (JSONB), `model`, `prompt_version` |
| `rubrics` | Rubric có phiên bản | `version`, `status`, `parent_rubric_id`, `competency_groups`, `excluded_requirements`, `workflow_thread_id`, `hr_reviewed_by_role/at`, `approved_by_role/at` |
| `rubric_criteria` | Tiêu chí | `criterion_id` (C01…), `group`, `priority` (must/should/nice), `weight_normalized`, `level_descriptors`, `accepted_evidence_types` |
| `screening_runs` | Một lượt sàng lọc | `rubric_id`, `status`, `thread_id`, `model_name`, `prompt_versions`, `langfuse_trace_id`, `error_message` |
| `candidates` | **Không PII** | `id` = `CAND-xxx`, `run_id`, `file_sha256`, `parse_status`, `parse_warnings`, `parse_error`, `screening_error` |
| `candidate_identities` | **PII, chỉ HR** | `original_filename`, `full_name`, `email`, `phone`, `address`, `date_of_birth`, `gender`, `hometown`, `marital_status`, `national_id`, `social_links`, `photo_present` |
| `cv_documents` | Văn bản CV **đã ẩn danh** | `redacted_segments` (segment/page/paragraph/text), `structured`, `injection_suspected` |
| `criterion_assessments` | Trạng thái từng tiêu chí | `status`, `attempts`, `downgraded`, `downgrade_reason`, `rationale` |
| `evidence` | Trích dẫn | `quote` (≤ 300 ký tự), vị trí (`segment_id`, `page`, `paragraph`, `char_start/end`), `quote_exists`, `match_type`, `support_correct`, `support_reason`, `retry_count` |
| `candidate_scores` | Điểm do Python tính | `total_score`, `group_scores`, `must_have_flags`, `scoring_version` |
| `interview_questions` | Câu hỏi phỏng vấn | `criterion_id`, `question`, `purpose`, `question_bank_ref`, `guardrail_passed`, `guardrail_reason` |
| `knowledge_items` | Tri thức RAG | `source` (skill_dictionary / competency_framework / question_bank), `key`, `content`, `metadata`, `embedding` vector(768) |
| `audit_events` | Audit tối giản (rubric, truy cập PII, quyết định, xóa CV/vị trí) | `actor_role`, `action`, `entity_type`, `entity_id` |
| `candidate_decisions` | Quyết định do con người ghi | `candidate_id`, `status` (considering / interview / not_suitable), `note`, `decided_by_role`, `decided_at` |
| `feedback` | Góp ý thu thập giai đoạn thử nghiệm (giao diện đã gỡ ở bản hoàn thiện) | `page`, `role`, `rating`, `message` |
| `cv_clarifications` | Điểm cần làm rõ trong CV do AI tìm (đã kiểm chứng trích dẫn) | `issue_type`, `description`, `quotes`, `question`, `look_for`, `guardrail_passed` |
| `interview_answers` | Ghi chú phỏng vấn (đã che PII) và đánh giá của AI | `target_type`, `target_id`, `notes`, `signals`, `follow_up`, `suggested_rating`, `human_rating` |
| `checkpoint*` | Trạng thái LangGraph | do `PostgresSaver.setup()` tạo lúc khởi động |

### 4.2. Ràng buộc ở tầng DB

- Trigger chặn mọi `UPDATE`/`DELETE` trên rubric và tiêu chí khi rubric đã `approved_locked`. Muốn đổi thì tạo phiên bản mới.
- Trigger chỉ cho tạo `screening_runs` khi rubric đã khóa.
- `CAND-xxx` lấy từ sequence `candidate_seq` qua `next_candidate_id()`; có `CHECK` định dạng.
- Kết quả sàng lọc luôn gắn với một rubric đã khóa cụ thể, nên chạy lại không ghi đè kết quả cũ.

------------------------------------------------------------------------

## 5. Kiến trúc Agent

### 5.1. Workflow LangGraph

``` mermaid
flowchart TD
    S([START]) --> R{route_entry}
    R -->|có JD, chưa có rubric| JA[job_analysis]
    JA --> PR[propose_rubric]
    PR --> VR[validate_rubric<br/>Python + lưu draft]
    VR --> HITL[[await_rubric_approval<br/>interrupt]]
    R -->|có rubric_id| G
    HITL --> G{screening_gate<br/>đọc lại DB}
    G -->|chưa khóa| STOP([END: stop_reason])
    G -->|approved_locked| F{fan_out}
    F -->|không có CV| E([END])
    F -->|Send mỗi CV| CV[cv_branch: Agent 2 → Agent 3]
    CV --> CP[copilot: Agent 4]
    CP --> E
```

### 5.2. Trách nhiệm

| Agent / node | Đầu vào | Xử lý | Đầu ra |
|---|---|---|---|
| Agent 1 `job_analysis` | Văn bản JD | Structured Output → `JDAnalysis` | Vị trí, nhiệm vụ, kỹ năng, kinh nghiệm, `eligibility_or_logistics` |
| Agent 1 `propose_rubric` | `JDAnalysis`, tri thức RAG | LLM đề xuất 4–7 nhóm năng lực. Python gán `C01…`, trọng số mặc định 60/30/10 (must/should/nice), chuẩn hóa tổng đúng 100 | Rubric `draft` + `excluded_requirements` |
| HITL | Rubric | `interrupt`; trạng thái lưu bằng `PostgresSaver` | Chờ HR / Hiring Manager |
| Agent 2 `cv_parsing` | File CV | `parse_document` → chuẩn hóa NFC, khoảng trắng, gạch nối → tách PII bằng luật → cờ injection → (tùy chọn) LLM dựng bản cấu trúc | `CAND-xxx`, văn bản đã ẩn danh theo segment, trạng thái và cờ |
| Agent 3 `screening` | Văn bản đã ẩn danh, rubric đã khóa | Vòng kiểm chứng (§5.3) → `calculate_score` | Trạng thái, trích dẫn, điểm, cờ Must-have |
| Agent 4 `copilot` | Kết quả mọi CV | `build_comparison`, `generate_radar_data`; một lượt LLM gộp sinh câu hỏi + Output Guardrail | Shortlist tham khảo, Radar, câu hỏi |

### 5.3. Evidence Validator 2 lớp và vòng đánh giá lại

1. LLM trả về cho mỗi tiêu chí: `status` (4 giá trị), tối đa 3 trích dẫn (≤ 300 ký tự), lý do.
2. **Lớp 1 – Quote Existence** (luật): khớp `exact`, khớp sau chuẩn hóa, hoặc `fuzzy_located` ≥ 0.92. Khi khớp mờ, đoạn trích được thay bằng đúng đoạn văn bản có trong CV.
3. **Lớp 2 – Support Correctness**: luật (ví dụ câu mong muốn kiểu "mong muốn được học" không được coi là bằng chứng), sau đó **một lượt LLM kiểm chứng độc lập** (prompt `verify_support`) cho mọi trích dẫn còn lại.
4. Tiêu chí bị bác được hỏi lại kèm phản hồi, tối đa `EVIDENCE_MAX_RETRY=2` lần. Sau đó trích dẫn không đạt bị bỏ và trạng thái bị hạ (`downgraded=true`, ghi lý do).
5. Pydantic bắt buộc `supported`/`partial` phải có ít nhất một trích dẫn đã qua cả 2 lớp.

### 5.4. Tính điểm

`điểm = Σ đóng_góp(trạng_thái) × trọng_số_chuẩn_hóa`, với đóng góp `supported = 1`, `partial = 0.5`, `missing = insufficient_information = 0`. Tính bằng `Decimal` trong Python và có tính xác định (cùng đầu vào cho cùng điểm). Must-have chưa `supported` được gắn cờ riêng và **không bao giờ tự loại**.

### 5.5. Chống prompt injection

- Chỉ dẫn nằm trong `system_instruction`. JD/CV được bọc trong `<document type="…">` và đánh dấu là dữ liệu không đáng tin.
- Nếu trong tài liệu có chuỗi `</document>`, chuỗi đó bị vô hiệu hóa để không đóng được thẻ bọc.
- Regex phát hiện mẫu injection và gắn cờ `injection_suspected` để HR xem.
- Đầu ra luôn được kiểm tra bằng schema. Điểm không phụ thuộc vào lời LLM.

### 5.6. Output Guardrail cho câu hỏi phỏng vấn

Chặn câu hỏi về tuổi, hôn nhân, con cái/mang thai, tôn giáo, quê quán/dân tộc, giới tính/ngoại hình/sức khỏe, chính trị, danh tiếng trường; chặn câu chứa token PII (`[NAME]`…) và câu không gắn với tiêu chí đã được chọn cho ứng viên đó (danh sách "Xác minh" + "Đào sâu", xem M18). Câu bị chặn được lưu với `guardrail_passed=false` và lý do, không hiển thị cho người dùng.

### 5.7. Prompt

Mỗi prompt là một file có phiên bản trong `backend/app/agents/prompts/`: `job_analysis_v1`, `propose_rubric_v1`, `structure_cv_v1`, `screen_cv_v1`, `verify_support_v1`, `interview_questions_v1`; bản đang dùng: `propose_rubric_v3`, `interview_questions_v3`. Phiên bản prompt được lưu cùng kết quả.

------------------------------------------------------------------------

## 6. Workflow nghiệp vụ

### 6.1. Vòng đời rubric

`draft` → (HR: Đánh dấu đã rà soát) → `hr_reviewed` → (Hiring Manager: Phê duyệt và khóa) → `approved_locked`.

Khi rubric đã khóa, HR bấm **Tạo phiên bản mới** để có bản `draft` mới (`version + 1`, `parent_rubric_id` trỏ về bản cũ). Kết quả sàng lọc cũ vẫn gắn với phiên bản cũ.

### 6.2. Trạng thái

- Đọc CV: `parsed` / `needs_ocr` / `parse_failed` / `unreadable_file`. Cờ: `multi_column_suspected`, `needs_review`, `pii_redaction_uncertain`, `injection_suspected`.
- Lượt sàng lọc: `pending` → `running` → `completed` / `stopped` / `failed`. Lỗi từng CV (ví dụ hết quota) được ghi ở `candidates.screening_error` và hiển thị cho HR.

### 6.3. Human-in-the-loop

- Không thể sàng lọc khi rubric chưa khóa. Điều này được chặn ở 3 tầng: API (409), workflow (`screening_gate`) và DB (trigger).
- HR thấy văn bản đã ẩn danh và các cờ cần kiểm tra.
- Shortlist chỉ mang tính **tham khảo**. Hiring Manager quyết định ngoài hệ thống.

------------------------------------------------------------------------

## 7. RAG

- **Chỉ 3 nguồn:** Skill Dictionary, Competency Framework, Interview Question Bank (`data/knowledge_base/*.json`). Mỗi mục là một bản ghi có cấu trúc, không cần chunking.
- Nạp bằng `scripts/ingest_knowledge.py`. Script **từ chối file chưa có `status: approved`** (hiện các file là bản nháp do AI soạn, chờ nhóm duyệt).
- Truy xuất dùng khoảng cách cosine trên pgvector. Nếu chưa có embedding thì dùng tìm theo từ khóa (`ILIKE`).
- Dùng ở Agent 1 (gợi ý tiêu chí) và Agent 4 (tham chiếu ngân hàng câu hỏi, lưu `question_bank_ref`).
- **CV không bao giờ được index.** RAG không tạo bằng chứng về ứng viên.
- Không dùng MCP.

------------------------------------------------------------------------

## 8. API

Mọi lỗi trả về dạng `{"error": {"code", "message"}}`. Vai trò lấy từ header `X-Role` (`hr` | `hiring_manager`).

| Method | Endpoint | Mục đích | Vai trò |
|---|---|---|---|
| GET | `/api/health` | DB, pgvector, cấu hình Gemini/Langfuse | — |
| POST | `/api/jobs` | Tải JD (DOCX/PDF) | HR |
| GET | `/api/jobs`, `/api/jobs/{id}` | Danh sách / chi tiết JD | — |
| POST | `/api/jobs/{id}/analyze` | Chạy Agent 1 tới điểm HITL | HR |
| GET | `/api/jobs/{id}/rubrics` | Các phiên bản rubric | — |
| GET | `/api/rubrics/{id}` | Chi tiết rubric | — |
| PUT | `/api/rubrics/{id}` | Sửa rubric (khi `draft`/`hr_reviewed`; sửa bản `hr_reviewed` sẽ đưa về `draft`) | HR |
| POST | `/api/rubrics/{id}/hr-review` | → `hr_reviewed` | HR |
| POST | `/api/rubrics/{id}/approve` | → `approved_locked`, tiếp tục workflow | Hiring Manager |
| POST | `/api/rubrics/{id}/new-version` | Tạo bản `draft` mới từ bản đã khóa | HR |
| GET | `/api/rubrics/{id}/workflow` | Trạng thái thread LangGraph đã lưu | — |
| POST | `/api/runs` | `rubric_id` + tối đa 10 file CV → chạy nền | HR |
| GET | `/api/runs`, `/api/runs/{id}` | Danh sách / trạng thái lượt sàng lọc | — |
| GET | `/api/runs/{id}/candidates/{cid}` | Điểm, bằng chứng, văn bản đã ẩn danh | — |
| GET | `/api/runs/{id}/identities` | Bảng `CAND-xxx` ↔ danh tính (ghi audit) | HR |
| GET | `/api/runs/{id}/results` | Bảng so sánh + shortlist tham khảo | — |
| GET | `/api/runs/{id}/radar?ids=` | Dữ liệu Radar (≤ 3 ứng viên) | — |
| GET | `/api/runs/{id}/candidates/{cid}/questions` | Câu hỏi phỏng vấn đã qua guardrail | — |

Giới hạn file: tối đa 10 MB, tối đa 10 trang; file rỗng, hỏng hoặc sai định dạng được xử lý riêng từng CV, không làm hỏng cả lượt.

------------------------------------------------------------------------

## 9. Observability và đánh giá

### 9.1. Langfuse

- Bật khi có `LANGFUSE_PUBLIC_KEY` và `LANGFUSE_SECRET_KEY`; không có thì là no-op.
- Mỗi lượt gọi Gemini, kể cả lượt lỗi, là một *generation*. Các lượt gọi được gom theo trace của lượt sàng lọc (`run-{id}`) hoặc của Agent 1. Mã trace lưu ở `screening_runs.langfuse_trace_id`.
- **Chỉ các trường trong danh sách cho phép:** tên và phiên bản prompt, model, số lần thử, độ trễ, số token, số lỗi schema, mã lỗi, mã lượt chạy/JD/rubric, số CV. Không gửi prompt, văn bản CV/JD, trích dẫn, đầu ra của model hay PII. Có unit test kiểm tra.
- Lỗi của Langfuse không bao giờ làm hỏng lượt sàng lọc.

### 9.2. Đánh giá

| Nhóm | Cách đo | Công cụ |
|---|---|---|
| Đúng trạng thái | So với nhãn người trên benchmark B01–B06 (JD_002, JD_003) | `evals/run_eval.py` |
| Quote Existence | Tỷ lệ trích dẫn có thật trong CV, báo riêng | `run_eval.py` |
| Support Correctness | Tỷ lệ trích dẫn được chấp nhận mà người rà soát đồng ý, báo riêng | `run_eval.py` |
| Điểm | Chênh lệch giữa điểm Python và điểm suy ra từ nhãn người | `run_eval.py` |
| Độ ổn định | Chạy lặp 3–5 lần, tỷ lệ tiêu chí giữ nguyên trạng thái | `evals/self_consistency.py` |
| PII và công bằng | Giá trị định danh xuất hiện ngoài bảng danh tính; văn bản do model viết nhắc thuộc tính nhạy cảm | `evals/pii_audit.py` |
| Tính đúng của code | Unit/integration test với LLM giả | `pytest` |

Nhãn do **người** gán theo `data/benchmark/LABELING_GUIDE.md`; đầu ra AI không bao giờ được dùng làm nhãn. Với vài ca, kết quả là phân tích lỗi từng ca, không phải độ chính xác tổng quát. Bộ demo (JD_001) và bộ benchmark tách riêng; không chỉnh prompt dựa trên benchmark.

------------------------------------------------------------------------

## 10. Guardrails, bảo mật và quyền riêng tư

### 10.1. Guardrails AI

- Chỉ đánh giá theo tiêu chí trong rubric đã khóa.
- PII bị tách **bằng luật cố định trước mọi lời gọi LLM**: tên có nhãn, lan truyền tên, heuristic dòng đầu, email, điện thoại, ngày sinh/tuổi, địa chỉ, CCCD, mạng xã hội, giới tính, hôn nhân, quê quán. Trường hợp không chắc chắn được gắn cờ `pii_redaction_uncertain`.
- Không lưu tên trường học trong bản cấu trúc. Không suy luận tuổi từ năm tốt nghiệp. Không dùng danh tiếng trường làm bằng chứng.
- Thiếu bằng chứng thì dùng `missing` hoặc `insufficient_information`, không suy diễn.
- Mọi đầu ra LLM qua Pydantic; lỗi schema được thử lại tối đa `SCHEMA_MAX_RETRY=2` lần rồi báo lỗi có kiểm soát. Lỗi quota (429) không thử lại.

### 10.2. Bảo mật ở mức MVP

- Kiểm tra định dạng thực của file (không chỉ phần mở rộng), dung lượng và số trang.
- Secret chỉ để trong `.env` (gitignored); repo chỉ có `.env.example`.
- Tên ứng viên hiển thị cho HR và Hiring Manager (quyết định 19/11/2026); email và điện thoại chỉ HR. Mỗi lần đọc bảng danh tính được ghi vào `audit_events`. LLM vẫn chỉ nhận văn bản đã ẩn danh.
- Xóa CV hoặc cả vị trí: chỉ HR, có hộp xác nhận, ghi `audit_events` (chỉ mã và số lượng).
- **Ngoài phạm vi:** đăng nhập thật, sao lưu, chính sách tự động xóa CV theo thời hạn lưu trữ.

### 10.3. Rủi ro

| Rủi ro | Biện pháp |
|---|---|
| CV dạng ảnh | `needs_ocr`, không chấm điểm |
| LLM trả sai schema | Structured Output, Pydantic, thử lại có giới hạn |
| Trích dẫn bịa hoặc không chứng minh được tiêu chí | Validator 2 lớp, hỏi lại tối đa 2 lần, hạ trạng thái |
| Prompt injection | Bọc tài liệu, tách chỉ dẫn, gắn cờ, điểm do Python tính |
| Lộ PII | Tách PII trước LLM, bảng riêng chỉ HR, Langfuse chỉ nhận siêu dữ liệu, `pii_audit.py` |
| Hết quota Gemini | Lỗi được ghi theo từng CV; có thể tắt `STRUCTURE_CV_ENABLED` để tiết kiệm lượt gọi |
| LLM không ổn định | Nhiệt độ thấp, đo self-consistency, không tuyên bố LLM có tính xác định |
| Thiên lệch | Rubric do người khóa, guardrail câu hỏi, kiểm tra từ ngữ nhạy cảm |

------------------------------------------------------------------------

## 11. Cấu trúc repository

``` text
./
├── backend/
│   ├── app/
│   │   ├── agents/      graph.py, state.py, nodes/, prompts/ (có phiên bản)
│   │   ├── api/         jobs.py, rubrics.py, runs.py
│   │   ├── core/        config, errors, roles, checkpoint, tracing
│   │   ├── db/          models.py, session.py
│   │   ├── rag/         knowledge.py
│   │   ├── schemas/     common, jd, rubric, cv, evidence, scoring
│   │   ├── services/    documents, normalization, pii, validator, scoring, rubrics, runs, results,
│   │   │                comparison, question_guardrail, workflow, llm, pii_audit, decisions,
│   │   │                deletion, analytics, interview_ai
│   │   └── tools/       tool registry
│   ├── migrations/      Alembic 0001–0011
│   └── tests/
├── frontend/src/        app/, components/, lib/
├── data/                jd_samples/, cv_samples/, edge_cases/, knowledge_base/, benchmark/, manifest.yaml
├── evals/               run_eval.py, self_consistency.py, pii_audit.py, reports/
├── scripts/             setup-windows.ps1, start-db.ps1, run_screening.py, ingest_knowledge.py,
│                        label_sheet.py, holdout_eval.py, make_*.py
├── docs/                TECHNICAL_SPEC.md, IMPLEMENTATION_PLAN.md, PHAM_VI_VA_DE_BAI.md,
│                        TRIEN_KHAI_WEB.md, HUONG_DAN_CAI_DAT_RE-CRUIT.docx, history/
├── docker-compose.yml, render.yaml
├── README.md, CLAUDE.md
└── (proposal, PROJECT_CONTEXT, task_tracker: tài liệu gốc, không sửa)
```

------------------------------------------------------------------------

## 12. Cấu hình môi trường

Xem `backend/.env.example`. Các biến chính:

``` env
DATABASE_URL=postgresql+psycopg://recruit:<password>@localhost:5432/recruit
TEST_DATABASE_URL=postgresql+psycopg://recruit:<password>@localhost:5432/recruit_test
GEMINI_API_KEY=
GEMINI_MODEL=                 # vd. gemini-3.5-flash
GEMINI_EMBEDDING_MODEL=       # gemini-embedding-001
EMBEDDING_DIM=768
LLM_TEMPERATURE=0.1           # 0–0.2
LANGFUSE_PUBLIC_KEY=          # để trống = tắt tracing
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=https://cloud.langfuse.com
STRUCTURE_CV_ENABLED=true
MAX_UPLOAD_MB=10
MAX_CV_PAGES=10
MAX_CVS_PER_RUN=10
EVIDENCE_MAX_RETRY=2
SCHEMA_MAX_RETRY=2
CHECKPOINTER=postgres         # hoặc memory
MAX_PARALLEL_CVS=3
```

------------------------------------------------------------------------

## 13. Kế hoạch và Definition of Done

Kế hoạch theo giai đoạn, thứ tự phụ thuộc và quy tắc cắt giảm P1: xem **IMPLEMENTATION_PLAN.md §7**. Trạng thái từng hạng mục: **task_tracker.xlsx** (F01–F42).

**Definition of Done cho MVP**
- Chạy đủ luồng demo JD_001: tải JD → rubric → HR rà soát → Hiring Manager khóa → 5 CV → kết quả → câu hỏi.
- Không thể sàng lọc khi rubric chưa khóa (API, workflow, DB).
- Mọi `supported`/`partial` đều có trích dẫn qua cả 2 lớp kiểm chứng; điểm do Python tính.
- Không có PII trong payload gửi LLM, trong Langfuse hay ngoài bảng danh tính (`pii_audit.py` báo 0 rò rỉ).
- Benchmark có nhãn người; báo cáo riêng Quote Existence và Support Correctness.
- `pytest` pass; README khớp trạng thái thực tế; Docker Compose chạy được trên môi trường sạch.

------------------------------------------------------------------------

## 14. Quyết định kỹ thuật

Danh sách đầy đủ: **IMPLEMENTATION_PLAN.md §11 và §14**. Các quyết định chính:

1. Modular monolith với một workflow LangGraph cho 4 Agent.
2. PostgreSQL + pgvector cho cả nghiệp vụ, RAG và checkpoint.
3. Chỉ Gemini; tên model lấy từ biến môi trường.
4. Tách PII bằng luật cố định, không dùng LLM.
5. Lớp 2 kiểm chứng bằng luật cộng một lượt LLM kiểm chứng độc lập.
6. Demo dùng JD_001; benchmark dùng JD_002 và JD_003 (B01–B06), nhãn do người gán.
7. Con người ghi quyết định cho từng ứng viên (thêm 19/11/2026); hệ thống không tự quyết định. Không có đăng nhập thật.
8. Langfuse Cloud, chỉ gửi siêu dữ liệu.
