# Phạm vi bài toán và kế hoạch hoàn thiện bài nộp

## 1. Phạm vi bài toán (nhóm tự đặt)

**Bài toán:** hỗ trợ HR **sàng lọc CV dựa trên bằng chứng** cho vị trí **thực tập sinh và mới tốt nghiệp** thuộc khối **phân tích nghiệp vụ và công nghệ**, tại doanh nghiệp phần mềm vừa và nhỏ.

| | Trong phạm vi | Ngoài phạm vi |
|---|---|---|
| **Vị trí** | Business Analyst, AI Business Analyst, tư vấn triển khai ERP; cấp thực tập hoặc mới tốt nghiệp | Vị trí cấp cao, khối kinh doanh, sản xuất… Hệ thống vẫn chạy được nhưng không được đánh giá |
| **Đầu vào** | JD đã thống nhất; CV dạng PDF/DOCX có chữ, tối đa 10 trang, tối đa 10 CV mỗi lượt | CV scan (cần OCR), hồ sơ trên mạng xã hội, portfolio |
| **Đầu ra** | Rubric có HR rà soát và Hiring Manager khóa; trạng thái từng tiêu chí kèm trích dẫn; điểm tính bằng Python; cờ Must-have; shortlist tham khảo; Skill Gap; quyết định do HR/Hiring Manager tự ghi; câu hỏi phỏng vấn gợi ý | Quyết định tuyển hay loại (con người quyết định); đăng tin, đặt lịch, gửi email; tích hợp phần mềm tuyển dụng khác |
| **Người dùng** | HR vận hành; Hiring Manager phê duyệt rubric và quyết định shortlist | Ứng viên |

**Vì sao chọn phạm vi này:**
- Với thực tập sinh, bằng chứng nằm rải rác trong đồ án, cuộc thi, ngoại khóa. Đọc thủ công dễ bỏ sót hoặc chấm cảm tính, nên đây là chỗ AI hỗ trợ có ích nhất.
- Các vị trí cùng khối dùng chung một khung năng lực. Nhờ vậy tri thức RAG (từ điển kỹ năng, khung năng lực, ngân hàng câu hỏi) soạn được đầy đủ và kiểm soát được chất lượng.

**Dữ liệu:**

| JD | Vị trí | Dùng cho |
|---|---|---|
| JD_001 | BA thực tập (nghiệp vụ nhân sự) | Demo |
| JD_002, JD_003 | BA thực tập (tiếng Việt, tiếng Anh) | Benchmark B01–B06 |
| JD_005 | AI Business Analyst thực tập | Benchmark B12–B16 |
| JD_006 | Tư vấn triển khai ERP thực tập | Benchmark B17–B21 |
| JD_004 | Phân tích dư luận mạng xã hội (cấp chuyên viên) | **Ca ngoài phạm vi** B07–B11: kiểm tra hệ thống vẫn hoạt động với JD lạ và tự loại yêu cầu phân biệt đối xử ("Ưu tiên nam") |

## 2. Đối chiếu đề bài

> Đề bài: *Design and build a working MVP, integrating at least: a model, a workflow agent, a RAG or MCP tooling layer, observability, evals, and guardrails. Submission: GitHub link, slides, short introductory video and project demo, brief technical presentation (architecture, processing flow, key implementation decisions).*

### Phần sản phẩm

| Yêu cầu | Trạng thái | Bằng chứng trong repo |
|---|---|---|
| Working MVP | ✅ | Next.js và FastAPI chạy local; giao diện Astryx; 140 test đạt |
| Model | ✅ | Gemini (`gemini-3.5-flash`; benchmark dùng `gemini-3.5-flash-lite` vì bản chuẩn bị quá tải) |
| Workflow agent | ✅ | LangGraph, 4 agent, có điểm dừng chờ người duyệt (HITL), trạng thái lưu trong PostgreSQL |
| RAG | ✅ | pgvector, 51 mục tri thức đã được nhóm duyệt; câu hỏi phỏng vấn tham chiếu ngân hàng câu hỏi |
| Guardrails | ✅ | Tách PII trước khi gọi AI; kiểm chứng trích dẫn 2 lớp; chặn tiêu chí phân biệt đối xử; lọc câu hỏi phỏng vấn; phát hiện câu lệnh chèn vào CV |
| Evals | ✅ | 21 ca benchmark: khớp nhãn 79,1%, 97,6% trích dẫn có thật trong CV; độ ổn định khi chạy lặp 90% (`evals/reports/TONG_HOP_benchmark_20261118.md`); kiểm tra rò rỉ PII (`evals/pii_audit.py`) |
| Observability | ✅ | Langfuse Cloud đã bật trên bản web (19/11): mỗi lượt gọi AI có trace gồm tên prompt, phiên bản, model, số token, độ trễ, mã lỗi; không gửi nội dung CV/JD. `/api/health` báo `langfuse_auth` để kiểm tra khóa |

