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
| Bộ kiểm định | 42 ca, 9 JD, 453 cặp ca–tiêu chí: 21 ca CV do nhóm viết (B01–B21, `data/benchmark`, JD_002–JD_006) và 21 ca CV thật (R, N; JD_01, JD_03, JD_06, JD_07). Mỗi ca 2 thành viên gán nhãn độc lập, không có gợi ý AI | Đo chất lượng AI |
| CV thật | Không lưu trong repo vì chứa thông tin cá nhân; báo cáo chỉ ghi mã ca và số liệu tổng hợp | Đo trên dữ liệu thực tế |
| Edge case | 8 file lỗi, scan, hai cột, chèn lệnh (`data/edge_cases`) | Kiểm thử đọc file và guardrail |

JD_004 (cấp chuyên viên, có yêu cầu "ưu tiên nam") là ca ngoài phạm vi để kiểm tra hệ thống vẫn chạy và tự loại yêu cầu phân biệt đối xử.

## Đối chiếu đề bài

> *Design and build a working MVP, integrating at least: a model, a workflow agent, a RAG or MCP tooling layer, observability, evals, and guardrails. Submission: GitHub link, slides, short introductory video and project demo, brief technical presentation.*

| Yêu cầu | Đáp ứng |
|---|---|
| Working MVP | Next.js + FastAPI, chạy trên máy và trên web (Vercel + Render + Neon); 201 test tự động, CI trên GitHub Actions |
| Model | Gemini 3.5 Flash-Lite (structured output); `gemini-3.5-flash` dùng được qua biến môi trường |
| Workflow agent | LangGraph, 4 agent, điểm dừng chờ người duyệt rubric, trạng thái lưu trong PostgreSQL |
| RAG / tooling | pgvector, 66 mục tri thức đã duyệt; tool registry 6 công cụ có schema |
| Guardrails | Tách PII trước khi gọi AI; kiểm chứng trích dẫn 2 lớp; điểm do Python tính; chặn tiêu chí và câu hỏi phân biệt đối xử; phát hiện chèn lệnh |
| Observability | Langfuse Cloud, chỉ gửi siêu dữ liệu |
| Evals | 42 ca nhãn người độc lập: khớp nhãn 84,5% (lọc từ khóa 55,5%), lệch điểm 7,0 (lọc từ khóa 26,2), trích dẫn có thật 97,1%, ổn định 90%, macro-F1 0,73; quality gate; kiểm tra rò rỉ PII. Xem `evals/reports/KIEM_DINH_nhan_nguoi_20261128.md` |
| GitHub, slide, video, trình bày kỹ thuật | Repo nhánh `main`; slide và video do nhóm nộp kèm |
