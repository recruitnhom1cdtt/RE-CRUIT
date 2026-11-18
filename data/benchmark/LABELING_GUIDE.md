# Hướng dẫn gán nhãn benchmark (F34)

Hướng dẫn dành cho **người rà soát** của nhóm. Nhãn trong thư mục này là **ground truth do con người xác lập**. Không được dùng đầu ra của AI làm nhãn.

## 1. Phạm vi

- Benchmark gồm 6 ca: B01–B06 trong `data/manifest.yaml`, tức JD_002 và JD_003, mỗi JD 3 CV.
- Benchmark **tách khỏi** bộ demo JD_001.
- **Không dùng benchmark để chỉnh prompt.** Nếu kết quả eval xấu, ghi nhận lại, không sửa prompt cho khớp nhãn.

## 2. Chuẩn bị (làm một lần cho mỗi JD)

1. HR tải JD_002 (và JD_003) lên hệ thống. Agent 1 đề xuất rubric.
2. HR rà soát, Hiring Manager phê duyệt và **khóa** rubric.
3. Sinh file mẫu nhãn từ rubric đã khóa:

   ```bash
   backend/.venv/Scripts/python scripts/make_label_templates.py --rubric-id <ID> --jd JD_002
   ```

   Lệnh tạo `labels/B01.json` … cho các ca của JD đó. Nếu file đã tồn tại, lệnh không ghi đè.
4. Rubric dùng để gán nhãn được cố định: file `rubrics/<JD>_rubric<ID>.json` sinh kèm. Nếu rubric thay đổi, **phải gán nhãn lại**.

> **Quyết định của nhóm (16/11/2026):** để tiết kiệm thời gian, Claude (Claude Code, **không phải** Gemini – mô hình sàng lọc) điền gợi ý nhãn sẵn cho 21 ca trong `GAN_NHAN_BENCHMARK_GOI_Y.xlsx`. Gợi ý gốc được lưu ở `prelabels_claude.json`. Thành viên **kiểm tra và sửa**: đọc CV gốc, sửa mọi ô sai, rồi đánh dấu "Đã duyệt xong". Mỗi nhãn được ghi `label_source: claude_prelabel_human_reviewed` kèm số ô người duyệt đã sửa. Báo cáo eval tự ghi rõ điều này. Khi trình bày con số, **phải nói rõ** nhãn là "Claude gợi ý, người duyệt", không phải người gán độc lập.

### Cách dễ nhất: gán nhãn bằng Excel

- Tạo file: `backend/.venv/Scripts/python scripts/label_sheet.py export`. Lệnh tạo ra `GAN_NHAN_BENCHMARK.xlsx`.
- Nhóm điền các ô màu vàng ở sheet **Nhãn**. Trích dẫn copy từ sheet **Văn bản CV**.
- Nhập vào hệ thống: `... scripts/label_sheet.py import --xlsx <file>`. Lệnh tự kiểm tra trích dẫn có thật trong CV, ô trống và trạng thái hợp lệ. Ca nào có lỗi thì không ghi.
- Người gán thứ hai thêm `--reviewer2`.

## 3. Cách gán nhãn một ca

1. Mở CV gốc (PDF trong `data/cv_samples/...`) và file `labels/Bxx.json`.
2. Gán nhãn **độc lập**: không xem kết quả AI trước khi gán xong.
3. Với **mỗi tiêu chí**, điền:
   - `expected_status`: một trong 4 giá trị dưới đây.
   - `expected_quotes`: tối đa 3 đoạn **chép nguyên văn** từ CV làm bằng chứng. Để trống `[]` nếu `missing`.
   - `notes`: lý do ngắn, đặc biệt khi phân vân.
4. Điền `labeler` (tên viết tắt) và `labeled_at` (ngày).

### Định nghĩa trạng thái (PROJECT_CONTEXT §7.1)

| Trạng thái | Khi nào dùng |
|---|---|
| `supported` | Có bằng chứng cụ thể cho thấy ứng viên **đã làm / đã có** năng lực, đáp ứng đầy đủ mô tả "supported" của tiêu chí. |
| `partial` | Có bằng chứng cụ thể nhưng chỉ đáp ứng một phần (mức cơ bản, phạm vi nhỏ, vai trò hỗ trợ, chỉ liệt kê công cụ). |
| `missing` | CV **không có** nội dung nào liên quan đến tiêu chí. |
| `insufficient_information` | Có nội dung liên quan nhưng mơ hồ, thiếu mức độ, chỉ là tự nhận xét chung chung, hoặc chỉ là **mong muốn / ý định** ("mong muốn được học SQL"). |

**Quy tắc phân vân:** nếu tìm được **bất kỳ** nội dung liên quan trực tiếp đến tiêu chí thì chọn `insufficient_information`; nếu không có gì thì chọn `missing`.

### Lưu ý công bằng

- Không dùng tên trường, danh tiếng trường, tuổi, năm sinh, năm tốt nghiệp, giới tính, quê quán hay tình trạng hôn nhân khi gán nhãn.
- Với thực tập sinh: đồ án, dự án nhóm, cuộc thi, hoạt động ngoại khóa là bằng chứng hợp lệ.

## 4. Người rà soát thứ hai

- Người thứ hai gán nhãn **độc lập** khoảng 3 ca, lưu vào `labels/Bxx.reviewer2.json`. Có thể tạo bằng cách copy file mẫu chưa điền.
- **Ghi lại bất đồng, không ép nhãn.** Sau khi cả hai gán xong, liệt kê các tiêu chí khác nhau vào `disagreements.md`, kèm lý do của mỗi người.
- Nhãn dùng để eval là nhãn của người gán chính. Bất đồng được báo cáo riêng.

## 5. Chạy eval

```bash
backend/.venv/Scripts/python evals/run_eval.py --run-id <ID của lượt chạy trên CV benchmark>
```

Báo cáo được lưu vào `evals/reports/`. Với chỉ 6 ca, báo cáo ưu tiên **phân tích từng ca** và các tỷ lệ Quote Existence / Support Correctness. Không tuyên bố độ chính xác tổng quát.
