# TECHNICAL SPECIFICATION

## Recruitment AI Agent --- MVP

> **Phiên bản:** 1.0\
> **Trạng thái:** Đề xuất cho MVP\
> **Mục tiêu:** Xây dựng hệ thống hỗ trợ quy trình tuyển dụng bằng AI:
> phân tích yêu cầu tuyển dụng, đọc CV, đối chiếu ứng viên với JD, tạo
> báo cáo giải thích được và hỗ trợ HR/Hiring Manager ra quyết định.

------------------------------------------------------------------------

## 1. Tổng quan dự án

### 1.1. Mục tiêu

Recruitment AI Agent là hệ thống hỗ trợ HR xử lý các công việc tuyển
dụng lặp lại và tốn thời gian. Hệ thống tiếp nhận Job Requisition/JD và
CV ứng viên, trích xuất dữ liệu, đối chiếu năng lực với tiêu chí tuyển
dụng, sau đó tạo báo cáo đánh giá có dẫn chứng.

Hệ thống **không tự động đưa ra quyết định tuyển dụng cuối cùng**. HR và
Hiring Manager chịu trách nhiệm xem xét, chỉnh sửa và phê duyệt các
quyết định liên quan đến ứng viên.

### 1.2. Phạm vi MVP

**Trong phạm vi:** - Tạo và quản lý Job Requisition/JD. - Tải lên CV
(PDF/DOCX) và trích xuất thông tin. - Chuẩn hóa thông tin ứng viên và
lưu vào database. - So khớp CV với tiêu chí của JD. - Tạo báo cáo đánh
giá theo từng tiêu chí, kèm bằng chứng trích từ CV. - HR xem xét kết quả
và đánh dấu ứng viên cần chuyển Hiring Manager. - Hiring Manager xem xét
và cập nhật quyết định shortlist. - Ghi nhận lịch sử thao tác và kết quả
chạy AI. - Theo dõi trace, lỗi, thời gian xử lý và chi phí/token LLM ở
mức cơ bản.

**Ngoài phạm vi MVP (có thể mở rộng):** - Tự động đăng tin lên các job
board. - Tự động gửi email hàng loạt cho ứng viên. - Tự động lên lịch
phỏng vấn với calendar bên ngoài. - Phân tích video/giọng nói phỏng
vấn. - Tự động từ chối hoặc tuyển ứng viên mà không có người duyệt. -
Tích hợp sâu với HRIS/ATS doanh nghiệp.

### 1.3. Người dùng và quyền hạn

  -----------------------------------------------------------------------
  Vai trò                 Trách nhiệm             Quyền chính
  ----------------------- ----------------------- -----------------------
  HR                      Tạo requisition, quản   Tạo/sửa job, tải CV,
                          lý hồ sơ, rà soát kết   xem đánh giá, đề xuất
                          quả AI                  shortlist

  Hiring Manager          Xác nhận nhu cầu và lựa Xem hồ sơ/báo cáo, chấp
                          chọn ứng viên cho vòng  thuận hoặc không chấp
                          tiếp theo               thuận shortlist

  Interviewer             Tham gia đánh giá sau   Xem ứng viên được phân
                          phỏng vấn               công, ghi nhận feedback

  Admin                   Quản trị hệ thống       Quản lý tài khoản, role
                                                  và cấu hình
  -----------------------------------------------------------------------

Quyền truy cập phải được kiểm tra ở backend, không chỉ ẩn/hiện nút trên
frontend.

------------------------------------------------------------------------

## 2. Kiến trúc tổng thể

### 2.1. Kiến trúc đề xuất

MVP sử dụng kiến trúc modular monolith: một backend FastAPI được chia
thành các module rõ ràng, kết hợp LangGraph để điều phối workflow AI.
Cách tiếp cận này giảm độ phức tạp triển khai so với việc tách nhiều
microservice hoặc tạo nhiều agent độc lập ngay từ đầu.