### Phần bài nộp

| Yêu cầu | Trạng thái | Việc cần làm |
|---|---|---|
| GitHub link | 🔴 | Thư mục làm việc được giải nén từ ZIP, **chưa gắn git**. Mọi thay đổi gần đây chưa có trên repo: giao diện, sửa lỗi che tên, benchmark, nhãn, eval |
| Slides | ❌ | Chưa có |
| Trình bày kỹ thuật (kiến trúc, luồng xử lý, quyết định chính) | ❌ | Gộp vào slides |
| Video giới thiệu và demo | ❌ | Nhóm quay; cần kịch bản |
| README cập nhật | ✅ | Cập nhật ngày 18/11 |

## 3. Kế hoạch hoàn thiện (theo thứ tự)

1. **Langfuse:** một thành viên tạo tài khoản miễn phí tại cloud.langfuse.com, dán 2 khóa vào `backend\.env`, rồi chạy thử một lượt để có trace minh họa.
2. **Chốt mô hình cho demo:** nếu `gemini-3.5-flash` còn quá tải thì demo bằng bản nhẹ, và ghi rõ trong slide.
3. **Cập nhật README:** trạng thái mới, kết quả eval, phạm vi bài toán.
4. **Slides,** khoảng 12–15 trang:
   - Vấn đề và phạm vi.
   - Giải pháp và nguyên tắc "AI đề xuất – hệ thống kiểm chứng – con người quyết định".
   - Kiến trúc.
   - Luồng xử lý 4 agent và HITL.
   - RAG.
   - Guardrails.
   - Observability.
   - Eval: số liệu và giới hạn.
   - Các quyết định chính.
   - Demo.
   - Hạn chế và hướng phát triển.
5. **Kịch bản video:** 3–5 phút, đi đúng luồng demo: tải JD → rubric → khóa → sàng lọc → bằng chứng → câu hỏi phỏng vấn.
6. **Đưa toàn bộ code lên GitHub:** trưởng nhóm (người có quyền repo) thực hiện, Claude hỗ trợ từng bước. **Không** đưa file `backend\.env` lên.

## 4. Cải tiến

**Đã làm (18/11):**
- Câu hỏi phỏng vấn kèm "dấu hiệu câu trả lời tốt", phủ tới 6 tiêu chí còn thiếu mỗi ứng viên (bắt buộc trước). Dấu hiệu cũng phải qua bộ lọc an toàn.
- Mỗi tiêu chí rubric kèm câu căn cứ trích từ JD; Python kiểm tra câu đó có nguyên văn trong JD. Lần chạy thử với JD_001: 8/10 khớp; 2 câu AI tự diễn đạt lại được gắn cờ "⚠ Căn cứ chưa khớp JD" để HR xem lại.
- Prompt rubric v2: tên tiêu chí tiếng Việt viết hoa đúng chuẩn; yêu cầu cảm tính ("giao diện đẹp") được chuyển thành dấu hiệu quan sát được.
- Đo độ ổn định khi chạy lặp: 90% tiêu chí giữ nguyên qua 3 lần chấm.

**Tùy chọn (nếu còn thời gian):**
- Nhóm chấm thử chất lượng câu hỏi phỏng vấn, để có số liệu đưa vào slide.
- Chạy lại benchmark bằng `gemini-3.5-flash` khi hết quá tải, rồi so sánh với bản nhẹ.
