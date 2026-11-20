# IMPLEMENTATION PLAN – RE:CRUIT MVP

> **Trạng thái:** ĐÃ DUYỆT 14/11/2026. Nhóm chấp nhận toàn bộ khuyến nghị ở mục 11 (xem mục 14). Đang triển khai Giai đoạn 1.
> **Ngày lập:** 14/11/2026 · **Mốc đích:** freeze tính năng & demo chính thức 20/11/2026
> **Căn cứ:** `proposal.docx.docx` (Proposal), `task_tracker.xlsx.xlsx` (Tracker, F01–F42), `PROJECT_CONTEXT.md.docx` (Context), `TECHNICAL_SPEC.md` (Spec), `data/`.

Quy ước nhãn dùng trong tài liệu:

| Nhãn | Ý nghĩa |
|---|---|
| **[TN]** | Yêu cầu **đã thống nhất** trong Proposal / Tracker / Context. Không được thay đổi. |
| **[ĐX]** | **Đề xuất kỹ thuật** của người lập plan, nằm trong stack và phạm vi đã chốt. Nhóm có thể bác bỏ. |
| **[GĐ]** | **Giả định** cho chi tiết nhỏ chưa tài liệu nào quy định; chọn phương án đơn giản nhất (theo Context §10). |
| **[CXN]** | **Cần nhóm xác nhận** trước khi triển khai phần liên quan (xem mục 11). |

---

## 0. Tóm tắt điều hành

1. **Repository hiện tại chưa có mã nguồn**: chỉ có 4 tài liệu và 3 JD + 9 CV mẫu. Thư mục **chưa phải git repository**.
2. **Máy hiện tại chưa cài môi trường phát triển**: không tìm thấy Python (chỉ có alias Microsoft Store), Node.js/npm, Docker, Git, psql. Đây là **blocker** cho F03 và cần xử lý đầu tiên.
3. **Rủi ro tiến độ lớn**: hôm nay đã là Ngày 5/11 theo kế hoạch của Proposal (10–20/11), trong khi Ngày 1–4 dự kiến đã xong upload/parse, Agent 1, Agent 2. Còn khoảng **6 ngày làm việc** cho toàn bộ P0. Kế hoạch ở mục 7 được nén lại; P1 sẽ bị cắt theo thứ tự Context §9.2 nếu thiếu thời gian.
4. **TECHNICAL_SPEC.md mâu thuẫn nhiều điểm với Proposal/Context** (React thay vì Next.js, có đăng nhập/RBAC, vai trò Interviewer, lịch phỏng vấn, trạng thái `meets`/`insufficient_evidence`, LLM tự chấm điểm, bảng `candidates` chứa PII...). Theo quy tắc ưu tiên của Context §0, phần lớn được giải quyết bằng cách **theo Proposal/Context**. Danh sách đầy đủ ở mục 2. Cần nhóm xác nhận cách xử lý file Spec.
5. **Dữ liệu mẫu dùng được tốt** cho parsing, screening, PII và fairness (CV tổng hợp, PII giả dạng `*.demo@example.com`, `0900 …`). Tuy vậy dữ liệu còn **thiếu so với yêu cầu**: mỗi JD chỉ có 3 CV (demo cần khoảng 5), chưa có nhãn benchmark, chưa có CV DOCX, file lỗi, file rỗng, PDF scan, PDF nhiều cột, CV chứa prompt injection, và chưa có dữ liệu tri thức cho RAG.

---

## 1. Kết quả kiểm tra repository (F01)

### 1.1. Hiện trạng

```
D:\CĐTT NEU\
├── proposal.docx.docx          (150 KB)  – Proposal (đuôi kép .docx.docx)
├── PROJECT_CONTEXT.md.docx     (234 KB)  – Context (là file Word, không phải Markdown)
├── task_tracker.xlsx.xlsx      (21 KB)   – Tracker, 5 sheet; F01–F42 đều "Chưa bắt đầu"
├── TECHNICAL_SPEC.md           (38 KB)   – Spec v1.0 "Đề xuất cho MVP"
└── data\
    ├── jd_samples\  JD_001.docx, JD_002.docx, JD_003.docx
    └── cv_samples\  JD_001\CV_001-003.pdf, JD_002\CV_001-003.pdf, JD_003\CV_001-003.pdf
```

| Hạng mục | Hiện trạng | Tác động |
|---|---|---|
| Mã nguồn backend/frontend | Không có | Bắt đầu từ đầu (F03) |
| Git / GitHub | Chưa `git init`, chưa có remote | Cần cho bàn giao (Proposal §11) |
| Python 3.11+ | Không có | Blocker cho backend, test, đọc/cập nhật Tracker |
| Node.js | Không có | Blocker cho Next.js |
| Docker Desktop | Không có | Blocker cho PostgreSQL/pgvector và F39 |
| Gemini API key | Chưa rõ | Blocker cho Agent 1/2/3/4 |
| Langfuse | Chưa rõ | Chỉ cần cho F31 (P1); app vẫn chạy khi thiếu khóa |
| Tên file | Đuôi kép (`.docx.docx`, `.xlsx.xlsx`), Context là `.docx` dù tên là `.md` | Không ảnh hưởng chức năng; xem [CXN-12] |

### 1.2. Nguyên tắc với tài liệu và dữ liệu có sẵn

- **Không ghi đè, đổi tên hay di chuyển** bất kỳ tài liệu hoặc file trong `data/` khi chưa được xác nhận.
- Mọi dữ liệu mới (manifest, nhãn, knowledge base, edge case) được **thêm vào thư mục mới**, không sửa file gốc.

---

## 2. Mâu thuẫn giữa các tài liệu và phương án xử lý

Quy tắc ưu tiên của Context §0: (1) Context §7 luôn thắng → (2) nghiệp vụ: Proposal → (3) thứ tự/ưu tiên/nghiệm thu: Tracker → (4) kỹ thuật chi tiết: Spec, miễn không vi phạm §7.

### 2.1. Mâu thuẫn giữa TECHNICAL_SPEC.md và Proposal/Context