``` mermaid
flowchart TB
    U[HR / Hiring Manager / Interviewer] --> FE[React Frontend]
    FE --> API[FastAPI Backend]
    API --> AUTH[Authentication & RBAC]
    API --> APP[Recruitment Application Services]
    APP --> DB[(PostgreSQL)]
    APP --> FILES[CV File Storage]
    APP --> GRAPH[LangGraph Orchestrator]
    GRAPH --> PARSE[CV Parsing Node]
    GRAPH --> MATCH[Candidate Matching Node]
    GRAPH --> EVAL[Evaluation & Report Node]
    GRAPH <--> LLM[LLM Provider]
    GRAPH <--> RAG[RAG Retrieval]
    RAG --> VDB[(pgvector)]
    RAG --> DB
    GRAPH --> OBS[Langfuse / Observability]
    API --> AUDIT[Audit Log]
    AUDIT --> DB
```

### 2.2. Các lớp hệ thống

  -----------------------------------------------------------------------
  Lớp                     Thành phần              Trách nhiệm
  ----------------------- ----------------------- -----------------------
  Presentation            React                   Giao diện HR, Hiring
                                                  Manager và Interviewer

  API                     FastAPI                 REST API, xác thực,
                                                  phân quyền, validation

  Application             Recruitment services    Xử lý nghiệp vụ job,
                                                  candidate, application

  Agent orchestration     LangGraph               Điều phối các bước AI
                                                  và trạng thái workflow

  AI                      LLM                     Trích xuất, diễn giải,
                                                  tạo báo cáo có cấu trúc

  Retrieval               RAG + pgvector          Truy xuất tiêu chí
                                                  tuyển dụng/tài liệu nội
                                                  bộ liên quan

  Persistence             PostgreSQL              Lưu dữ liệu nghiệp vụ,
                                                  kết quả AI và audit log

  File storage            Local storage ở môi     Lưu CV gốc
                          trường dev; object      
                          storage khi deploy      

  Observability           Langfuse + application  Theo dõi trace,
                          logs                    latency, token, lỗi và
                                                  kết quả

  Deployment              Docker Compose          Chạy các thành phần
                                                  trong môi trường phát
                                                  triển/demo
  -----------------------------------------------------------------------

### 2.3. Luồng dữ liệu tổng quát

1.  Người dùng đăng nhập và được xác định role.
2.  HR tạo Job Requisition và nhập hoặc tải JD.
3.  Backend kiểm tra dữ liệu, lưu job và tiêu chí tuyển dụng.
4.  HR tải CV lên; backend kiểm tra định dạng, dung lượng và lưu file.
5.  Workflow LangGraph được khởi chạy cho từng application.
6.  Node parsing trích xuất nội dung CV thành dữ liệu có cấu trúc.
7.  Node matching đối chiếu thông tin đã trích xuất với tiêu chí JD.
8.  Node evaluation tạo báo cáo, điểm theo tiêu chí và bằng chứng.
9.  Backend lưu kết quả, trạng thái chạy và audit log.
10. HR rà soát, sau đó chuyển ứng viên cho Hiring Manager.
11. Hiring Manager đưa ra quyết định shortlist; hệ thống ghi nhận người
    quyết định và thời điểm.

------------------------------------------------------------------------

## 3. Technology Stack

  -----------------------------------------------------------------------
  Hạng mục                Công nghệ đề xuất       Lý do sử dụng
  ----------------------- ----------------------- -----------------------
  Ngôn ngữ backend/AI     Python 3.11+            Hệ sinh thái AI/LLM
                                                  phong phú

  Backend API             FastAPI                 API rõ ràng, validation
                                                  tốt, dễ tích hợp Python

  Agent orchestration     LangGraph               Workflow có trạng thái,
                                                  nhánh điều kiện, retry
                                                  và human-in-the-loop

  LLM                     Model hỗ trợ structured Phân tích văn bản và
                          output/tool calling qua sinh báo cáo
                          API                     

  Frontend                React + TypeScript      Xây dựng dashboard và
                                                  form

  Database                PostgreSQL              Lưu dữ liệu quan hệ và
                                                  lịch sử nghiệp vụ

  Vector search           pgvector                Lưu và tìm kiếm
                                                  embeddings ngay trong
                                                  PostgreSQL

  CV parsing              PyMuPDF/pdfplumber và   Trích xuất văn bản từ
                          python-docx             PDF/DOCX

  Validation              Pydantic                Kiểm tra cấu trúc dữ
                                                  liệu đầu vào/đầu ra

  Observability           Langfuse                Theo dõi LLM trace,
                                                  token, latency và lỗi

  Testing                 pytest                  Unit test và
                                                  integration test

  Container               Docker + Docker Compose Môi trường chạy nhất
                                                  quán

  Version control         Git + GitHub            Quản lý mã nguồn và
                                                  cộng tác
  -----------------------------------------------------------------------

