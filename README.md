# RE:CRUIT

Hệ thống AI Agent hỗ trợ HR sàng lọc CV theo từng tiêu chí của Job Description (JD), dựa trên **bằng chứng có thể kiểm chứng**, và đề xuất câu hỏi phỏng vấn cho những tiêu chí chưa đủ bằng chứng.

> **AI đề xuất – hệ thống kiểm chứng – con người quyết định.**
> HR / Recruiter vận hành hệ thống. Hiring Manager phê duyệt rubric và quyết định shortlist chuyên môn. Hệ thống không tự động tuyển hay loại ứng viên.

## Trạng thái thực tế (15/11/2026)

| Phần | Trạng thái |
|---|---|
| Agent 1 – Phân tích JD → rubric; HR rà soát, Hiring Manager phê duyệt và khóa | ✅ Đã chạy thật với Gemini |
| Agent 2 – Đọc CV PDF/DOCX, ẩn danh PII, gán `CAND-xxx` | ✅ Đã chạy thật trên 5 CV demo |
| Agent 3 – Đánh giá theo tiêu chí, Evidence Validator 2 lớp, đánh giá lại tối đa 2 lần, Python scoring, cờ Must-have | ✅ Đã chạy thật trên 3 CV demo (15/11, lượt #5 và #6) |
| Agent 4 – Shortlist tham khảo, Radar Chart, bảng so sánh, Interview Copilot + Output Guardrail | ✅ Đã chạy thật (câu hỏi chưa tham chiếu Question Bank vì RAG chưa nạp dữ liệu) |
| LangGraph – 1 workflow có state chung, conditional edges, điểm dừng chờ duyệt (HITL), PostgreSQL checkpointer | ✅ |
| RAG – Skill Dictionary, Competency Framework, Interview Question Bank (pgvector) | ⚠️ Code xong; dữ liệu là **bản nháp chờ nhóm duyệt**, chưa nạp |
| Benchmark & eval | ⚠️ Có hướng dẫn gán nhãn và script eval; **chưa có nhãn** của người rà soát |
| Langfuse | ✅ Đã kết nối Langfuse Cloud. Mỗi lượt sàng lọc là một trace; **chỉ gửi siêu dữ liệu, không gửi văn bản CV hay PII**. Dữ liệu hiện trên Langfuse chậm khoảng 10 phút |
| Self-consistency (chạy lặp 3–5 lần) | ⚠️ Script `evals/self_consistency.py` xong; **chưa chạy** vì cần quota |
| Docker Compose | ⚠️ Đã viết `docker-compose.yml` nhưng **chưa chạy thử** (máy dev chưa bật ảo hóa / WSL2) |

Kế hoạch, các quyết định đã chốt và rủi ro: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). Đặc tả kỹ thuật khớp với code: [TECHNICAL_SPEC.md](TECHNICAL_SPEC.md) v1.1 (bản v1.0 gốc lưu ở `docs/history/`).

## Kiến trúc

```
Next.js (frontend, :3000) ──HTTP + header X-Role──▶ FastAPI (backend, :8000)
                                                       │
                     ┌─────────────────────────────────┼─────────────────────────────┐
                     ▼                                 ▼                             ▼
          LangGraph workflow (4 Agent)          Tool registry                 PostgreSQL + pgvector
   Agent 1 ─▶ HITL ─▶ gate ─▶ [mỗi CV: Agent 2   parse_document,              nghiệp vụ · PII tách riêng
   ─▶ Agent 3] ─▶ Agent 4                       validate_evidence,            · tri thức RAG · checkpoint
                     │                          calculate_score,
                     ▼                          build_comparison,
             Gemini Flash API                   generate_radar_data,
   (chỉ nhận văn bản CV ĐÃ ẩn danh)             retrieve_knowledge
```

