# RE:CRUIT

Hệ thống AI Agent hỗ trợ HR sàng lọc CV theo từng tiêu chí của JD, dựa trên bằng chứng có thể kiểm chứng, và đề xuất câu hỏi phỏng vấn.
**AI đề xuất – hệ thống kiểm chứng – con người quyết định.** HR vận hành hệ thống; Hiring Manager phê duyệt rubric và quyết định shortlist chuyên môn.

> **Trạng thái thực tế (14/11/2026): Giai đoạn 1 – Đặc tả & nền tảng.**
> Đã có: data contract (Pydantic), schema PostgreSQL + pgvector kèm migration và các ràng buộc ở tầng DB, khung workflow LangGraph (node giả), trang trạng thái hệ thống và bộ chọn vai trò.
> **Chưa có**: Agent 1–4, phân tích JD, parsing CV, screening, scoring, so sánh, Radar Chart, câu hỏi phỏng vấn, RAG, Langfuse. Kế hoạch chi tiết xem [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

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