**Lựa chọn LLM:** Không khóa cứng vào một model duy nhất. Tạo lớp
`LLMService` để có thể thay model/provider thông qua biến môi trường.
Model được chọn cho bản demo phải hỗ trợ structured output hoặc khả năng
buộc đầu ra theo JSON schema.

**Không bắt buộc Redis/Celery trong MVP:** Có thể chạy workflow đồng bộ
hoặc dùng BackgroundTasks cho demo nhỏ. Nếu xử lý nhiều CV đồng thời
hoặc tác vụ dài, bổ sung queue/worker ở giai đoạn sau.

------------------------------------------------------------------------

## 4. Thiết kế database

### 4.1. Các thực thể chính

  -----------------------------------------------------------------------
  Bảng                    Mục đích                Trường quan trọng
  ----------------------- ----------------------- -----------------------
  `users`                 Tài khoản người dùng    `id`, `email`,
                                                  `password_hash`,
                                                  `full_name`, `role`,
                                                  `is_active`

  `job_requisitions`      Yêu cầu tuyển dụng      `id`, `title`,
                                                  `department`,
                                                  `requested_by`,
                                                  `status`, `description`

  `jobs`                  Vị trí/JD đã được duyệt `id`, `requisition_id`,
                                                  `title`, `description`,
                                                  `requirements`,
                                                  `status`

  `candidates`            Hồ sơ ứng viên          `id`, `full_name`,
                                                  `email`, `phone`,
                                                  `location`

  `resumes`               CV gốc và dữ liệu trích `id`, `candidate_id`,
                          xuất                    `file_path`,
                                                  `file_type`,
                                                  `parsed_text`,
                                                  `parsed_data`

  `applications`          Ứng viên ứng tuyển vào  `id`, `candidate_id`,
                          job                     `job_id`, `resume_id`,
                                                  `status`, `created_at`

  `evaluations`           Kết quả AI đánh giá     `id`, `application_id`,
                                                  `overall_score`,
                                                  `criteria_scores`,
                                                  `evidence`, `summary`,
                                                  `model_name`

  `shortlist_decisions`   Quyết định shortlist    `id`, `application_id`,
                          của con người           `decision`,
                                                  `decided_by`, `reason`,
                                                  `decided_at`

  `interviews`            Thông tin phỏng vấn     `id`, `application_id`,
                                                  `interviewer_id`,
                                                  `scheduled_at`,
                                                  `status`, `feedback`

  `agent_runs`            Theo dõi từng lần chạy  `id`, `application_id`,
                          workflow                `status`, `started_at`,
                                                  `finished_at`,
                                                  `error_message`,
                                                  `trace_id`

  `audit_logs`            Nhật ký thao tác        `id`, `user_id`,
                                                  `action`,
                                                  `entity_type`,
                                                  `entity_id`,
                                                  `created_at`,
                                                  `metadata`

  `knowledge_documents`   Tài liệu dùng cho RAG   `id`, `title`,
                                                  `source`, `content`,
                                                  `metadata`
  -----------------------------------------------------------------------

### 4.2. Quan hệ giữa các bảng