Nguyên tắc cài đặt chính:
- **PII được tách bằng luật cố định trước mọi lời gọi LLM.** Bảng ánh xạ danh tính chỉ vai trò HR xem được, và mỗi lần xem đều ghi audit.
- **Bằng chứng phải qua 2 lớp kiểm chứng:**
  - Quote Existence: luật cố định kiểm tra trích dẫn có thật trong CV.
  - Support Correctness: luật cố định cộng một lượt LLM kiểm chứng độc lập.
  - Chỉ những trích dẫn qua cả hai lớp mới được giữ trạng thái `supported` / `partial`.
- **Điểm chỉ do Python tính** theo rubric đã khóa: supported 100%, partial 50%, missing và insufficient_information 0%.
- **Rubric đã khóa là bất biến**, kể cả ở tầng DB (trigger). Không thể sàng lọc khi rubric chưa khóa: chặn ở API, workflow và DB.

## Cấu trúc thư mục

```
backend/
  app/agents/        graph.py (LangGraph), nodes/ (job_analysis, cv_parsing, screening, copilot), prompts/ (có version)
  app/services/      documents, normalization, pii, validator, scoring, comparison, question_guardrail, rubrics, runs, results, llm
  app/tools/         tool registry có schema
  app/rag/           nạp + truy xuất tri thức (pgvector)
  app/api/           jobs, rubrics, runs
  migrations/        Alembic (kèm trigger bảo vệ rubric đã khóa)
  tests/             pytest (LLM giả, DB test)
frontend/            Next.js 15 + TypeScript + Tailwind + Recharts
data/
  jd_samples/, cv_samples/   JD/CV mẫu (tổng hợp, PII giả)
  edge_cases/                file lỗi/scan/2 cột/prompt injection để kiểm thử
  knowledge_base/            3 nguồn tri thức RAG (bản nháp chờ duyệt)
  benchmark/                 hướng dẫn gán nhãn, nhãn của người rà soát
  manifest.yaml              phân chia demo / benchmark / edge case
evals/run_eval.py            so kết quả với nhãn người
evals/self_consistency.py    đo độ ổn định khi chạy lặp
evals/pii_audit.py           kiểm tra PII rò rỉ ngoài bảng danh tính (F38)
scripts/                     start-db.ps1, make_demo_cvs.py, make_edge_cases.py, make_label_templates.py, ingest_knowledge.py
```

## Chạy local trên Windows (không dùng Docker)

Yêu cầu: Python 3.11, Node.js 24 LTS, PostgreSQL 16 có extension `pgvector`, và Gemini API key.

**1. Database.** Trên máy dev hiện tại, PostgreSQL chạy bản conda-forge và không phải Windows service. Sau mỗi lần khởi động lại máy, chạy:

```bash
powershell -File scripts/start-db.ps1
```

**2. Backend**