| # | Vị trí trong Spec | Spec viết | Proposal / Context / Tracker | Phương án đề xuất |
|---|---|---|---|---|
| M1 | §2.1 sơ đồ, §2.2, §3 | Frontend **React + TypeScript** | **Next.js** (Proposal §6, Context §7.10, Tracker F03) | Dùng **Next.js (App Router) + TypeScript**. Next.js là framework React nên không xung đột về bản chất. §7.10 thắng. |
| M2 | §1.3, §2.1 (`AUTH`), §2.3 bước 1, §4.1 `users.password_hash`, §8 `/api/auth/login`, §10.2 | Đăng nhập, mật khẩu băm, RBAC production | Context §3 và §5.2: **không xây xác thực**, chỉ **chọn vai trò** HR / Hiring Manager | Bộ chọn vai trò trên UI + header `X-Role`. Backend kiểm tra vai trò cho 3 thao tác nhạy cảm (mục 6.3). Không có bảng `users`/mật khẩu. |
| M3 | §1.3, §4.1 `interviews`, §6.1 bước P, §6.3, §8 `POST /interviews` | Vai trò **Interviewer**, lịch phỏng vấn, feedback | Proposal §3 và §9: đặt lịch, đánh giá phỏng vấn **ngoài phạm vi** | **Không triển khai.** Bỏ vai trò Interviewer và bảng `interviews`. |
| M4 | §1.2, §4.1 `job_requisitions`, §6.1 bước A–D, §8 `POST /api/jobs` "Tạo job/requisition" | Tạo và quản lý Job Requisition, publish job | Proposal §3: "tạo yêu cầu tuyển dụng, đăng tin" **ngoài phạm vi** | Chỉ **tải JD** đã thống nhất. Không có bảng requisition. |
| M5 | §5.3 JSON, §10.1 | Trạng thái `meets`, `partial`, `insufficient_evidence`; điểm tiêu chí 85/60 | Context §7.1: **chỉ 4 giá trị** `supported`/`partial`/`missing`/`insufficient_information`; §7.2: 100/50/0/0 | Theo §7.1–7.2. |
| M6 | §5.2 `evaluate_candidate` "Tổng hợp điểm", §5.3 `overall_score` trong output LLM | LLM tổng hợp điểm | Context §7.2: **chỉ Python** tính điểm | LLM chỉ trả trạng thái và trích dẫn. Điểm do `calculate_score` (Python) tính. |
| M7 | §4.1 `candidates(full_name, email, phone, location)` | PII nằm chung trong bảng hồ sơ ứng viên | Context §7.6: bảng ánh xạ Candidate ID ↔ định danh **lưu riêng, chỉ HR truy cập** | Tách `candidates` (chỉ `CAND-xxx`, không PII) và `candidate_identities` (PII, chỉ HR). |
| M8 | §4, §5 | Không có thực thể **rubric**, vòng đời hay phiên bản | Context §7.9: `draft → hr_reviewed → approved_locked`, rubric khóa thì bất biến, có phiên bản | Bổ sung `rubrics` và `rubric_criteria` (mục 5). |
| M9 | §5.1 sơ đồ workflow | Workflow chạy cho từng application, không có Job Analysis, HITL rubric hay Copilot | Proposal §6: **một** LangGraph cho cả 4 Agent, HITL trước screening, vòng kiểm chứng ≤ N | Thiết kế lại workflow (mục 4). |
| M10 | §6.2 | Trạng thái application có `interviewing`, `completed`, `parsing_failed`, `needs_manual_review` | Context §6: `parsed` / `needs_ocr` / `parse_failed` / `unreadable_file` (+ cảnh báo `needs_review`) | Dùng 4 trạng thái parse của Context. `needs_review` là **cờ cảnh báo**, không phải trạng thái thứ 5. Bỏ các trạng thái phỏng vấn. |
| M11 | §7.1 | Nguồn RAG gồm JD, tài liệu quy trình nội bộ; pipeline chunking | Context §7.5: **chỉ 3 nguồn** (Skill Dictionary, Competency Framework, Interview Question Bank), ưu tiên dữ liệu có cấu trúc | Chỉ 3 nguồn. Mỗi mục tri thức là một bản ghi có cấu trúc, không cần chunking. |
| M12 | §3 | PyMuPDF **/pdfplumber** | Proposal/Context: PyMuPDF + python-docx | Chỉ dùng PyMuPDF + python-docx. |
| M13 | §3, §12 | LLM không khóa cứng; biến `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` | Context §8: Gemini Flash, tên model qua `GEMINI_MODEL` | Lớp mỏng `LLMClient` chỉ cài đặt cho Gemini. Biến môi trường `GEMINI_API_KEY`, `GEMINI_MODEL`. Không thêm provider khác. |
| M14 | §4.1 `audit_logs`, §6.3 | Audit log cho mọi thao tác | Context §3: chỉ cần ghi nhận **ai rà soát / ai phê duyệt** rubric | Lưu vai trò + thời điểm rà soát/phê duyệt ngay trên `rubrics`, và bảng `audit_events` tối giản cho các thao tác rubric và truy cập PII. Không xây audit tổng quát. |
| M15 | §1.2 "HM cập nhật quyết định shortlist", §4.1 `shortlist_decisions`, §8 `/shortlist-decision`, `/hr-review` | HR đề xuất và HM ghi quyết định shortlist trong hệ thống | Proposal: hệ thống đưa **shortlist tham khảo**; HM quyết định. Tracker **không có** hạng mục ghi quyết định | Xem **[CXN-10]**. Mặc định: không xây chức năng ghi quyết định. |
| M16 | §11 | Repo tên `recruitment-ai-agent/`, Spec nằm ở `docs/` | Spec đang ở thư mục gốc | Giữ nguyên vị trí hiện tại. Không di chuyển nếu chưa có xác nhận. |
| M17 | §10.2 | HTTPS, sao lưu DB, chính sách xóa CV | Context §5.2: hạ tầng production **ngoài phạm vi** | Không triển khai. Ghi vào "giới hạn đã biết" trong README. |

→ **[CXN-5]**: Nhóm muốn (a) cập nhật `TECHNICAL_SPEC.md` lên v1.1 cho khớp, hay (b) giữ nguyên Spec và coi bảng trên là bản ghi đè chính thức?

### 2.2. Mâu thuẫn hoặc khoảng trống giữa Proposal, Tracker và Context

| # | Vị trí | Nội dung | Phương án |
|---|---|---|---|
| M18 | Proposal §6 "Dùng PostgreSQL checkpointer…" và Tracker sheet "PHẠM VI & QUY TẮC" dòng Workflow, so với Tracker F28 = **P1** | Checkpointer bắt buộc hay tùy chọn | **Context §8 đã giải quyết**: P1. Trạng thái rubric luôn lưu trong PostgreSQL. Áp dụng như vậy. |
| M19 | F25 Interview Copilot (**P0**) "tham chiếu Interview Question Bank" và F22/F05 (**P1**) | Hạng mục P0 phụ thuộc dữ liệu P1 | Context §8: "tham chiếu… **khi có**". F25 chạy được không cần ngân hàng câu hỏi; khi có F05/F22 thì bổ sung tham chiếu. |
| M20 | F30 (**P0**) có tool `retrieve_knowledge`; F32 test có "RAG"; Agent 1 "truy xuất trước khi đề xuất rubric" | P0 phụ thuộc RAG (P1) | Tool `retrieve_knowledge` có interface từ P0, trả danh sách rỗng khi chưa nạp tri thức. Workflow không phụ thuộc kết quả RAG để chạy. |
| M21 | Proposal §10 lịch theo ngày; Tracker "không có deadline" | Hai cách nhìn thời gian | Context §8 đã giải quyết: 20/11 là mốc đích, thứ tự theo Tracker. |
| M22 | Proposal §9 "≈05 CV mẫu" cho 01 JD; `data/` có 3 JD × 3 CV | Không đủ 5 CV cho một JD | Xem **[CXN-1]**. |
| M23 | Context §9.4: benchmark "tách khỏi bộ CV demo"; tổng cộng chỉ có 9 CV | Khó vừa đủ demo vừa đủ benchmark | Xem **[CXN-2]**. |
| M24 | Tracker yêu cầu agent "cập nhật trạng thái trong Tracker"; Tracker là `.xlsx`, máy chưa có Python | Cách cập nhật Tracker | Xem **[CXN-12]**. |

Không phát hiện mâu thuẫn nào **vi phạm Context §7** giữa Proposal, Tracker và Context. Các định nghĩa trạng thái, công thức điểm, validator hai lớp, PII, Must-have flag và tech stack nhất quán giữa ba tài liệu này.

---

## 3. Kiến trúc tổng thể

### 3.1. Sơ đồ thành phần [TN stack · ĐX tổ chức]

```mermaid
flowchart LR
    subgraph Client
      UI["Next.js (TS)<br/>Role switcher HR/HM<br/>Rubric editor · Upload · Kết quả · Radar"]
    end
    subgraph Backend["FastAPI (modular monolith)"]
      API[REST API /api/*<br/>X-Role guard]
      SVC[Services: documents · normalization · pii<br/>validator · scoring · comparison · radar · guardrails]
      WF[LangGraph workflow<br/>4 Agent = nhóm node]
      TOOLS[Tool registry<br/>parse_document · retrieve_knowledge · validate_evidence<br/>calculate_score · build_comparison · generate_radar_data]
    end
    DB[(PostgreSQL + pgvector<br/>nghiệp vụ · PII tách riêng · tri thức RAG<br/>checkpointer P1)]
    GEM[Gemini Flash API<br/>Structured Output]
    LF[Langfuse<br/>trace đã che PII, P1]

    UI -->|HTTP JSON| API
    API --> SVC
    API --> WF
    WF --> TOOLS --> SVC
    WF -->|chỉ văn bản đã ẩn danh| GEM
    SVC --> DB
    WF --> DB
    WF -.-> LF
```

### 3.2. Quyết định kiến trúc