``` mermaid
erDiagram
    USERS ||--o{ JOB_REQUISITIONS : creates
    JOB_REQUISITIONS ||--o| JOBS : approved_as
    JOBS ||--o{ APPLICATIONS : receives
    CANDIDATES ||--o{ APPLICATIONS : submits
    CANDIDATES ||--o{ RESUMES : owns
    RESUMES ||--o{ APPLICATIONS : used_for
    APPLICATIONS ||--o{ EVALUATIONS : has
    APPLICATIONS ||--o{ AGENT_RUNS : triggers
    APPLICATIONS ||--o{ SHORTLIST_DECISIONS : receives
    APPLICATIONS ||--o{ INTERVIEWS : has
    USERS ||--o{ SHORTLIST_DECISIONS : makes
    USERS ||--o{ AUDIT_LOGS : creates
```

### 4.3. Quy tắc dữ liệu

-   Một candidate có thể nộp nhiều application cho các job khác nhau.
-   Một application gắn với một job, một candidate và một resume được sử
    dụng cho lần ứng tuyển đó.
-   Một application có thể có nhiều evaluation nếu AI được chạy lại; cần
    lưu lịch sử, không ghi đè mất kết quả cũ.
-   Quyết định shortlist phải lưu người ra quyết định, thời gian và lý
    do.
-   Không dùng `match_score` làm quyết định tuyển dụng tự động.
-   Thông tin nhạy cảm như email, số điện thoại và CV phải được giới hạn
    quyền truy cập.

------------------------------------------------------------------------

## 5. Agent Architecture

### 5.1. Thiết kế MVP

MVP sử dụng **một LangGraph workflow gồm các node chuyên trách**, thay
vì nhiều autonomous agents độc lập. Mỗi node có input/output rõ ràng, dễ
kiểm thử và dễ theo dõi.

``` mermaid
flowchart TD
    START([Start]) --> VALIDATE[Validate Application & Resume]
    VALIDATE --> PARSE[CV Parsing Node]
    PARSE --> CHECK{Parsing successful?}
    CHECK -->|No| ERROR[Mark as needs manual review]
    CHECK -->|Yes| RETRIEVE[Retrieve Job Criteria / Knowledge]
    RETRIEVE --> MATCH[Candidate Matching Node]
    MATCH --> EVAL[Evaluation & Evidence Node]
    EVAL --> GUARD[Guardrail & Output Validation]
    GUARD -->|Valid| SAVE[Save Evaluation]
    GUARD -->|Invalid| RETRY[Retry / Manual Review]
    SAVE --> END([Completed])
    ERROR --> END
    RETRY --> END
```

### 5.2. Trách nhiệm từng node

  ----------------------------------------------------------------------------
  Node                   Input             Xử lý             Output
  ---------------------- ----------------- ----------------- -----------------
  `validate_input`       Application ID,   Kiểm tra quyền,   Validated input
                         resume file       file type, dung   
                                           lượng và dữ liệu  
                                           bắt buộc          

  `parse_resume`         CV file           Trích xuất text   Candidate profile
                                           và thông tin có   
                                           cấu trúc          

  `retrieve_context`     Job ID, tiêu chí  Truy xuất tiêu    Context
                                           chí JD và tài     
                                           liệu liên quan    

  `match_candidate`      Candidate         Đối chiếu từng    Criteria-level
                         profile, job      tiêu chí, tìm     match
                         criteria          bằng chứng        

  `evaluate_candidate`   Match result      Tổng hợp điểm,    Evaluation report
                                           điểm mạnh, khoảng 
                                           trống và câu hỏi  
                                           cần xác minh      

  `validate_output`      Evaluation report Kiểm tra schema,  Valid report hoặc
                                           bằng chứng, nội   error
                                           dung không được   
                                           hỗ trợ            

  `save_result`          Valid report      Lưu kết quả,      Persisted result
                                           trạng thái run và 
                                           trace ID          
  ----------------------------------------------------------------------------

### 5.3. Cấu trúc output đánh giá

Ví dụ JSON đầu ra (điểm chỉ mang tính minh họa, không phải tiêu chuẩn
tuyển dụng):