```bash
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Trong `backend/.env`, điền `DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_MODEL` (đang dùng `gemini-3.5-flash`) và `GEMINI_EMBEDDING_MODEL` (`gemini-embedding-001`).

**3. Frontend**

```bash
cd frontend
npm install
npm run dev
```

Mở http://localhost:3000 và kiểm tra http://localhost:8000/api/health.

## Kịch bản demo

1. Chọn vai trò **HR**, vào **Job Description**, tải `data/jd_samples/JD_001.docx`, rồi bấm **Phân tích JD**.
2. Trên rubric do Agent 1 đề xuất: chỉnh sửa nếu cần, bấm **Lưu**, rồi **Đánh dấu HR đã rà soát**.
3. Đổi sang **Hiring Manager** và bấm **Phê duyệt & khóa rubric**.
4. Quay về **HR**: ở trang JD, phần **Sàng lọc CV**, tải 5 file `data/cv_samples/JD_001/CV_00*.pdf`.
5. Xem lượt sàng lọc: trạng thái đọc CV, điểm, cờ Must-have, shortlist tham khảo, Radar Chart, bảng so sánh. Bấm từng mã ứng viên để xem bằng chứng theo tiêu chí và câu hỏi phỏng vấn.
6. Ở vai trò HR, bấm **Hiện danh tính** để xem bảng ánh xạ `CAND-xxx` ↔ họ tên. Hiring Manager không thấy nút này.

## Kiểm thử và đánh giá

```bash
cd backend
.venv\Scripts\python -m pytest
```

- 137 test, chạy với LLM giả và DB `recruit_test`, không tốn quota Gemini.
- Các nhóm test: schema; đọc PDF/DOCX và edge case; ẩn danh PII; vòng đời rubric và phân quyền vai trò; ràng buộc DB; Evidence Validator; scoring (tính xác định); vòng đánh giá lại và hạ trạng thái; chống prompt injection; Output Guardrail; so sánh và Radar; RAG; checkpointer; script eval.
- Eval trên benchmark: xem [data/benchmark/LABELING_GUIDE.md](data/benchmark/LABELING_GUIDE.md), rồi chạy `python evals/run_eval.py --run-id <id>`.
- Self-consistency (độ ổn định, không phải độ chính xác): so các lượt đã chạy bằng `python evals/self_consistency.py --run-ids 5 6 7`, hoặc tự chạy lặp bằng `python evals/self_consistency.py --execute --rubric-id 1 --repeats 3 --cv <file CV>...` (tốn quota). Báo cáo được lưu vào `evals/reports/`.
- Kiểm tra PII và công bằng trên kết quả đã lưu (không gọi LLM): `python evals/pii_audit.py`. Lệnh trả mã lỗi 1 nếu có rò rỉ.
- Langfuse: điền `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` và `LANGFUSE_HOST` trong `backend/.env`. Khi để trống, tracing tự tắt. Chỉ các trường trong danh sách cho phép được gửi đi: tên và phiên bản prompt, model, số lần thử, độ trễ, số token, mã lỗi, mã lượt chạy. Mã trace được lưu ở `screening_runs.langfuse_trace_id`.

## Vai trò người dùng

MVP **không có đăng nhập**. Vai trò (HR / Hiring Manager) được chọn trên giao diện và gửi qua header `X-Role`. Backend kiểm tra vai trò cho các thao tác:
- rà soát rubric: chỉ HR;
- phê duyệt và khóa rubric: chỉ Hiring Manager;
- xem bảng danh tính ứng viên: chỉ HR.

Đây là **mô phỏng cho demo, không phải bảo mật production**.

## Giới hạn đã biết

- **Gói Gemini miễn phí giới hạn cả số lượt mỗi phút lẫn mỗi ngày.** Khi chạm giới hạn theo phút, hệ thống tự chờ theo thời gian Google yêu cầu rồi gọi lại (tối đa 3 lần). Khi hết quota ngày, lượt sàng lọc ghi lỗi cho từng CV. Quota ngày chỉ khoảng 20 lượt/model. Một lượt 5 CV cần khoảng 15–35 lượt gọi. Đặt `STRUCTURE_CV_ENABLED=false` sẽ bớt 1 lượt gọi cho mỗi CV mà không ảnh hưởng điểm.
- Không có OCR: CV dạng ảnh được gắn `needs_ocr` và không được chấm điểm.
- Việc phát hiện bố cục nhiều cột và tên không có nhãn ("Họ tên:") dùng heuristic. Khi không chắc chắn, hệ thống gắn cờ `needs_review` để HR kiểm tra.
- Benchmark nhỏ (6 ca). Kết quả eval là phân tích lỗi theo từng ca, không phải độ chính xác tổng quát.
- CV_004 và CV_005 của JD_001 là CV tổng hợp do AI sinh, chỉ dùng cho demo. Toàn bộ dữ liệu mẫu dùng PII giả.
- Không có HTTPS, sao lưu hay chính sách lưu trữ dữ liệu (ngoài phạm vi MVP).
