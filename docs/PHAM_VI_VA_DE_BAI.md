# Phạm vi bài toán và đối chiếu đề bài

## Phạm vi bài toán

**Bài toán:** hỗ trợ HR sàng lọc CV dựa trên bằng chứng. Hệ thống chạy được với JD và CV của mọi vị trí; phạm vi nhóm **kiểm định chất lượng** là vị trí **thực tập sinh và mới tốt nghiệp** khối **phân tích nghiệp vụ và công nghệ** (Business Analyst, AI Business Analyst, tư vấn triển khai ERP, Tester).

| | Trong phạm vi | Ngoài phạm vi |
|---|---|---|
| Đầu vào | JD đã thống nhất; CV PDF/DOCX có chữ, tối đa 10 trang, tối đa 10 CV mỗi lượt | CV dạng ảnh (cần OCR), hồ sơ mạng xã hội, portfolio |
| Đầu ra | Rubric có HR rà soát và Hiring Manager khóa; trạng thái từng tiêu chí kèm trích dẫn; điểm do Python tính; cờ Must-have; shortlist tham khảo; Skill Gap; thống kê vị trí; câu hỏi phỏng vấn, điểm cần làm rõ trong CV, AI đánh giá câu trả lời; quyết định do con người ghi | Quyết định tuyển hay loại tự động; đăng tin, đặt lịch, gửi email; tích hợp phần mềm tuyển dụng khác |
| Người dùng | HR vận hành; Hiring Manager phê duyệt rubric và quyết định | Ứng viên |

**Lý do chọn:** với thực tập sinh, bằng chứng nằm rải rác trong đồ án, cuộc thi, ngoại khóa nên dễ bỏ sót khi đọc thủ công; các vị trí cùng khối dùng chung khung năng lực nên tri thức RAG soạn được đầy đủ và kiểm soát được chất lượng.

## Dữ liệu

| Nhóm | Nội dung | Dùng cho |
|---|---|---|
| Demo | JD_001 + 5 CV (`data/jd_samples`, `data/cv_samples`) | Trình diễn |
| Benchmark | 5 JD (JD_002–JD_006), 21 ca B01–B21, 220 cặp ca–tiêu chí có nhãn (`data/benchmark`) | Đo chất lượng AI |
| Bộ bổ sung | 2 JD, 10 ca, nhãn 2 thành viên gán độc lập (không lưu trong repo vì chứa thông tin cá nhân) | Đo đồng thuận người–người |
| Edge case | 8 file lỗi, scan, hai cột, chèn lệnh (`data/edge_cases`) | Kiểm thử đọc file và guardrail |

JD_004 (cấp chuyên viên, có yêu cầu "ưu tiên nam") là ca ngoài phạm vi để kiểm tra hệ thống vẫn chạy và tự loại yêu cầu phân biệt đối xử.

## Đối chiếu đề bài

> *Design and build a working MVP, integrating at least: a model, a workflow agent, a RAG or MCP tooling layer, observability, evals, and guardrails. Submission: GitHub link, slides, short introductory video and project demo, brief technical presentation.*

| Yêu cầu | Đáp ứng |
|---|---|
| Working MVP | Next.js + FastAPI, chạy trên máy và trên web (Vercel + Render + Neon); 197 test tự động |
| Model | Gemini 3.5 Flash-Lite (structured output); `gemini-3.5-flash` dùng được qua biến môi trường |
| Workflow agent | LangGraph, 4 agent, điểm dừng chờ người duyệt rubric, trạng thái lưu trong PostgreSQL |
| RAG / tooling | pgvector, 66 mục tri thức đã duyệt; tool registry 6 công cụ có schema |
| Guardrails | Tách PII trước khi gọi AI; kiểm chứng trích dẫn 2 lớp; điểm do Python tính; chặn tiêu chí và câu hỏi phân biệt đối xử; phát hiện chèn lệnh |
| Observability | Langfuse Cloud, chỉ gửi siêu dữ liệu |
| Evals | Benchmark 21 ca (khớp nhãn 79,1%, trích dẫn có thật 97,6%, ổn định 90%); bộ bổ sung 10 ca nhãn độc lập (78,0%); kiểm tra rò rỉ PII |
| GitHub, slide, video, trình bày kỹ thuật | Repo nhánh `main`; slide và video do nhóm nộp kèm |