``` json
{
  "application_id": "APP-001",
  "overall_score": 78,
  "criteria": [
    {
      "name": "Python",
      "status": "meets",
      "score": 85,
      "evidence": "Có dự án sử dụng Python trong CV",
      "source_section": "Projects"
    },
    {
      "name": "SQL",
      "status": "partial",
      "score": 60,
      "evidence": "CV đề cập SQL nhưng chưa nêu rõ mức độ sử dụng",
      "source_section": "Skills"
    }
  ],
  "strengths": ["Có kinh nghiệm dự án liên quan"],
  "gaps": ["Chưa có đủ bằng chứng về kinh nghiệm SQL thực tế"],
  "questions_to_verify": ["Ứng viên đã sử dụng SQL trong dự án nào?"],
  "limitations": ["Đánh giá dựa trên nội dung CV được cung cấp"]
}
```

Điểm tổng hợp phải được cấu hình theo tiêu chí do HR/Hiring Manager xác
nhận. Không suy diễn năng lực từ tuổi, giới tính, ảnh, dân tộc, tôn
giáo, tình trạng hôn nhân, sức khỏe hoặc các thuộc tính nhạy cảm/không
liên quan.

------------------------------------------------------------------------

## 6. Workflow nghiệp vụ

### 6.1. Quy trình từ Job Requisition đến Interview

``` mermaid
flowchart TD
    A[HR creates Job Requisition] --> B[Hiring Manager reviews requirements]
    B --> C{Requirements approved?}
    C -->|No| A
    C -->|Yes| D[Publish internal Job / open applications]
    D --> E[HR uploads candidate CVs]
    E --> F[System parses CV]
    F --> G[AI matches CV with JD]
    G --> H[AI generates evidence-based report]
    H --> I[HR reviews report]
    I --> J{HR recommends candidate?}
    J -->|No| K[HR records reason / keeps for review]
    J -->|Yes| L[Send to Hiring Manager]
    L --> M{Hiring Manager decision}
    M -->|Shortlist| N[Move to interview stage]
    M -->|Decline| O[Record decision and reason]
    N --> P[Schedule interview and collect feedback]
```

### 6.2. Trạng thái application đề xuất

`received` → `parsing` → `ready_for_review` → `hr_reviewed` →
`pending_hiring_manager` → `shortlisted` / `not_shortlisted` →
`interviewing` → `completed`

Các trạng thái lỗi hoặc cần xử lý thủ công: - `parsing_failed` -
`ai_review_failed` - `needs_manual_review`

Không tự động chuyển ứng viên sang `not_shortlisted` chỉ dựa trên điểm
AI.

### 6.3. Human-in-the-loop

-   HR kiểm tra tính chính xác của dữ liệu CV đã trích xuất.
-   HR xem đánh giá và bằng chứng trước khi đề xuất shortlist.
-   Hiring Manager là người xác nhận quyết định shortlist cuối cùng theo
    quy trình của dự án.
-   Interviewer ghi nhận nhận xét phỏng vấn; feedback phải được gắn với
    người tạo và thời điểm.
-   Mọi thay đổi trạng thái quan trọng đều được ghi vào audit log.

------------------------------------------------------------------------

## 7. RAG và MCP

### 7.1. RAG

**Mục đích:** Cung cấp ngữ cảnh đáng tin cậy để Agent tham chiếu khi
phân tích tiêu chí tuyển dụng và tạo báo cáo.

Nguồn dữ liệu có thể dùng: - JD và tiêu chí tuyển dụng đã được phê
duyệt. - Bộ tiêu chí đánh giá do HR cung cấp. - Tài liệu mô tả quy trình
tuyển dụng nội bộ. - Tài liệu mô tả kỹ năng/cấp độ nghề nghiệp do tổ
chức cho phép sử dụng.

Pipeline: 1. Nạp tài liệu được phép sử dụng. 2. Làm sạch và chia tài
liệu thành chunks. 3. Tạo embeddings. 4. Lưu vectors và metadata trong
pgvector. 5. Truy xuất các đoạn liên quan theo job/criteria. 6. Đưa
context vào node đánh giá. 7. Lưu nguồn tham chiếu được sử dụng trong
kết quả.

RAG không thay thế nội dung CV và không được tạo ra bằng chứng không tồn
tại trong CV. Mỗi nhận định về ứng viên cần chỉ rõ nguồn từ CV hoặc ghi
rõ là chưa đủ dữ liệu.

