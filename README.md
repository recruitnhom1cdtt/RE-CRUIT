# RE:CRUIT

Hệ thống AI Agent hỗ trợ HR sàng lọc CV theo từng tiêu chí của Job Description (JD), dựa trên **bằng chứng có thể kiểm chứng**, và đề xuất câu hỏi phỏng vấn cho từng ứng viên.

> **AI đề xuất – hệ thống kiểm chứng – con người quyết định.**
> HR / Recruiter vận hành hệ thống. Hiring Manager phê duyệt rubric và quyết định shortlist chuyên môn. Hệ thống không tự động tuyển hay loại ứng viên.

- **Bản chạy trực tuyến:** https://re-cruit-zeta.vercel.app (cần mã truy cập do nhóm cung cấp)
- **Mã nguồn:** nhánh `main` (bản chính thức); nhánh `web-dung-thu` là nhánh Vercel/Render tự triển khai, có cùng nội dung.

## Phạm vi bài toán

Hệ thống chạy được với JD và CV của bất kỳ vị trí nào. Phạm vi **được nhóm kiểm định chất lượng** (benchmark có nhãn người) là vị trí **thực tập sinh và mới tốt nghiệp** khối **phân tích nghiệp vụ và công nghệ**: Business Analyst, AI Business Analyst, tư vấn triển khai ERP. Chi tiết phạm vi, lý do chọn và bảng đối chiếu đề bài: [docs/PHAM_VI_VA_DE_BAI.md](docs/PHAM_VI_VA_DE_BAI.md).

## Trạng thái (bản hoàn thiện, 19/11/2026)

| Phần | Trạng thái |
|---|---|
| Agent 1 – Phân tích JD, đề xuất rubric; HR rà soát, Hiring Manager phê duyệt và khóa | ✅ Mỗi tiêu chí kèm câu căn cứ trích từ JD, Python kiểm tra câu đó có nguyên văn trong JD. Tự loại yêu cầu phân biệt đối xử ("ưu tiên nam") và yêu cầu không kiểm chứng được qua CV. Cảnh báo rubric có dấu hiệu JD mơ hồ |
| Agent 2 – Đọc CV PDF/DOCX, ẩn danh PII, gán `CAND-xxx` | ✅ Gắn cờ CV nhiều cột, CV quá ít nội dung, nghi chèn lệnh, ẩn danh chưa chắc chắn |
| Agent 3 – Đánh giá theo tiêu chí, Evidence Validator 2 lớp, đánh giá lại tối đa 2 lần, Python scoring, cờ Must-have | ✅ |
| Agent 4 – Shortlist tham khảo, biểu đồ Radar, bảng so sánh, câu hỏi phỏng vấn, Output Guardrail | ✅ Mỗi ứng viên có **tối thiểu 4 câu hỏi**: "Xác minh" cho tiêu chí thiếu bằng chứng, "Đào sâu" cho tiêu chí CV đã nêu (kể cả ứng viên 100 điểm). Mỗi câu kèm dấu hiệu câu trả lời tốt (prompt v3) |
| AI cho vòng phỏng vấn (có kiểm chứng) | ✅ **Điểm cần làm rõ trong CV**: AI rà CV đã ẩn danh, mỗi điểm phải kèm trích dẫn có thật trong CV, câu hỏi qua Output Guardrail. **AI đánh giá câu trả lời**: ghi chú phỏng vấn được che PII; AI nhận định từng dấu hiệu kèm trích dẫn từ ghi chú (trích dẫn không có thật → "chưa đạt"); điểm gợi ý 1–5 do Python tính; người phỏng vấn chốt điểm |
| Quyết định của con người, Skill Gap | ✅ HR/HM tự ghi quyết định (Cần cân nhắc / Mời phỏng vấn / Không phù hợp), AI không điền sẵn; Skill Gap tổng hợp từ trạng thái tiêu chí |
| Quản lý vị trí và CV | ✅ Trang vị trí có tab Ứng viên kèm **thống kê** (phân bố điểm, tỷ lệ đáp ứng từng tiêu chí) và **Radar chọn tự do tối đa 3 ứng viên** so với trung bình vị trí, Rubric, Sàng lọc CV, Nội dung JD; sửa tên vị trí và phòng ban; ẩn vị trí; **xóa vị trí** và **xóa từng CV** (chỉ HR, có xác nhận, có ghi nhật ký); chấm lại CV bị lỗi do Gemini |
| LangGraph – 1 workflow có state chung, conditional edges, điểm dừng chờ duyệt (HITL), PostgreSQL checkpointer | ✅ |
| RAG – từ điển kỹ năng, khung năng lực, ngân hàng câu hỏi phỏng vấn (pgvector) | ✅ 66 mục nhóm đã duyệt (24 + 7 + 35) |
| Benchmark và eval | ✅ 21 ca, 5 JD: khớp nhãn **79,1%**, trích dẫn có thật trong CV **97,6%**, bằng chứng được chấp nhận đúng **97,4%**, ổn định khi chạy lặp **90%**. Thêm bộ bổ sung 10 ca (2 JD), nhãn 2 thành viên gán độc lập (không gợi ý AI): hệ thống khớp **78,0%** ở chỗ hai người cùng đồng ý (hai người khớp nhau 71,9%). Công cụ: `scripts/holdout_eval.py`. Xem [evals/reports/TONG_HOP_benchmark_20261118.md](evals/reports/TONG_HOP_benchmark_20261118.md) |
| Observability – Langfuse Cloud | ✅ Đang bật trên bản web. Mỗi lượt là một trace, mỗi lời gọi Gemini là một generation; **chỉ gửi siêu dữ liệu, không gửi văn bản CV hay PII**. `/api/health` có mục `langfuse_auth` cho biết khóa có hợp lệ |
| Giao diện | ✅ Next.js + Astryx, tông navy – cam, tiếng Việt; hộp xác nhận cho thao tác không hoàn tác; xuất CSV |
| Triển khai trực tuyến | ✅ Vercel (frontend) + Render (backend) + Neon (PostgreSQL + pgvector). Xem [docs/TRIEN_KHAI_WEB.md](docs/TRIEN_KHAI_WEB.md) |
| Docker Compose | ⚠️ Đã viết `docker-compose.yml` nhưng **chưa chạy thử** (máy dev chưa bật ảo hóa / WSL2) |