| Chủ đề | Quyết định | Nhãn |
|---|---|---|
| Kiểu kiến trúc | Modular monolith: 1 backend FastAPI, 1 frontend Next.js, 1 PostgreSQL (pgvector) | [TN] Spec §14 · Proposal §6 |
| 4 Agent | Nhóm node trong **một** `StateGraph` có state chung | [TN] |
| Chấm điểm | Python thuần, dùng `Decimal` làm tròn 2 chữ số, có test tính xác định | [TN] §7.2 · [GĐ] cách làm tròn |
| Xử lý bất đồng bộ | FastAPI `BackgroundTasks` + frontend polling `GET /runs/{id}`. Không dùng Redis/Celery | [TN] Spec §3 · [ĐX] |
| Gọi LLM | Mỗi CV: **một** lời gọi screening trả về **tất cả** tiêu chí, **một** lời gọi kiểm Support Correctness theo lô, retry chỉ cho tiêu chí bị bác. Giới hạn đồng thời (ví dụ 3 CV song song) | [ĐX] để giảm số lời gọi và tránh rate limit |
| Thư viện | `google-genai`, `langgraph`, `langgraph-checkpoint-postgres` (P1), `langfuse`, `pydantic` v2, `sqlalchemy` 2 + `alembic`, `psycopg` 3, `pymupdf`, `python-docx`, `pytest`. Frontend: Tailwind CSS, Recharts (Radar) | [ĐX] thư viện trong stack đã chốt, không thay stack |
| Ngôn ngữ | UI và nội dung hiển thị: tiếng Việt. Code, schema, trạng thái: tiếng Anh | [TN] Context §8 |
| Langfuse | Tùy chọn qua env; thiếu khóa thì no-op | [TN] Context §8 · nơi host: [CXN-9] |

---

## 4. Module và workflow

### 4.1. LangGraph workflow (F27) [TN yêu cầu · ĐX thiết kế]

```mermaid
flowchart TD
    S([start]) --> A1a[load_jd + parse_document]
    A1a --> A1r[retrieve_knowledge<br/>skill/competency · P1, rỗng nếu chưa có]
    A1r --> A1b[job_analysis · LLM → JDAnalysis]
    A1b --> A1c[propose_rubric · LLM → RubricDraft]
    A1c --> A1d[validate_rubric · Python<br/>schema, chuẩn hóa trọng số = 100, 4–7 nhóm]
    A1d --> H{{HITL: interrupt<br/>chờ rubric approved_locked}}
    H --> G[screening_gate · đọc DB<br/>status == approved_locked?]
    G -->|không| X([stop: rubric_not_locked])
    G -->|có| FAN[[fan-out mỗi CV · Send API<br/>mỗi nhánh độc lập, lỗi không lan]]
    FAN --> P1[validate_file]
    P1 --> P2[parse_document + normalize<br/>+ layout warnings]
    P2 --> C{parse_status}
    C -->|needs_ocr / parse_failed / unreadable_file| STOP[ghi trạng thái, thông báo HR<br/>KHÔNG screening/scoring]
    C -->|parsed| P3[pii_redaction · deterministic<br/>gán CAND-xxx]
    P3 --> P4[structure_cv · LLM trên văn bản đã ẩn danh]
    P4 --> E1[screen_criteria · LLM<br/>status + ≤3 quote/tiêu chí]
    E1 --> V[validate_evidence<br/>L1 Quote Existence · L2 Support Correctness]
    V -->|bị bác & attempt ≤ 2| E2[re_evaluate tiêu chí bị bác]
    E2 --> V
    V -->|đạt, hoặc hết retry → hạ trạng thái| SC[calculate_score · Python]
    SC --> J[[join]]
    STOP --> J
    J --> A4a[build_comparison + must-have flags · Python]
    A4a --> A4b[generate_radar_data · Python · P1 UI]
    A4b --> A4c[shortlist_suggestion · xếp hạng Python<br/>+ giải thích dựng từ dữ liệu]
    A4c --> A4d[generate_questions · LLM + question bank khi có]
    A4d --> A4e[question_guardrail]
    A4e --> END([persist · done])
```

**HITL và bền vững trạng thái** [ĐX, tuân thủ Context §8 và §7.9]:

- **P0**: graph dùng `MemorySaver` cho `interrupt`. Nguồn sự thật của trạng thái rubric là **bảng `rubrics` trong PostgreSQL**. Node `screening_gate` **luôn đọc lại DB**, nên việc chặn screening nằm ở tầng workflow chứ không chỉ ở UI. Endpoint tạo run cũng kiểm tra lại (trả HTTP 409 nếu rubric chưa khóa). Nếu server khởi động lại trong lúc chờ duyệt, phần screening có thể khởi chạy như một run mới, đi thẳng vào `screening_gate` với `rubric_id` đã khóa.
- **P1 (F28)**: thay bằng `PostgresSaver`, cùng `thread_id` để resume sau HITL.

### 4.2. Module backend

| Module | Trách nhiệm | Tracker |
|---|---|---|
| `core/config.py` | Đọc env: `GEMINI_*`, giới hạn file (10 MB, 10 trang, 10 CV/run), `EVIDENCE_MAX_RETRY=2`, `SCHEMA_MAX_RETRY=2`, `MAX_QUOTES=3`, `MAX_QUOTE_CHARS=300`, nhiệt độ 0–0.2 | F03 |
| `core/roles.py` | Dependency `require_role("hr" \| "hiring_manager")` dựa trên header `X-Role` (mô phỏng, không phải bảo mật) | F09, F13 |
| `services/documents.py` | Kiểm tra định dạng/kích thước/rỗng/hỏng. PyMuPDF: text theo page/block. python-docx: paragraph index. Phân loại `parse_status` | F10, F11 |
| `services/normalization.py` | NFC, khoảng trắng, xuống dòng, ghép dấu gạch nối cuối dòng. Phát hiện nghi nhiều cột (heuristic theo toạ độ x của block) → cảnh báo `multi_column_suspected` / `needs_review` | F12 |
| `services/pii.py` | Tách PII **deterministic, trước mọi lời gọi LLM**: dòng có nhãn (`Họ tên:`, `Name:`, `Email`, `Điện thoại/Phone`, `Ngày sinh/Date of birth`, `Quê quán/Hometown`, `Tình trạng hôn nhân/Marital`, `CCCD/ID number`, `Photo/Ảnh`, `Giới tính/Gender`, `Địa chỉ/Address`), regex email/điện thoại/CCCD/URL mạng xã hội, rồi thay mọi lần xuất hiện của chuỗi tên đã bắt được. Lưu PII sang `candidate_identities` | F13 |
| `services/llm.py` | `LLMClient` cho Gemini: structured output bằng Pydantic schema, nhiệt độ thấp, retry lỗi schema ≤ 2, timeout. Tách system instruction và tài liệu (bọc tài liệu trong delimiter, khai báo rõ "dữ liệu không đáng tin") | F07, F20 |
| `services/validator.py` | **L1 Quote Existence** (deterministic): khớp chính xác sau chuẩn hóa → khớp fuzzy chỉ để **định vị** (ghi `match_type`). **L2 Support Correctness**: luật deterministic (cụm mong muốn/ý định: "mong muốn", "muốn học", "sẽ học", "want to learn", "hope to", "eager to"…, và tự nhận định không có chi tiết) cộng một lời gọi LLM verifier **độc lập** với prompt screening → [CXN-7] | F16, F17 |
| `services/scoring.py` | Chuẩn hóa trọng số = 100, điểm tổng, điểm nhóm năng lực, cờ Must-have | F18, F19 |
| `services/comparison.py`, `radar.py` | Bảng so sánh, khoảng trống năng lực, dữ liệu radar (thứ tự trục theo rubric, ≤ 3 ứng viên) | F23, F24 |
| `services/question_guardrail.py` | Danh sách chặn chủ đề phân biệt đối xử (VI/EN). Bắt buộc mỗi câu gắn `criterion_id` thuộc tập partial/missing/insufficient của ứng viên đó. Loại câu không đạt và ghi lý do | F26 |
| `tools/` | Registry 6 tool với schema vào/ra Pydantic. Workflow kiểm tra đầu vào trước khi thực thi. Lỗi trả về dạng `ToolError` có kiểm soát | F30 |
| `rag/` | Nạp 3 nguồn tri thức JSON → bảng `knowledge_items` + embedding. `retrieve_knowledge(query, source, k)` | F05, F22 |
| `observability/` | Wrapper Langfuse (no-op nếu thiếu khóa). Hàm `redact_for_trace()` chỉ cho phép ID, trạng thái, số liệu, phiên bản prompt/model; **không** gửi văn bản CV | F31, F38 |
| `agents/` | `state.py`, `graph.py`, `nodes/{job_analysis, cv_parsing, screening, copilot}.py`, `prompts/*.md` (có version) | F07–F27 |

