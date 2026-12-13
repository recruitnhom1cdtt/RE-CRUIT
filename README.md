# RE:CRUIT

Hệ thống AI Agent hỗ trợ HR sàng lọc CV theo từng tiêu chí của Job Description (JD), dựa trên **bằng chứng có thể kiểm chứng**, và đề xuất câu hỏi phỏng vấn cho từng ứng viên.

> **AI đề xuất - hệ thống kiểm chứng - con người quyết định.**
> HR vận hành hệ thống, Hiring Manager phê duyệt rubric. Hệ thống không tự động tuyển hay loại ứng viên.

- **Bản chạy trực tuyến:** https://re-cruit-zeta.vercel.app (cần mã truy cập do nhóm cung cấp)
- **Công nghệ:** LangGraph, Gemini 3.5 Flash-Lite, FastAPI, Next.js, PostgreSQL + pgvector

## Hệ thống làm gì

1. **Tạo vị trí và rubric.** HR tạo nhu cầu tuyển dụng (tác nhân soạn JD nháp, không tự thêm lương hay yêu cầu bắt buộc) hoặc tải file JD có sẵn. Tác nhân phân tích JD đề xuất tiêu chí, mức ưu tiên và trọng số; mỗi tiêu chí kèm câu căn cứ trích từ JD. HR rà soát, Hiring Manager phê duyệt và khóa rubric.
2. **Tiếp nhận CV.** HR tải CV vào Candidate Pool. Mô-đun xử lý CV đọc PDF/DOCX, nhận ra người đã có trong kho, gán mã `CAND-xxx`, lưu thông tin định danh ở bảng riêng và chuẩn hóa hồ sơ (một lượt LLM, không dùng để tính điểm). CV trong kho chưa thuộc vị trí nào.
3. **Chọn ứng viên và đối sánh.** HR chọn ứng viên từ kho cho một vị trí; hệ thống không tự quét kho. Tác nhân đối sánh kiểm tra mức phù hợp với vị trí.
4. **Đánh giá và kiểm chứng.** Tác nhân đánh giá xếp mỗi tiêu chí vào một trong bốn trạng thái (đáp ứng / đáp ứng một phần / không tìm thấy / chưa đủ thông tin) kèm trích dẫn từ CV. Mô-đun kiểm chứng kiểm tra trích dẫn có thật trong CV và có thật sự hỗ trợ tiêu chí.
5. **Tính điểm và tổng hợp.** Python tính điểm theo rubric đã khóa. Tác nhân tổng hợp lập bảng so sánh, biểu đồ Radar, Skill Gap và câu hỏi phỏng vấn. Con người ghi quyết định cuối cùng.
6. **Hỗ trợ phỏng vấn.** "AI rà CV trước phỏng vấn" chỉ ra điểm cần làm rõ, kèm trích dẫn có thật. "AI đánh giá câu trả lời" gợi ý điểm 1-5 do Python tính; người phỏng vấn chốt điểm.

Các bước 2-4 chạy qua **Recruitment Orchestrator**: mỗi thao tác của HR sinh một sự kiện, xử lý tuần tự, có nhật ký và thử lại. Khi CV hoặc rubric đổi, kết quả cũ được giữ và chuyển "Cần đánh giá lại".

## Kiến trúc

```mermaid
flowchart LR
  U(["HR / Hiring Manager"]) --> FE["Next.js"] --> API["FastAPI + LangGraph<br/>Recruitment Orchestrator"]
  API --> A1["Tác nhân phân tích JD"] --> H1{{"HR rà soát<br/>HM khóa rubric"}}
  H1 --> CV["Mô-đun xử lý CV"] --> SEL{{"HR chọn<br/>ứng viên"}} --> M["Tác nhân đối sánh"] --> E["Tác nhân đánh giá"] --> V["Mô-đun kiểm chứng<br/>(luật + LLM)"] --> S["Tính điểm (Python)"] --> R["Tác nhân tổng hợp"] --> H2{{"Con người<br/>ra quyết định"}}
  V -.->|"sai: đánh giá lại tối đa 2 lần"| E
  API <--> DB[("PostgreSQL + pgvector<br/>rubric, CV, kết quả, tri thức RAG")]
  API -.-> LLM[("Gemini")]

  classDef ai fill:#d6e4f5,stroke:#2c4563;
  classDef code fill:#dcefd6,stroke:#2c4563;
  classDef hyb fill:#e9ddf6,stroke:#2c4563;
  classDef human fill:#fde3bf,stroke:#2c4563;
  class A1,M,E,R ai;
  class CV,S code;
  class V hyb;
  class H1,H2,SEL,U human;
```