Kế hoạch, các quyết định đã chốt và rủi ro: [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md). Đặc tả kỹ thuật khớp với code: [docs/TECHNICAL_SPEC.md](docs/TECHNICAL_SPEC.md).

## Kiến trúc

```
Next.js (frontend) ──HTTP + header X-Role (+ X-Access-Key trên web)──▶ FastAPI (backend)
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
                     │
                     ▼
        Langfuse Cloud (chỉ siêu dữ liệu)
```

Nguyên tắc cài đặt chính:
- **PII được tách bằng luật cố định trước mọi lời gọi LLM.** Bảng danh tính lưu riêng; giao diện hiện tên ứng viên cho HR và Hiring Manager, email và số điện thoại chỉ HR xem; mỗi lần đọc bảng danh tính đều ghi audit.
- **Bằng chứng phải qua 2 lớp kiểm chứng:**
  - Quote Existence: luật cố định kiểm tra trích dẫn có thật trong CV.
  - Support Correctness: luật cố định cộng một lượt LLM kiểm chứng độc lập.
  - Chỉ những trích dẫn qua cả hai lớp mới được giữ trạng thái `supported` / `partial`.
- **Điểm chỉ do Python tính** theo rubric đã khóa: supported 100%, partial 50%, missing và insufficient_information 0%.
- **Rubric đã khóa là bất biến**, kể cả ở tầng DB (trigger chặn UPDATE/DELETE). Không thể sàng lọc khi rubric chưa khóa: chặn ở API, workflow và DB. Rubric đã khóa chỉ bị xóa khi HR **xóa cả vị trí** (giao dịch bật cờ `recruit.purge`, có audit); UPDATE luôn bị chặn.
- **Rubric truy vết được về JD.** Mỗi tiêu chí lưu câu căn cứ trong JD. Câu nào không khớp nguyên văn JD sẽ bị gắn cờ "⚠ Căn cứ chưa khớp JD" để HR xem lại.

## Cấu trúc thư mục