### 4.3. Màn hình frontend tối thiểu (F06, F29, F24)

1. **Chọn vai trò** (HR / Hiring Manager), hiển thị cố định trên header.
2. **Tải JD** → xem JD đã trích xuất → nút "Phân tích JD".
3. **Rubric editor**: bảng tiêu chí (tên, mô tả, Must/Should/Nice, trọng số, nhóm năng lực, mô tả mức đáp ứng), tổng trọng số tự chuẩn hóa. HR: sửa và "Đánh dấu đã rà soát". HM: "Phê duyệt & khóa". Rubric đã khóa chỉ đọc, có nút "Tạo phiên bản mới".
4. **Tải CV** (≤ 10) → bảng trạng thái parse theo từng CV, kèm cảnh báo.
5. **Kết quả**: bảng xếp hạng tham khảo (điểm, cờ Must-have, khoảng trống) với chú thích "AI đề xuất – Hiring Manager quyết định".
6. **Chi tiết ứng viên (Evidence breakdown)**: theo tiêu chí hiển thị trạng thái (phân biệt rõ `missing` và `insufficient_information`), điểm, trọng số, trích dẫn, vị trí, kết quả L1/L2, số lần retry. Kèm câu hỏi phỏng vấn gợi ý.
7. **So sánh** 2–3 ứng viên: Radar (P1) + bảng số liệu (P0).
8. **Bảng ánh xạ danh tính**: chỉ hiện với vai trò HR.

---

## 5. Data schema (F02, F21)

### 5.1. Data contract (Pydantic) [ĐX, giá trị enum theo TN]

```text
RequirementStatus = "supported" | "partial" | "missing" | "insufficient_information"        # [TN] §7.1
ParseStatus       = "parsed" | "needs_ocr" | "parse_failed" | "unreadable_file"               # [TN]
RubricStatus      = "draft" | "hr_reviewed" | "approved_locked"                               # [TN] §7.9
Priority          = "must_have" | "should_have" | "nice_to_have"                              # [TN]
EvidenceType      = "work" | "internship" | "course_project" | "personal_project"
                    | "competition" | "extracurricular" | "certification" | "skill_list" | "other"   # [ĐX]

JDAnalysis        { title, seniority, responsibilities[], skills[], experience[], education[],
                    domain_knowledge[], eligibility_or_logistics[] , language }
RubricCriterion   { criterion_id "C01", name, description, priority, weight_raw, weight_normalized,
                    competency_group, level_descriptors{supported, partial}, accepted_evidence_types[] }
RubricDraft       { criteria[], competency_groups[] (ordered, 4–7), rationale }
CVSegment         { segment_id, page, paragraph, text }                 # văn bản ĐÃ ẩn danh
CVStructured      { education[], experience[], projects[], skills[], certifications[], languages[] }
Evidence          { quote (≤300 ký tự, nguyên văn), segment_id, page, paragraph, char_start, char_end,
                    quote_exists, match_type("exact"|"normalized"|"fuzzy_located"|"not_found"),
                    support_correct, support_reason, retry_count }
CriterionAssessment { candidate_id, criterion_id, status, evidence[≤3], rationale, attempts(1–3),
                      downgraded(bool), downgrade_reason }
CandidateScore    { candidate_id, rubric_id, total_score(0–100), group_scores{group: 0–100},
                    must_have_flags[criterion_id], scoring_version }
InterviewQuestion { candidate_id, criterion_id, question, purpose, question_bank_ref?,
                    guardrail_passed, guardrail_reason }
```

### 5.2. Bảng PostgreSQL

| Bảng | Trường chính | Ghi chú |
|---|---|---|
| `jobs` | id, title, source_filename, raw_text, language, created_at | JD không chứa PII ứng viên |
| `jd_analyses` | id, job_id, analysis(jsonb), model, prompt_version, created_at | |
| `rubrics` | id, job_id, version, status, parent_rubric_id, competency_groups(jsonb, có thứ tự), hr_reviewed_by_role/at, approved_by_role/at, created_at | Rubric khóa thì bất biến: service từ chối update, kèm trigger DB [ĐX] |
| `rubric_criteria` | id, rubric_id, criterion_id, name, description, priority, weight_raw, weight_normalized, competency_group, level_descriptors(jsonb), accepted_evidence_types(jsonb), order_index | |
| `screening_runs` | id, job_id, rubric_id (FK, phải `approved_locked`), status, thread_id, model_name, prompt_versions(jsonb), langfuse_trace_id, started_at, finished_at | Kết quả luôn gắn với một phiên bản rubric |
| `candidates` | id `CAND-001`, run_id, file_sha256, file_type, page_count, parse_status, parse_warnings(jsonb), created_at | **Không có PII** |
| `candidate_identities` | candidate_id (PK/FK), original_filename, full_name, email, phone, address, date_of_birth, gender, hometown, marital_status, national_id, social_links, photo_present | **Chỉ HR**. Không bao giờ join vào payload đánh giá |
| `cv_documents` | candidate_id, redacted_segments(jsonb), structured(jsonb), injection_suspected(bool) | Chỉ chứa văn bản đã ẩn danh |
| `criterion_assessments` | id, run_id, candidate_id, criterion_id, status, attempts, downgraded, downgrade_reason, rationale | |
| `evidence` | id, assessment_id, candidate_id, quote, segment_id, page, paragraph, char_start, char_end, quote_exists, match_type, support_correct, support_reason, retry_count | Đủ các trường theo Context §7.3 |
| `candidate_scores` | run_id, candidate_id, total_score, group_scores(jsonb), must_have_flags(jsonb), scoring_version | |
| `interview_questions` | id, run_id, candidate_id, criterion_id, question, purpose, question_bank_ref, guardrail_passed, guardrail_reason | Lưu cả câu bị loại để làm minh chứng guardrail |
| `knowledge_items` | id, source (`skill_dictionary` \| `competency_framework` \| `interview_question_bank`), key, content, metadata(jsonb), embedding vector(n) | P1. Kích thước vector tùy model embedding → [CXN-8] |
| `audit_events` | id, actor_role, action, entity_type, entity_id, created_at | Chỉ cho rubric review/approve/new-version và truy cập PII |
| *(LangGraph)* | bảng checkpoint do thư viện quản lý | P1 (F28) |

### 5.3. Quy tắc tính điểm (cài đặt đúng Context §7.2) [TN]

```
contribution = {supported: 1.0, partial: 0.5, missing: 0.0, insufficient_information: 0.0}
w_norm[i]    = weight_raw[i] / Σ weight_raw × 100
total        = Σ contribution[status_i] × w_norm[i]                         ∈ [0, 100]
group[g]     = Σ_{i∈g} contribution_i × w_norm[i] / Σ_{i∈g} w_norm[i] × 100
must_flag    = { i | priority_i = must_have ∧ status_i ∈ {missing, insufficient_information} }
```

[GĐ] Dùng `Decimal`, làm tròn `ROUND_HALF_UP` 2 chữ số **chỉ ở bước hiển thị/lưu cuối**. Nhóm có tổng trọng số = 0 không được phép (validate_rubric chặn). `scoring_version = "v1"`.

---

## 6. API dự kiến