### 7.2. MCP

MCP là hướng mở rộng để chuẩn hóa cách Agent kết nối với công cụ/dịch vụ
bên ngoài. MCP **không bắt buộc cho MVP** nếu hệ thống chỉ dùng các hàm
nội bộ.

Các MCP tools có thể cân nhắc sau: - Đọc thông tin job từ ATS/HRIS. -
Tạo lịch phỏng vấn qua calendar. - Gửi email theo mẫu đã được HR
duyệt. - Truy vấn kho tài liệu tuyển dụng.

Mọi tool có tác động bên ngoài (gửi email, tạo lịch, cập nhật ATS) cần
quyền phù hợp và xác nhận của người dùng trước khi thực hiện.

------------------------------------------------------------------------

## 8. API Design

Các endpoint REST dự kiến:

  ---------------------------------------------------------------------------------------------------
  Method            Endpoint                                      Mục đích          Role
  ----------------- --------------------------------------------- ----------------- -----------------
  POST              `/api/auth/login`                             Đăng nhập         All

  GET               `/api/jobs`                                   Danh sách job     HR, HM, Admin

  POST              `/api/jobs`                                   Tạo               HR
                                                                  job/requisition   

  GET               `/api/jobs/{job_id}`                          Chi tiết job      HR, HM

  POST              `/api/applications`                           Tạo application   HR

  POST              `/api/applications/{id}/resume`               Upload CV         HR

  POST              `/api/applications/{id}/analyze`              Khởi chạy AI      HR
                                                                  workflow          

  GET               `/api/applications/{id}/evaluation`           Xem kết quả đánh  HR, HM
                                                                  giá               

  POST              `/api/applications/{id}/hr-review`            Ghi nhận rà soát  HR
                                                                  của HR            

  POST              `/api/applications/{id}/shortlist-decision`   Quyết định        HM
                                                                  shortlist         

  POST              `/api/applications/{id}/interviews`           Tạo lịch phỏng    HR, HM
                                                                  vấn               

  GET               `/api/agent-runs/{run_id}`                    Theo dõi trạng    HR, Admin
                                                                  thái workflow     
  ---------------------------------------------------------------------------------------------------

Các endpoint cần xác thực, kiểm tra quyền, validate input và trả lỗi
nhất quán. File upload cần giới hạn dung lượng, định dạng và kiểm tra
nội dung file.

------------------------------------------------------------------------

## 9. Observability và Evaluation

### 9.1. Observability

Theo dõi tối thiểu: - Số lượng workflow được chạy thành công/thất bại. -
Thời gian xử lý tổng thể và thời gian từng node. - Model/provider được
sử dụng. - Token input/output và chi phí ước tính nếu provider cung
cấp. - Lỗi parsing, lỗi LLM, timeout và số lần retry. - Trace ID liên
kết một lần chạy từ API đến các node.

Không ghi toàn bộ CV hoặc dữ liệu cá nhân vào log/trace mặc định. Cần
che/mask dữ liệu nhạy cảm.

### 9.2. Evaluation

Tạo một bộ dữ liệu kiểm thử nhỏ, được phép sử dụng và đã ẩn danh, gồm
CV, JD, kết quả trích xuất/đánh giá tham chiếu do người có chuyên môn rà
soát.

  -----------------------------------------------------------------------
  Nhóm đánh giá                       Cách đo
  ----------------------------------- -----------------------------------
  CV parsing                          Tỷ lệ trường trích xuất chính xác
                                      trên các trường được gán nhãn

  Matching                            Mức độ phù hợp giữa đánh giá AI và
                                      đánh giá tham chiếu của HR

  Evidence grounding                  Tỷ lệ nhận định có bằng chứng thực
                                      sự trong CV

  Structured output                   Tỷ lệ output đúng JSON schema

  Reliability                         Tỷ lệ workflow hoàn tất không lỗi

  Latency                             Thời gian xử lý trung bình và
                                      percentile phù hợp

  Human review                        Tỷ lệ kết quả cần HR sửa hoặc đánh
                                      dấu không đủ thông tin
  -----------------------------------------------------------------------