```
backend/
  app/agents/        graph.py (LangGraph), nodes/ (job_analysis, cv_parsing, screening, copilot), prompts/ (có version)
  app/services/      documents, normalization, pii, validator, scoring, comparison, question_guardrail,
                     rubrics, runs, results, decisions, deletion, analytics, interview_ai, llm
  app/tools/         tool registry có schema
  app/rag/           nạp + truy xuất tri thức (pgvector)
  app/api/           jobs, rubrics, runs, feedback
  migrations/        Alembic 0001–0011 (kèm trigger bảo vệ rubric đã khóa)
  tests/             pytest (LLM giả, DB test)
frontend/            Next.js 15 + TypeScript + Tailwind + Astryx (design system) + Recharts
data/
  jd_samples/, cv_samples/   JD/CV mẫu gốc (tổng hợp, PII giả) – không sửa
  edge_cases/                file lỗi/scan/2 cột/prompt injection để kiểm thử
  knowledge_base/            3 nguồn tri thức RAG (nhóm đã duyệt)
  benchmark/                 JD/CV benchmark (jds/, cvs/), rubric khóa (rubrics/), nhãn (labels/),
                             gợi ý nhãn của Claude (prelabels_claude.json), hướng dẫn gán nhãn, file Excel gán nhãn
  manifest.yaml              phân chia demo / benchmark / edge case, phạm vi bài toán
docs/                        đặc tả kỹ thuật, kế hoạch, phạm vi & đối chiếu đề bài, triển khai web,
                             hướng dẫn cài đặt (Word), history/
evals/run_eval.py            so kết quả với nhãn người
evals/self_consistency.py    đo độ ổn định khi chạy lặp
evals/pii_audit.py           kiểm tra PII rò rỉ ngoài bảng danh tính
evals/reports/               báo cáo eval (có bản tổng hợp benchmark)
scripts/                     setup-windows.ps1, start-db.ps1, run_screening.py, ingest_knowledge.py,
                             label_sheet.py, holdout_eval.py, make_demo_cvs.py, make_edge_cases.py, make_label_templates.py
render.yaml                  cấu hình backend trên Render
```

## Chạy local trên Windows (không dùng Docker)

Cách nhanh nhất: chạy `powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1` (tự cài Python, Node.js, PostgreSQL + pgvector, tạo `.env`, chạy migration). Hướng dẫn cho người không chuyên: `docs/HUONG_DAN_CAI_DAT_RE-CRUIT.docx` và [CLAUDE.md](CLAUDE.md).

Cài thủ công: cần Python 3.11, Node.js LTS, PostgreSQL 16 có `pgvector`, và Gemini API key.

**1. Database.** PostgreSQL bản conda-forge không phải Windows service. Sau mỗi lần khởi động lại máy, chạy:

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

Trong `backend/.env`, điền `DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_MODEL` (khuyến nghị `gemini-3.5-flash-lite`: nhanh, dùng cho benchmark và bản web; `gemini-3.5-flash` dùng được nhưng chậm hơn nhiều lần) và `GEMINI_EMBEDDING_MODEL` (`gemini-embedding-001`). Langfuse là tùy chọn: điền `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`.

**3. Frontend**

```bash
cd frontend
npm install
npm run dev
```

Mở http://localhost:3000 và kiểm tra http://localhost:8000/api/health. Ở lần chạy đầu, backend tự nạp 66 mục tri thức RAG (cần `GEMINI_API_KEY`); muốn nạp thủ công: `backend\.venv\Scripts\python scripts\ingest_knowledge.py`.

## Kịch bản demo

1. Chọn vai trò **HR**, vào **Vị trí tuyển dụng**, bấm **Tải lên và mở JD** với file `data/jd_samples/JD_001.docx`, rồi bấm **Phân tích JD và đề xuất rubric**.
2. Trên rubric do Agent 1 đề xuất: chỉnh sửa nếu cần, bấm **Lưu thay đổi**, rồi **Đánh dấu HR đã rà soát**.
3. Đổi sang **Hiring Manager** và bấm **Phê duyệt và khóa rubric**.
4. Quay về **HR**: ở trang vị trí, tab **Sàng lọc CV**, chọn 2–5 file `data/cv_samples/JD_001/CV_00*.pdf` rồi bấm chạy.
5. Xem lượt sàng lọc: trạng thái đọc CV, điểm, cờ Must-have, số câu hỏi phỏng vấn, shortlist tham khảo, biểu đồ Radar, bảng so sánh, nút xuất CSV.
6. Bấm một ứng viên: bằng chứng từng tiêu chí, **Skill Gap**, câu hỏi phỏng vấn "Xác minh" / "Đào sâu" kèm dấu hiệu câu trả lời tốt. Bấm **"AI rà CV trước phỏng vấn"** để có các điểm cần làm rõ; dưới mỗi câu hỏi, ghi tóm tắt câu trả lời rồi bấm **"AI đánh giá câu trả lời"**, sau đó chọn điểm 1–5. Cuối cùng ghi **Quyết định của con người**.
7. Tab **Ứng viên** của vị trí tổng hợp mọi ứng viên qua các lượt (tìm theo tên, lọc theo quyết định), có thống kê và Radar chọn tự do.