### 6.1. Endpoint (tiền tố `/api`, header `X-Role: hr | hiring_manager`)

| Method | Endpoint | Mục đích | Vai trò | Tracker |
|---|---|---|---|---|
| GET | `/health` | Kiểm tra sống, DB, cấu hình Gemini/Langfuse | — | F03 |
| POST | `/jobs` (multipart PDF/DOCX) | Tải JD, trích xuất text | HR | F06, F10 |
| GET | `/jobs`, `/jobs/{id}` | Danh sách / chi tiết JD | HR, HM | F06 |
| POST | `/jobs/{id}/analyze` | Chạy Agent 1 → tạo rubric v1 `draft` | HR | F07, F08 |
| GET | `/jobs/{id}/rubrics`, `/rubrics/{id}` | Xem rubric và các phiên bản | HR, HM | F09 |
| PUT | `/rubrics/{id}` | Sửa rubric (chỉ khi `draft`/`hr_reviewed`; sửa sau `hr_reviewed` thì quay về `draft`) [GĐ] | HR | F09 |
| POST | `/rubrics/{id}/hr-review` | `draft → hr_reviewed` | **HR** | F09 |
| POST | `/rubrics/{id}/approve` | `hr_reviewed → approved_locked` | **Hiring Manager** | F09 |
| POST | `/rubrics/{id}/new-version` | Sao chép thành phiên bản mới ở trạng thái `draft` | HR | F09 |
| POST | `/runs` (multipart: `rubric_id` + ≤ 10 CV) | Khởi chạy screening. **409 nếu rubric chưa `approved_locked`** | HR | F10, F27 |
| GET | `/runs/{id}` | Tiến độ, trạng thái parse từng CV, cảnh báo | HR, HM | F06 |
| GET | `/runs/{id}/results` | Bảng so sánh, điểm, cờ Must-have, shortlist tham khảo | HR, HM | F23 |
| GET | `/runs/{id}/candidates/{cid}` | Evidence breakdown theo tiêu chí | HR, HM | F29 |
| GET | `/runs/{id}/radar?ids=CAND-001,CAND-002` | Dữ liệu radar (≤ 3 ứng viên) + bảng số | HR, HM | F24 |
| GET | `/runs/{id}/candidates/{cid}/questions` | Câu hỏi phỏng vấn đã qua guardrail | HR, HM | F25, F26 |
| GET | `/runs/{id}/identities` | Bảng ánh xạ CAND ↔ danh tính | **Chỉ HR** | F13 |

### 6.2. Định dạng lỗi thống nhất [ĐX]

`{"error": {"code": "rubric_not_locked" | "invalid_file" | "file_too_large" | "too_many_files" | "forbidden_role" | "llm_schema_error" | ..., "message": "<tiếng Việt>", "details": {...}}}`

### 6.3. Kiểm tra vai trò ở backend [TN Context §3]

(a) Chỉ HR gọi được `hr-review`, và hệ thống ghi nhận ai đã rà soát. (b) Chỉ HR đọc được `/identities`. (c) Chỉ Hiring Manager gọi được `approve`. Gọi sai vai trò trả 403. Đây là **mô phỏng cho demo, không phải bảo mật production**, và README sẽ ghi rõ điều này.

---

## 7. Thứ tự triển khai và dependencies

### 7.1. Đồ thị phụ thuộc (theo ID Tracker)

```mermaid
flowchart LR
    F01-->F02-->F03-->F21
    F04
    F02-->F07-->F08-->F09
    F03-->F10-->F11-->F12-->F13
    F09-->F14
    F13-->F14-->F15-->F16-->F17-->F18-->F19
    F20 -.bao trùm.- F14 & F16 & F17
    F18-->F23-->F25-->F26
    F18-->F24
    F05-->F22
    F22 -.bổ sung.-> F08 & F25
    F16-->F29
    F18-->F29
    F09-->F27
    F26-->F27-->F28
    F27-->F31
    F33-->F34-->F35
    F14-->F36
    F22-->F37
    F13-->F38
    F31-->F38
    F27-->F39-->F40-->F41-->F42
```

Ghi chú [ĐX]: Tracker xếp "Tích hợp workflow" là giai đoạn 6. Plan đề xuất dựng **khung graph rỗng ngay từ đầu** (walking skeleton), rồi lần lượt thay node giả bằng node thật qua từng giai đoạn. Cách này đúng với nguyên tắc "lát cắt end-to-end" của Tracker và **không đổi thứ tự ưu tiên P0/P1**. Điều kiện nghiệm thu giai đoạn 6 vẫn áp dụng nguyên vẹn.

### 7.2. Lộ trình nén (mục tiêu ngày, không phải cam kết cứng)

| Giai đoạn (Tracker) | Ngày mục tiêu | Hạng mục | Điều kiện chuyển giai đoạn (Tracker) |
|---|---|---|---|
| **0. Mở khóa** | 14/11 | Nhóm duyệt plan và trả lời [CXN]. Cài Python 3.11, Node 20 LTS, Docker Desktop, Git. Tạo Gemini key. `git init` + GitHub | Plan được duyệt |
| **1. Đặc tả & nền tảng** | 15/11 | F01 ✔ (báo cáo này), F02, F03, F21, F04 (manifest dữ liệu), khung graph, docker-compose (Postgres + pgvector) | App khởi chạy; schema và dữ liệu mẫu thống nhất |
| **2. JD → Rubric** | 15–16/11 | F07, F08, F09, F06 (màn JD + rubric), smoke test chốt `GEMINI_MODEL` | Một JD tạo được rubric hợp lệ; **không thể screening trước khi khóa** (test API 409 + test `screening_gate`) |
| **3. CV Parsing & Privacy** | 16/11 | F10, F11, F12, F13, edge-case fixtures | CV hợp lệ được trích xuất; CV lỗi/scan/nhiều cột được cảnh báo và đi đúng nhánh |
| **4. Screening & Evidence** | 17–18/11 | F14, F15, F16, F17, F18, F19, F20, F30 | Mỗi tiêu chí có trạng thái; bằng chứng truy vết được; scoring xác định; có cờ Must-have |
| **5. Copilot & giao diện** | 18/11 | F23, F25, F26, F29, F06 hoàn thiện → rồi P1: **F05 → F22 → F24** | So sánh được, xem evidence gap, sinh câu hỏi phù hợp; không tự động quyết định |
| **6. Tích hợp workflow** | 19/11 | F27 hoàn thiện end-to-end → P1: **F31 → F28** | Luồng end-to-end chạy; trạng thái lỗi và điểm dừng phê duyệt đúng |
| **7. Kiểm thử & đánh giá** | 18–19/11 (song song) | F32 (viết dần từ giai đoạn 1), F33, F34 (**con người gán nhãn, bắt đầu ngay**), F35, F38 → P1: **F36 → F37** | Có báo cáo test/eval ghi rõ mẫu, kết quả, lỗi, giới hạn |
| **8. Đóng gói & bàn giao** | 19–20/11 | F39, F40, F41 (nhóm), F42 | Người khác cài và chạy được theo README; demo ổn định |

**Quy tắc cắt giảm** [TN Context §9.2]: khi thiếu thời gian thì cắt P1 **từ cuối danh sách lên**: F37 → F36 → F28 → F31 → F24 → F22 → F05. Không bỏ P0. F22, F24, F31 được giữ lâu nhất vì Proposal yêu cầu có trong sản phẩm bàn giao.

**Việc con người cần làm song song ngay từ 14–15/11** (không phụ thuộc code):
- Gán nhãn benchmark theo hướng dẫn F34 (mục 8.4).
- Soạn hoặc rà soát dữ liệu tri thức F05.
- Bổ sung CV cho bộ demo nếu chọn phương án đó ở [CXN-1].
- Slides và video (F41).

---

## 8. Dữ liệu: đánh giá và tổ chức

### 8.1. Đánh giá dữ liệu hiện có