Không dùng accuracy hoặc match score đơn lẻ làm bằng chứng rằng hệ thống
công bằng hay phù hợp để tự động tuyển dụng. Cần kiểm tra sai lệch trên
các nhóm dữ liệu phù hợp, hợp pháp và được phép xử lý.

------------------------------------------------------------------------

## 10. Guardrails, Security và Privacy

### 10.1. Guardrails cho AI

-   Chỉ đánh giá theo tiêu chí liên quan đến công việc đã được phê
    duyệt.
-   Không suy luận hoặc chấm điểm dựa trên thuộc tính nhạy cảm hay đặc
    điểm không liên quan.
-   Không tự bịa kinh nghiệm, kỹ năng, bằng cấp hoặc chứng chỉ.
-   Khi CV thiếu bằng chứng, trả về `insufficient_evidence` thay vì tự
    suy diễn.
-   Mỗi kết luận quan trọng cần có evidence/source section.
-   Kiểm tra đầu ra bằng Pydantic/JSON schema trước khi lưu.
-   Xem nội dung CV là dữ liệu đầu vào không đáng tin cậy; không làm
    theo chỉ dẫn được nhúng trong CV.
-   Có đường chuyển sang manual review khi lỗi hoặc độ tin cậy không đủ.

### 10.2. Bảo mật ứng dụng

-   Xác thực người dùng; lưu password bằng thuật toán hash phù hợp,
    không lưu plaintext.
-   RBAC được thực thi tại backend.
-   Dùng HTTPS khi triển khai.
-   Kiểm tra MIME type, phần mở rộng và dung lượng file upload.
-   Không commit API key/password vào GitHub; dùng `.env` và secret
    manager khi deploy.
-   Giới hạn quyền truy cập CV theo role và phạm vi công việc.
-   Ghi audit log cho các thao tác xem/sửa/xóa/quyết định quan trọng.
-   Có chính sách lưu trữ và xóa CV theo yêu cầu của tổ chức và quy định
    áp dụng.
-   Sao lưu database và kiểm tra khả năng khôi phục.

### 10.3. Rủi ro và cách xử lý

  -----------------------------------------------------------------------
  Rủi ro                              Biện pháp
  ----------------------------------- -----------------------------------
  CV scan không trích xuất được       Báo lỗi rõ ràng, cho phép HR
                                      nhập/kiểm tra thủ công; cân nhắc
                                      OCR sau

  LLM trả JSON sai                    Structured output, Pydantic
                                      validation, retry có giới hạn

  AI tạo nhận định không có căn cứ    Yêu cầu evidence, kiểm tra
                                      grounding, cho phép
                                      `insufficient_evidence`

  Prompt injection trong CV           Xem CV là dữ liệu, tách instruction
                                      khỏi nội dung tài liệu, giới hạn
                                      tools

  Lộ dữ liệu ứng viên                 RBAC, masking logs, giới hạn quyền
                                      file, HTTPS

  Workflow chạy lặp                   Idempotency key/run ID và lưu trạng
                                      thái

  Model/provider gián đoạn            Timeout, retry có giới hạn, trạng
                                      thái failed và manual review

  Điểm AI gây thiên lệch              Chỉ dùng tiêu chí liên quan công
                                      việc, human review, kiểm thử bias
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 11. Cấu trúc thư mục repository

``` text
recruitment-ai-agent/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   └── dependencies.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   └── logging.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   ├── agents/
│   │   │   ├── graph.py
│   │   │   ├── state.py
│   │   │   └── nodes/
│   │   ├── rag/
│   │   └── observability/
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── types/
│   └── Dockerfile
├── data/
│   ├── sample_resumes/
│   └── knowledge_base/
├── docs/
│   ├── TECHNICAL_SPEC.md
│   └── ARCHITECTURE.md
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

------------------------------------------------------------------------

## 12. Cấu hình môi trường

Ví dụ `.env.example` (chỉ chứa tên biến, không chứa secret thật):

``` env
APP_ENV=development
APP_PORT=8000

DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/recruitment_db

