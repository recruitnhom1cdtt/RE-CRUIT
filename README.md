# RE:CRUIT

Hệ thống AI Agent hỗ trợ HR sàng lọc CV theo từng tiêu chí của JD, dựa trên bằng chứng có thể kiểm chứng, và đề xuất câu hỏi phỏng vấn.
**AI đề xuất – hệ thống kiểm chứng – con người quyết định.** HR vận hành hệ thống; Hiring Manager phê duyệt rubric và quyết định shortlist chuyên môn.

> **Trạng thái thực tế (14/11/2026): xong Giai đoạn 2 – JD → Rubric.**
> Đã có:
> - Tải JD (PDF/DOCX). Agent 1 (Gemini `gemini-3.5-flash`) phân tích JD và đề xuất rubric. Python gán mã tiêu chí, trọng số mặc định 60/30/10 và chuẩn hóa tổng về 100.
> - Giao diện cho HR sửa và rà soát rubric, Hiring Manager phê duyệt và khóa. Rubric đã khóa không sửa được, kể cả ở tầng DB.
> - Data contract, schema PostgreSQL + pgvector, khung workflow LangGraph có điểm dừng chờ duyệt.
> - Phần đọc PDF/DOCX và chuẩn hóa văn bản ở mức cơ bản.
>
> - **Giai đoạn 3 – CV Parsing & Privacy:**
>   - HR tải tối đa 10 CV (PDF/DOCX) với một rubric đã khóa. Mỗi CV được xử lý độc lập, một CV lỗi không làm hỏng cả lượt.
>   - Trạng thái đọc CV: `parsed` / `needs_ocr` / `parse_failed` / `unreadable_file`, kèm cảnh báo nhiều cột hoặc nghi prompt injection.
>   - Thông tin cá nhân được tách bằng luật cố định **trước** khi gửi Gemini, và gán mã `CAND-xxx`. Chỉ HR xem được bảng ánh xạ danh tính, mỗi lần xem đều ghi audit.
>
> - **Giai đoạn 4 – Screening & Evidence (code xong, CHƯA chạy thật được vì hết quota Gemini miễn phí):**
>   - Agent 3 gán trạng thái và trích dẫn cho từng tiêu chí.
>   - Evidence Validator có 2 lớp: Quote Existence (luật cố định) và Support Correctness (luật + LLM kiểm chứng độc lập).
>   - Đánh giá lại tối đa 2 lần, sau đó hạ trạng thái. Python tính điểm và cờ Must-have.
>   - Trang bằng chứng theo tiêu chí. Lỗi chấm điểm (ví dụ hết quota) hiển thị rõ cho HR.
>
> - **Giai đoạn 5 – Agent 4 (code xong, mới kiểm tra bằng LLM giả, CHƯA chạy thật):**
>   - Shortlist tham khảo xếp theo điểm, kèm giải thích dựng từ dữ liệu, không có ngưỡng loại.
>   - Radar Chart theo nhóm năng lực (tối đa 3 ứng viên, có bảng số liệu) và bảng so sánh theo tiêu chí.
>   - Interview Copilot: 1 lượt gọi Gemini cho cả lượt sàng lọc. Output Guardrail loại câu hỏi phân biệt đối xử hoặc không gắn tiêu chí chưa được chứng minh.
>
> - **RAG (code xong, CHƯA nạp dữ liệu):**
>   - Ba nguồn tri thức nháp trong `data/knowledge_base/` do AI soạn, **chờ nhóm duyệt**. Script nạp từ chối file chưa `approved`.
>   - Truy xuất bằng pgvector cho Agent 1 (đề xuất rubric) và Interview Copilot. Nếu embedding lỗi thì chuyển sang tìm theo từ khóa.
> - **Benchmark & eval:** hướng dẫn gán nhãn `data/benchmark/LABELING_GUIDE.md`, script sinh mẫu nhãn, `evals/run_eval.py` (báo cáo riêng Quote Existence và Support Correctness). **Chưa có nhãn**: cần người của nhóm gán.
>
> **Chưa có**: Langfuse (cần khóa), PostgreSQL checkpointer (F28), Docker (máy chưa bật ảo hóa).
>
> **Lưu ý vận hành:** PostgreSQL local không phải Windows service. Sau khi khởi động lại máy hoặc đóng Claude Desktop, chạy `scripts/start-db.ps1`. Kế hoạch chi tiết xem [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

## Cấu trúc

```
backend/    FastAPI + LangGraph + SQLAlchemy/Alembic (Python 3.11)
frontend/   Next.js 15 (App Router, TypeScript, Tailwind)
data/       JD/CV mẫu tổng hợp + manifest.yaml (demo / benchmark)
docker-compose.yml   PostgreSQL(pgvector) + backend + frontend — CHƯA kiểm chứng
```

## Chạy local (không dùng Docker)

Yêu cầu: Python 3.11, Node.js 24 LTS, PostgreSQL 16 có extension `pgvector`.

```bash
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env    # rồi điền DATABASE_URL, GEMINI_API_KEY, GEMINI_MODEL
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

```bash
cd frontend
npm install
npm run dev               # http://localhost:3000
```

Kiểm tra: `GET http://localhost:8000/api/health`.

## Kiểm thử

```bash
cd backend
.venv\Scripts\python -m pytest
```

Test DB chạy trên database `recruit_test` (cấu hình qua `TEST_DATABASE_URL`) và sẽ bị bỏ qua (skip) nếu không kết nối được.

## Vai trò người dùng

MVP **không có đăng nhập**. Vai trò (HR / Hiring Manager) được chọn trên giao diện và gửi qua header `X-Role`. Backend kiểm tra vai trò cho các thao tác: HR rà soát rubric, Hiring Manager phê duyệt và khóa rubric, chỉ HR xem bảng ánh xạ danh tính ứng viên. Đây là **mô phỏng cho demo, không phải bảo mật production**.

## Giới hạn đã biết

- Docker Compose chưa được chạy thử.
- Chưa cấu hình Gemini nên mọi chức năng AI chưa hoạt động.
- CV_004 và CV_005 của JD_001 là CV tổng hợp do AI sinh (PII giả), chỉ dùng cho demo, đang chờ nhóm rà soát.