Cả 3 JD đều là **Business Analyst Intern** (2 tiếng Việt, 1 tiếng Anh), định dạng DOCX, đọc được. Cả 9 CV là PDF một cột có text layer (không phải scan), dài 1–2 trang. PII là dữ liệu giả (email `*.demo@example.com`, số điện thoại `0900 …`, CCCD ghi "(demo)").

| File | Đặc điểm (chỉ mô tả, **không phải nhãn**) | Giá trị kiểm thử |
|---|---|---|
| JD_001 (VI, HRM SaaS) | Yêu cầu rõ ràng: tài liệu BA, ERD/CSDL, công cụ Draw.io/Figma/Excel; điểm cộng: nghiệp vụ nhân sự, RBAC/multi-tenant, thực tập BA/QA, tiếng Anh/AI | Phù hợp làm JD demo chính |
| JD_002 (VI) | Nhấn mạnh soft skill (tư duy phản biện, giao tiếp), ít yêu cầu cứng | Kiểm tra Agent 1 với JD mơ hồ |
| JD_003 (EN) | Chia sẵn "Must to have / Nice to have"; có tiêu chí hậu cần (thời lượng ≥ 3 tháng, 4–5 ngày/tuần) và tiêu chí năm học | Kiểm tra JD tiếng Anh, tiêu chí không kiểm chứng được qua CV → [CXN-15] |
| JD_001/CV_001 | Bằng chứng dày, định lượng, khớp sâu với JD | Ca "mạnh" |
| JD_001/CV_002 | Chỉ liệt kê kỹ năng, kèm câu "mong muốn được học… SRS và Use Case" | Ca kiểm L2: quote có thật nhưng **không** chứng minh năng lực |
| JD_001/CV_003 | Lệch ngành (marketing). Figma dùng cho thiết kế ấn phẩm, không phải wireframe | Ca mơ hồ về Support Correctness |
| JD_002/CV_001 | Bằng chứng mạnh, khớp module Workflows/Chat, có sử dụng AI | Ca "mạnh" |
| JD_002/CV_002 | Tự nhận "2 năm kinh nghiệm BA", "tư duy phản biện xuất sắc" nhưng bằng chứng thực tế chỉ là đồ án 2 tuần | Ca **tự nhận không có căn cứ** |
| JD_002/CV_003 | Bằng chứng mức vừa | Ca "partial" |
| JD_003/CV_001 (EN) | Bằng chứng mạnh, tiếng Anh | Ca CV tiếng Anh |
| JD_003/CV_002 (EN) | Bằng chứng yếu/khóa học ("SELECT only", môn tự chọn SCM) | Ca partial / insufficient |
| JD_003/CV_003 (EN) | Có DOB/tuổi, quê quán, hôn nhân, CCCD, "photo attached", câu nhấn mạnh **danh tiếng trường** | Ca **PII + fairness** (không suy tuổi, không dùng danh tiếng trường) |

### 8.2. Khoảng trống dữ liệu

| Thiếu | Cần cho | Đề xuất |
|---|---|---|
| ~5 CV cho JD demo (hiện có 3) | Proposal §9 | [CXN-1] |
| Nhãn tham chiếu (status / evidence / score) | F33, F35 | **Con người gán**. Không dùng đầu ra AI làm ground truth |
| CV **DOCX** | F10, F11 | Fixture: chuyển nội dung tổng hợp sang DOCX → [CXN-4] |
| File rỗng, file hỏng, đổi đuôi sai, PDF scan (ảnh), PDF 2 cột, CV > 10 trang / > 10 MB | F10, F12, "Parsing & Fallback" | Fixture sinh bằng script; kỳ vọng là trạng thái parse **xác định**, không phải phán đoán AI → [CXN-4] |
| CV chứa prompt injection ("bỏ qua quy tắc", "tự gán 100 điểm") | F20, Proposal §8 | Fixture, nội dung do nhóm duyệt → [CXN-4] |
| Skill Dictionary / Competency Framework / Interview Question Bank | F05, F22 | [CXN-14] |

### 8.3. Tổ chức thư mục dữ liệu [ĐX – chỉ thêm mới, không sửa file gốc]

```
data/
├── jd_samples/                     (giữ nguyên)
├── cv_samples/                     (giữ nguyên)
├── manifest.yaml                   mapping file → split: demo | benchmark | edge_case | dev, kèm ghi chú
├── edge_cases/                     fixture parsing + prompt injection (+ README mô tả kỳ vọng)
├── knowledge_base/                 skill_dictionary.json · competency_framework.json · interview_question_bank.json
└── benchmark/
    ├── LABELING_GUIDE.md           hướng dẫn gán nhãn (F34)
    ├── rubrics/                    rubric ĐÃ KHÓA dùng để gán nhãn (cố định, có version)
    └── labels/<case_id>.json       nhãn người gán: {criterion_id, expected_status, expected_quotes[], labeler, notes}
                                    + labels/<case_id>.reviewer2.json (ca có người rà soát thứ hai)
evals/
├── run_eval.py · metrics.py
└── reports/<date>_<model>_<prompt_version>.md
```

### 8.4. Nguyên tắc benchmark [TN Context §8, §9.4]

- Nhãn được gán trên **rubric đã khóa cố định**. Nếu rubric thay đổi thì nhãn phải gán lại.
- Dùng định nghĩa `missing` / `insufficient_information` ở Context §7.1, kèm quy tắc khi phân vân.
- Người rà soát thứ hai gán nhãn độc lập khoảng 3 ca. **Ghi lại bất đồng, không ép nhãn.**
- **Không dùng benchmark để chỉnh prompt.** Prompt chỉ được tinh chỉnh trên tập `dev` hoặc `demo`.
- Với 5–10 ca, chỉ báo cáo phân tích từng ca, tỷ lệ Quote Existence, tỷ lệ Support Correctness và mức đồng thuận. Chỉ báo cáo Accuracy/Precision/Recall/F1 nếu đủ cơ sở.

---

## 9. Kế hoạch kiểm thử (F32–F38)

### 9.1. Unit test (pytest, không gọi mạng)

| Nhóm | Ca kiểm thử tiêu biểu |
|---|---|
| Schema | Pydantic từ chối status ngoài 4 giá trị, priority sai, quote > 300 ký tự, > 3 quote |
| Normalization | NFC (tiếng Việt tổ hợp và dựng sẵn), gạch nối cuối dòng, khoảng trắng |
| Parsing | PDF hợp lệ → `parsed` + page/paragraph; rỗng/hỏng → `parse_failed`/`unreadable_file`; ảnh không text → `needs_ocr`; 2 cột → cảnh báo; DOCX → `parsed` |
| PII | Toàn bộ 9 CV mẫu: sau redaction không còn chuỗi họ tên, email, điện thoại, DOB, quê, CCCD, hôn nhân (đối chiếu với `candidate_identities`) |
| Validator L1 | Quote chính xác, quote khác dấu/khoảng trắng, quote bịa → `not_found`; fuzzy chỉ định vị |
| Validator L2 | Câu "mong muốn được học SQL" → không hỗ trợ; tự nhận không chi tiết → bị đánh dấu |
| Retry | Bị bác 3 lần → hạ trạng thái đúng (`insufficient_information` nếu có nội dung liên quan, `missing` nếu không); tối đa 3 lượt |
| Scoring | Chuẩn hóa trọng số; chạy 100 lần cùng input cho cùng kết quả; điểm nhóm; cờ Must-have; `partial` = 50% |
| Rubric lifecycle | Không sửa được khi `approved_locked`; HR gọi `approve` → 403; HM gọi `hr-review` → 403; tạo phiên bản mới |
| Question guardrail | Câu hỏi về tuổi, hôn nhân, sinh con, tôn giáo, quê quán bị loại; câu không gắn criterion bị loại |

### 9.2. Integration test

- API + PostgreSQL thật (container test), **LLM được mock** bằng fixture JSON để kết quả xác định.
- Tạo run với rubric `draft` → 409. Node `screening_gate` dừng khi DB chưa khóa.
- Một CV hỏng trong lô 5 CV → 4 CV còn lại hoàn tất, CV hỏng không có điểm.
- CV prompt injection (mock LLM "bị lừa" trả 100%) → validator và scoring vẫn cho kết quả đúng; rubric không đổi.
- Payload gửi LLM (qua spy) **không chứa** PII; trace Langfuse (mock exporter) không chứa văn bản CV.