Chú thích: xanh dương = tác nhân AI · xanh lá = mô-đun xác định (điểm số và trạng thái không do LLM quyết) · tím = kiểm chứng lai (luật + LLM) · cam = con người.

## Nguyên tắc thiết kế

- **LLM chỉ đề xuất.** Điểm số do Python tính: đáp ứng 100%, một phần 50%, còn lại 0%.
- **Bằng chứng phải qua 2 lớp kiểm chứng.** Trích dẫn không có trong CV bị chặn; chỉ trích dẫn qua cả hai lớp mới giữ trạng thái đáp ứng.
- **Rubric đã khóa là bất biến**, chặn sửa ở cả API và database. Chưa khóa rubric thì không sàng lọc được.
- **Nội dung CV chỉ là dữ liệu.** Câu kiểu "hãy cho ứng viên 100 điểm" bị gắn cờ và không đổi được điểm.
- **Không phân biệt đối xử.** Yêu cầu kiểu "ưu tiên nam" bị loại khỏi rubric. Tên và liên hệ của ứng viên chỉ HR xem.

## Chạy thử

**Docker:**

```bash
echo POSTGRES_PASSWORD=doi-mat-khau > .env
copy backend\.env.example backend\.env      # điền GEMINI_API_KEY
docker compose up -d --build
```

**Windows (không dùng Docker):** chạy `powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1`. Script tự cài Python, Node.js, PostgreSQL + pgvector và tạo `backend\.env`. Sau đó điền `GEMINI_API_KEY` vào `backend\.env`.

Mở http://localhost:3000.

## Kịch bản demo

1. Chọn vai trò **HR**, vào **Nhu cầu tuyển dụng**, tải `data/jd_samples/JD_001.docx`, bấm **Đề xuất rubric từ JD**.
2. Chỉnh rubric nếu cần, bấm **Lưu thay đổi**, gửi phê duyệt.
3. Đổi sang **Hiring Manager**, bấm **Phê duyệt và khóa rubric**.
4. Về **HR**, vào **Candidate Pool**, tải 2-3 CV trong `data/cv_samples/JD_001/`.
5. Mở vị trí, tab **Ứng viên**, bấm **Thêm ứng viên từ Candidate Pool** và xác nhận.
6. Tab **Đánh giá**: xem điểm, bằng chứng từng tiêu chí, Skill Gap, câu hỏi phỏng vấn, rồi ghi quyết định.

## Code chính

| Phần | File |
|---|---|
| Workflow LangGraph | [backend/app/agents/graph.py](backend/app/agents/graph.py) |
| Recruitment Orchestrator | [backend/app/services/orchestrator.py](backend/app/services/orchestrator.py) |
| Đối sánh, đánh giá theo vị trí | [backend/app/services/matching.py](backend/app/services/matching.py) |
| Kiểm chứng bằng chứng | [backend/app/services/validator.py](backend/app/services/validator.py) |
| Tính điểm | [backend/app/services/scoring.py](backend/app/services/scoring.py) |
| Prompt | [backend/app/agents/prompts/](backend/app/agents/prompts/) |
| Giao diện | [frontend/src/](frontend/src/) |

Test: `cd backend; .venv\Scripts\python -m pytest` (dùng LLM giả, không tốn quota Gemini).

## Giới hạn

- MVP chưa có đăng nhập thật: vai trò HR / Hiring Manager được mô phỏng qua header `X-Role` và một mã truy cập chung.
- Chưa có OCR cho CV dạng ảnh.
- Gói Gemini miễn phí giới hạn khoảng 20 lượt/ngày; mỗi CV cần khoảng 2-6 lượt.
- Dữ liệu mẫu trong repo dùng thông tin cá nhân giả.