## Kiểm thử và đánh giá

```bash
cd backend
.venv\Scripts\python -m pytest
```

- **196 test**, chạy với LLM giả và DB `recruit_test`, không tốn quota Gemini.
- Các nhóm test: schema; đọc PDF/DOCX và edge case; ẩn danh PII; vòng đời rubric và phân quyền vai trò; ràng buộc DB; Evidence Validator; scoring (tính xác định); vòng đánh giá lại và hạ trạng thái; chống prompt injection; Output Guardrail và câu hỏi "Đào sâu"; so sánh và Radar; RAG; checkpointer; Langfuse (chỉ gửi trường cho phép); quyết định, chấm lại CV lỗi; xóa CV và xóa vị trí (rubric đã khóa vẫn không sửa được); thống kê vị trí; AI vòng phỏng vấn (trích dẫn bịa bị hạ, điểm gợi ý do Python tính, ghi chú được che PII, câu hỏi phân biệt đối xử bị chặn).
- Eval trên benchmark: xem [data/benchmark/LABELING_GUIDE.md](data/benchmark/LABELING_GUIDE.md), rồi chạy `python evals/run_eval.py --run-id <id>`. Nhãn của 21 ca do Claude gợi ý trước và 2 thành viên duyệt mỗi ca; người duyệt đổi 5/220 trạng thái. Báo cáo eval ghi rõ nguồn nhãn này.
- Chấm benchmark không cần giao diện: `python scripts/run_screening.py --rubric-id <id> --no-structure --cv <file>...`.
- Self-consistency (độ ổn định, không phải độ chính xác): `python evals/self_consistency.py --run-ids 12 13 14`, hoặc chạy lặp bằng `--execute` (tốn quota).
- Kiểm tra PII và công bằng trên kết quả đã lưu (không gọi LLM): `python evals/pii_audit.py`. Lệnh trả mã lỗi 1 nếu có rò rỉ.

## Vai trò người dùng

MVP **không có đăng nhập**. Vai trò (HR / Hiring Manager) được chọn trên giao diện và gửi qua header `X-Role`; bản web thêm một mã truy cập dùng chung. Backend kiểm tra vai trò cho các thao tác:
- tải JD, rà soát rubric, sàng lọc, chấm lại CV lỗi, sửa/ẩn/xóa vị trí, xóa CV: chỉ HR;
- phê duyệt và khóa rubric: chỉ Hiring Manager;
- ghi quyết định cho ứng viên: cả HR và Hiring Manager;
- xem tên ứng viên: cả hai vai trò; email và số điện thoại: chỉ HR. AI vẫn chỉ nhận CV đã ẩn danh.

Đây là **mô phỏng cho demo, không phải bảo mật production**.

## Giới hạn đã biết

- **Gói Gemini miễn phí giới hạn số lượt mỗi phút và mỗi ngày** (khoảng 20 lượt/model/ngày). Một CV cần khoảng 2–6 lượt gọi. Khi chạm giới hạn theo phút, hệ thống tự chờ rồi gọi lại; khi hết quota ngày, CV bị ghi lỗi và có thể **chấm lại** sau.
- Không có OCR: CV dạng ảnh được gắn `needs_ocr` hoặc cảnh báo "CV quá ít nội dung".
- Phát hiện bố cục nhiều cột và tên không có nhãn dùng heuristic; khi không chắc chắn, hệ thống gắn cờ `needs_review`.
- Benchmark nhỏ (21 ca, 5 JD), nhãn không hoàn toàn độc lập (Claude gợi ý trước), chấm bằng `gemini-3.5-flash-lite`. Kết quả là phân tích lỗi, không phải độ chính xác tổng quát.
- Mỗi JD được hiểu là một vị trí; JD gộp nhiều vị trí cần tách trước hoặc rà soát rubric kỹ.
- Chưa có đăng nhập thật, sao lưu và chính sách tự động xóa dữ liệu theo thời hạn. Nút chấm lại CV lỗi cần file gốc còn trên máy chủ; bản web gói miễn phí có thể mất file khi Render khởi động lại.
- PostgreSQL local chạy bằng tay; nếu DB tắt, chạy lại `scripts/start-db.ps1`.
- Dữ liệu mẫu trong repo dùng PII giả (CV_004, CV_005 của JD_001 do AI sinh). Không đưa CV có thông tin cá nhân lên GitHub.