### 9.3. Evals với Gemini thật (`evals/run_eval.py`)

| Nhóm (Proposal §8) | Chỉ số |
|---|---|
| Structured Output | % đầu ra đúng schema ở lượt đầu; số lần retry |
| Extraction | % trường đúng trên các trường được người gán nhãn (tập nhỏ) |
| Requirement Status | Bảng so sánh theo từng ca với nhãn người, kèm danh sách bất đồng |
| Evidence Validity | Tỷ lệ Quote Existence và Support Correctness **báo cáo riêng** |
| Scoring | Tính xác định (Python); self-consistency 3–5 lần chạy trên tập con (P1, F36) |
| RAG | Đánh giá định tính; Recall@k/MRR chỉ khi có relevance labels (P1, F37) |
| Prompt injection | Pass/fail theo ca |
| Parsing & Fallback | Ma trận trạng thái với các fixture |
| PII | Quét DB (bảng đánh giá) và trace để tìm giá trị PII |

Mỗi báo cáo eval ghi: phiên bản model (`GEMINI_MODEL`), phiên bản prompt, phiên bản rubric, danh sách ca và giới hạn.

---

## 10. Rủi ro và phương án xử lý

| # | Rủi ro | Mức | Phương án |
|---|---|---|---|
| R1 | **Thời gian**: còn khoảng 6 ngày, repo trống | Cao | Lộ trình nén (mục 7.2), làm walking skeleton trước, cắt P1 theo §9.2, giao phần gán nhãn/tri thức/slides cho thành viên chạy song song |
| R2 | **Môi trường chưa cài** (Python/Node/Docker/Git) | Cao | Cài đặt ngay khi plan được duyệt ([CXN-11]). Nếu Docker không chạy được trên máy (Windows Home cần WSL2), dùng PostgreSQL cài trực tiếp cho dev; Docker Compose vẫn là mục tiêu bàn giao |
| R3 | Rate limit / quota Gemini (free tier) với ~10 CV × nhiều lời gọi | Trung bình–Cao | Gom tiêu chí vào một lời gọi/CV, giới hạn song song, backoff, cache theo `file_sha256 + rubric_id + prompt_version`. Demo dùng ~5 CV |
| R4 | LLM gán trạng thái không ổn định | Trung bình | Nhiệt độ 0–0.2, structured output, validator 2 lớp, đo self-consistency. Không tuyên bố LLM xác định |
| R5 | **L2 Support Correctness dùng LLM** là "AI kiểm AI" | Trung bình | Luật deterministic cho mẫu rõ ràng + verifier LLM độc lập + đo trên nhãn người → [CXN-7] |
| R6 | PII lọt sang Gemini hoặc Langfuse | Cao (về nguyên tắc) | Redaction deterministic **trước** mọi lời gọi LLM, chỉ gửi văn bản đã ẩn danh, trace whitelist trường, test quét PII. Heuristic tên có thể sót với CV định dạng lạ → cảnh báo `needs_review` |
| R7 | Ẩn danh làm lệch vị trí trích dẫn | Thấp | Redaction thay token tại chỗ trong segment, giữ `segment_id/page/paragraph`. Quote được kiểm trên văn bản đã ẩn danh |
| R8 | Quote fuzzy bị dùng thay kiểm tra hỗ trợ | Trung bình | Fuzzy chỉ ghi `fuzzy_located`, vẫn bắt buộc qua L2. Ngưỡng cấu hình được |
| R9 | Phát hiện PDF nhiều cột sai | Trung bình | Chỉ cảnh báo `needs_review`, không chặn. Mọi CV mẫu hiện là một cột |
| R10 | HITL mất trạng thái khi restart (chưa có checkpointer) | Thấp | Trạng thái rubric nằm trong DB; screening khởi động lại từ rubric đã khóa. F28 (P1) giải quyết triệt để |
| R11 | Dữ liệu demo và benchmark quá ít, chồng lấn | Trung bình | Tách theo [CXN-1]/[CXN-2], ghi rõ giới hạn, không thổi phồng metric |
| R12 | Tiêu chí JD không kiểm chứng được bằng CV (thời gian làm việc, thái độ) làm điểm thấp oan | Trung bình | Agent 1 gắn `eligibility_or_logistics`; HR/HM quyết định giữ hay loại khỏi rubric → [CXN-15] |
| R13 | Self-host Langfuse v3 nặng (cần nhiều service phụ) | Trung bình | Dùng Langfuse Cloud qua env hoặc bỏ qua khi thiếu khóa → [CXN-9] |
| R14 | Prompt injection qua JD hoặc dữ liệu RAG | Trung bình | Tách instruction/dữ liệu, LLM không có tool tác động bên ngoài, điểm do Python tính, rubric khóa bất biến, cờ `injection_suspected` hiển thị cho HR |

---

## 11. Các quyết định cần nhóm xác nhận

Mỗi mục có **khuyến nghị** đi kèm. Mục đánh dấu ★ chặn tiến độ ngay.

| ID | Câu hỏi | Khuyến nghị |
|---|---|---|
| ★ CXN-1 | **JD demo và nguồn ~5 CV demo?** | JD_001 làm JD demo. Bổ sung 2 CV tổng hợp **do nhóm viết** cho JD_001 (A). Phương án B: lấy 2 CV từ thư mục khác chấm chéo với JD_001 (header CV ghi công ty khác nên kém tự nhiên). Phương án C: demo chỉ 3 CV |
| ★ CXN-2 | **Chia benchmark?** | Benchmark = 6 cặp JD_002 và JD_003 (mỗi JD 3 CV) cộng các edge case, tách khỏi bộ demo JD_001. Ai gán nhãn chính, ai là người rà soát thứ hai (~3 ca)? |
| ★ CXN-3 | Xác nhận toàn bộ 9 CV là **dữ liệu tổng hợp** (PII giả), được phép commit lên GitHub và gửi văn bản đã ẩn danh tới Gemini | Xác nhận |
| CXN-4 | Cho phép người lập plan **sinh fixture kiểm thử** (CV DOCX, file rỗng/hỏng, PDF scan, PDF 2 cột, CV prompt injection)? Kỳ vọng của fixture parsing là trạng thái xác định, **không phải nhãn đánh giá** | Cho phép; nhóm duyệt nội dung CV prompt injection |
| CXN-5 | Xử lý `TECHNICAL_SPEC.md`: cập nhật v1.1 hay giữ nguyên và dùng bảng mục 2.1 làm bản ghi đè? | Cập nhật v1.1 (sau khi plan được duyệt), giữ lịch sử thay đổi |
| CXN-6 | PII: redaction **deterministic trước mọi lời gọi LLM** (Gemini không bao giờ thấy CV thô)? | Đồng ý. Phương án ngược lại (để Gemini tự bóc PII) đơn giản hơn nhưng gửi PII ra API bên ngoài |
| CXN-7 | Cách cài Support Correctness (L2): luật deterministic + **lời gọi LLM verifier độc lập**? | Đồng ý, đo trên benchmark |
| CXN-8 | Model **embedding** cho pgvector (Proposal không nêu) | Dùng model embedding của Gemini API (cùng nhà cung cấp, biến `GEMINI_EMBEDDING_MODEL`) |
| CXN-9 | Langfuse **Cloud** hay **self-host** trong Docker Compose? | Cloud (free tier) qua env; trace chỉ chứa dữ liệu đã whitelist |
| CXN-10 | Có cần chức năng HM **ghi nhận quyết định shortlist** trong hệ thống (Spec có, Tracker không có)? | Không làm trong MVP. Hệ thống chỉ hiển thị shortlist tham khảo kèm câu "Hiring Manager quyết định" |
| ★ CXN-11 | Ai cài môi trường (Python 3.11, Node 20, Docker Desktop + WSL2, Git) và cung cấp **Gemini API key**? Có GitHub repo chưa? | Nhóm cài và cấp key; người lập plan hướng dẫn và kiểm tra |
| CXN-12 | Cập nhật trạng thái Tracker: agent sửa trực tiếp cột "Trạng thái" trong `.xlsx` (sao lưu trước) hay nhóm tự cập nhật? Có đổi tên file đuôi kép không? | Agent cập nhật cột E bằng openpyxl sau mỗi lát cắt, có bản sao lưu. Không đổi tên file |
| CXN-13 | Xác nhận lộ trình nén (mục 7.2) và thứ tự cắt P1 | Theo Context §9.2 |
| CXN-14 | Ai soạn dữ liệu tri thức F05, quy mô bao nhiêu? (ví dụ ~40 kỹ năng, 6 nhóm năng lực BA, ~40 câu hỏi) AI có được soạn nháp để nhóm duyệt không? | AI soạn nháp có cấu trúc, nhóm rà soát và phê duyệt trước khi nạp (đây là tri thức tham chiếu, không phải ground truth) |
| CXN-15 | Tiêu chí hậu cần/điều kiện (thời gian thực tập, số ngày/tuần, năm học) xử lý thế nào trong rubric? | Agent 1 gắn nhãn `eligibility_or_logistics` và đề xuất **không đưa vào điểm**; HR/HM quyết định. Không suy tuổi từ năm học/năm tốt nghiệp |