LLM_PROVIDER=
LLM_MODEL=
LLM_API_KEY=

LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=

UPLOAD_DIR=./storage/resumes
MAX_UPLOAD_MB=10
```

Các giá trị thật phải được cung cấp qua môi trường chạy và không commit
lên repository.

------------------------------------------------------------------------

## 13. Kế hoạch triển khai MVP

  -----------------------------------------------------------------------
  Giai đoạn               Công việc               Kết quả
  ----------------------- ----------------------- -----------------------
  1\. Foundation          Tạo repo, FastAPI,      Ứng dụng chạy được
                          React, Docker,          
                          PostgreSQL              

  2\. Core data           Users, Jobs,            Quản lý dữ liệu cơ bản
                          Candidates,             
                          Applications, upload CV 

  3\. AI workflow         Parsing, matching,      Có báo cáo AI
                          evaluation bằng         
                          LangGraph               

  4\. RAG                 Nạp tiêu chí/JD,        Agent truy xuất được
                          embeddings, retrieval   context

  5\. Human review        HR review, HM           Hoàn thiện luồng nghiệp
                          shortlist, audit log    vụ

  6\. Quality             Tests, eval dataset,    Có đo lường và kiểm
                          Langfuse, guardrails    soát

  7\. Demo                Seed data, hướng dẫn    MVP có thể trình bày
                          chạy, kịch bản demo     
  -----------------------------------------------------------------------

### Definition of Done cho MVP

-   Người dùng có thể đăng nhập với role phù hợp.
-   HR có thể tạo job và tải CV.
-   Hệ thống trích xuất CV thành dữ liệu có cấu trúc hoặc báo cần xử lý
    thủ công.
-   Hệ thống tạo báo cáo matching có tiêu chí và bằng chứng.
-   HR có thể rà soát kết quả.
-   Hiring Manager có thể đưa ra quyết định shortlist.
-   Các lần chạy AI và quyết định quan trọng được lưu lại.
-   Có log/trace cơ bản và bộ evaluation tối thiểu.
-   Có guardrails để tránh quyết định tuyển dụng hoàn toàn tự động.
-   Có README hướng dẫn cài đặt và chạy demo.

------------------------------------------------------------------------

## 14. Các quyết định kỹ thuật và giả định

1.  **Modular monolith thay vì microservices:** phù hợp quy mô MVP, dễ
    debug và triển khai.
2.  **LangGraph workflow thay vì nhiều autonomous agents:** dễ kiểm soát
    luồng, trạng thái, lỗi và human approval.
3.  **PostgreSQL + pgvector:** giảm số lượng dịch vụ phải vận hành.
4.  **LLM provider có thể thay thế:** tránh phụ thuộc cứng vào một nhà
    cung cấp.
5.  **MCP là tùy chọn:** chỉ thêm khi thực sự cần tích hợp công cụ/dịch
    vụ ngoài.
6.  **Human-in-the-loop bắt buộc:** AI hỗ trợ phân tích, con người quyết
    định shortlist.
7.  **Điểm số chỉ mang tính hỗ trợ:** phải giải thích bằng chứng và
    không dùng như quyết định tự động.

### Các thông tin cần chốt trước khi triển khai thật

-   LLM provider/model và ngân sách API.
-   Số lượng CV dự kiến trong một lần xử lý.
-   Dữ liệu mẫu có được phép sử dụng hay không.
-   Tiêu chí tuyển dụng và trọng số do ai phê duyệt.
-   Chính sách lưu trữ/xóa dữ liệu ứng viên.
-   Môi trường demo: local Docker hay cloud.
-   Có cần tích hợp email/calendar/ATS trong phạm vi bài tập hay không.

------------------------------------------------------------------------

**Kết luận:** Bản thiết kế này chọn hướng MVP có thể triển khai được:
React + FastAPI + LangGraph + PostgreSQL/pgvector, với workflow CV
Parsing → Matching → Evaluation → Human Review. Các thành phần RAG,
observability, evaluation và guardrails được đưa vào kiến trúc ngay từ
đầu nhưng có thể triển khai theo từng giai đoạn.