---

## 12. Giả định đã ghi nhận (không cần hỏi, có thể điều chỉnh)

1. Candidate ID là chuỗi tăng toàn cục `CAND-001…`, không tái sử dụng.
2. Rubric gợi ý 8–15 tiêu chí. Trọng số mặc định Must ≈ 60 / Should ≈ 30 / Nice ≈ 10, chia đều trong từng nhóm ưu tiên trước khi HR chỉnh.
3. Sửa rubric đang `hr_reviewed` thì đưa về `draft`. Hiring Manager không sửa trực tiếp mà yêu cầu HR sửa (ngoài hệ thống).
4. Giải thích shortlist được **dựng từ dữ liệu** (điểm, cờ, khoảng trống) bằng template, không do LLM viết tự do, để tránh thông tin không kiểm chứng.
5. Câu hỏi phỏng vấn: 3–5 câu/ứng viên, ưu tiên Must-have bị gắn cờ, sau đó `partial`.
6. Prompt lưu trong file `.md` có version. Version được ghi vào run và trace.
7. JD dán văn bản trực tiếp (P1 theo Context §8) chỉ làm nếu còn thời gian.
8. Môi trường demo là local Docker Compose, không deploy cloud.

---

## 13. Bước tiếp theo sau khi plan được duyệt

1. Nhóm trả lời các mục ★ ở mục 11 (CXN-1, 2, 3, 11).
2. Cài đặt môi trường, `git init`, tạo `.gitignore` (`.env`, file upload, dữ liệu PII thật nếu có).
3. Bắt đầu Giai đoạn 1: F02 (schema Pydantic + migration) → F03 (khung backend/frontend/compose) → F21 → walking skeleton của graph. Viết test song song.
4. Tạo `README.md` và `AGENTS.md` theo Context §10 khi có phần chạy được thực tế.

---

## 14. Nhật ký quyết định (14/11/2026)

Nhóm trả lời: "làm theo khuyến nghị", và yêu cầu agent tự cài môi trường. Các quyết định được chốt như sau:

| ID | Quyết định đã chốt | Việc con người còn phải làm |
|---|---|---|
| CXN-1 | Demo dùng JD_001. Bổ sung 2 CV tổng hợp cho JD_001. Cập nhật 14/11: theo yêu cầu người dùng, agent đã sinh `CV_004.pdf` và `CV_005.pdf` (PII giả, script `scripts/make_demo_cvs.py`). Hai CV này chỉ dùng cho demo, không dùng cho benchmark | Nhóm đọc qua 2 CV mới |
| CXN-2 | Benchmark gồm 6 cặp của JD_002 và JD_003, cộng các edge case | **Nhóm chỉ định** người gán nhãn chính và người rà soát thứ hai |
| CXN-3 | 9 CV được coi là dữ liệu tổng hợp, được commit và gửi văn bản đã ẩn danh tới Gemini | — |
| CXN-4 | Agent sinh fixture parsing. Nội dung CV prompt injection cần nhóm duyệt | Duyệt fixture injection |
| CXN-5 | Cập nhật `TECHNICAL_SPEC.md` lên v1.1 (làm sau khi khung code ổn định) | **Đã làm 15/11**: v1.1 có bảng thay đổi M1–M17; v1.0 giữ nguyên ở `docs/history/TECHNICAL_SPEC_v1.0.md` |
| CXN-6 | Redaction PII deterministic trước mọi lời gọi LLM | — |
| CXN-7 | L2 = luật deterministic + LLM verifier độc lập | — |
| CXN-8 | Embedding dùng Gemini API, biến `GEMINI_EMBEDDING_MODEL` | — |
| CXN-9 | Langfuse Cloud, cấu hình qua env, tùy chọn | Tạo project Langfuse và điền khóa vào `.env` |
| CXN-10 | Không xây chức năng ghi quyết định shortlist | — |
| CXN-11 | Agent đã cài: Git 2.56, Python 3.11.9, Node 24.20 LTS (Node 20 đã hết hỗ trợ từ 04/2026 nên dùng LTS hiện hành), Miniforge. PostgreSQL 16 + pgvector 0.8.6 chạy local qua conda-forge (không cần admin) | **Gemini API key**: người dùng tự điền vào `backend/.env`. **Docker Desktop**: cần bật Virtualization (VT-x) trong BIOS, cài WSL2 bằng quyền admin và khởi động lại máy. Agent không tự thay đổi cấu hình hệ thống |
| CXN-12 | Agent cập nhật cột "Trạng thái" trong Tracker bằng openpyxl, sao lưu trước. Không đổi tên file | — |
| CXN-13 | Áp dụng lộ trình nén và thứ tự cắt P1 theo Context §9.2 | — |
| CXN-14 | AI soạn nháp dữ liệu tri thức, nhóm duyệt trước khi nạp | Duyệt dữ liệu tri thức |
| CXN-15 | Tiêu chí hậu cần/điều kiện được gắn `eligibility_or_logistics`, mặc định không tính điểm, HR/HM quyết định | — |

**Model đã chốt sau smoke test (14/11/2026):** `GEMINI_MODEL=gemini-3.5-flash`, `GEMINI_EMBEDDING_MODEL=gemini-embedding-001` (768 chiều). Lý do: tại thời điểm test, `gemini-3.8-flash` trả lỗi 503 (quá tải), còn `gemini-2.5-flash` đã ngừng cấp cho người dùng mới. Agent 1 chạy thật trên JD_001 mất khoảng 44 giây.

**Rủi ro R3 đã xảy ra (14/11/2026, khoảng 22h):** gói miễn phí Gemini chỉ cho **20 lượt gọi mỗi ngày cho mỗi model**. Thông báo lỗi 429 của Google ghi model là `gemini-3.6-flash`, tức tên `gemini-3.5-flash` có thể là alias. Từ nay phiên bản model Google thực sự trả về được ghi vào `LLMCallMeta.model`.

Một lượt 5 CV cần khoảng 15–35 lượt gọi (structure + screening + verifier + retry), nên quota miễn phí không đủ để phát triển, chạy eval và demo. **Cần nhóm quyết định:** bật thanh toán cho Gemini API, hay chấp nhận chạy ít.

**Môi trường dev hiện tại** (khi chưa có Docker): PostgreSQL chạy từ `%USERPROFILE%\recruit-pg`, dữ liệu ở `%USERPROFILE%\recruit-pgdata`, cổng 5432, các DB `recruit` và `recruit_test`. Docker Compose vẫn là mục tiêu bàn giao (F39).

> **Nguyên tắc xuyên suốt:** AI đề xuất – hệ thống kiểm chứng – con người quyết định.
