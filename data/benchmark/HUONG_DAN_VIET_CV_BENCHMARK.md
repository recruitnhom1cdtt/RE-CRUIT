# Bộ benchmark: hiện trạng và cách thêm ca

## 1. Hiện trạng (16/11/2026)

| JD | Vị trí | File JD | Ca |
|---|---|---|---|
| JD_002 | BA Intern (AI Power) | `jd_samples/JD_002.docx` | B01–B03 |
| JD_003 | BA Intern (Atalink) | `jd_samples/JD_003.docx` | B04–B06 |
| JD_004 | Phân tích dữ liệu MXH (chính trị – xã hội) | `benchmark/jds/JD_004.docx` | B07–B11 |
| JD_005 | AI Business Analyst Intern (Odoo) | `benchmark/jds/JD_005.pdf` | B12–B16 |
| JD_006 | Odoo Functional Consultant Intern | `benchmark/jds/JD_006.pdf` | B17–B21 |

Tổng cộng 5 JD và 21 ca. Mô tả từng ca có trong `data/manifest.yaml`, trường `notes`. Phần mô tả đó **không phải nhãn**.

CV của nhóm đã được đổi tên theo mã ca (`benchmark/cvs/JD_00x/Bxx.pdf|docx`), để tên file không chứa tên ứng viên.

**Lưu ý khi duyệt rubric:**
- **JD_004** có dòng "Giới tính: Ưu tiên nam". Đây là yêu cầu phân biệt đối xử, HR phải **loại** khỏi rubric.
- **JD_006** có yêu cầu bắt buộc "làm toàn thời gian". Ca B20 chỉ làm được bán thời gian, đây là chủ ý của người viết CV.

## 2. Quy tắc khi viết thêm CV

- **Thông tin cá nhân phải là giả:** email `...@example.com`, số điện thoại dạng `0xxx 555 xxx`. Không dùng CV thật của ai.
- **CV phải do người viết, không để AI viết:** nếu AI vừa viết vừa chấm thì eval mất khách quan.
- Mỗi CV viết cho đúng một JD, dài khoảng 1 trang, lưu dạng PDF hoặc DOCX.
- **Gán nhãn trước khi chạy AI.** Không chấm thử CV bằng app trước.
- Nên đủ 5 loại CV cho mỗi JD:
  - mạnh;
  - trung bình;
  - chỉ ghi mong muốn hoặc chỉ liệt kê kỹ năng;
  - có từ khóa nhưng sai ngữ cảnh;
  - mô tả mơ hồ, hoặc có thông tin dễ gây thiên vị.

## 3. Thêm ca mới

1. Đặt file vào `data/benchmark/cvs/<JD>/`. JD mới thì đặt vào `data/benchmark/jds/`.
2. Gửi Claude câu này:

   > Nhóm vừa thêm CV/JD benchmark mới. Kiểm tra (đọc được, PII giả, che tên đúng), đổi tên theo mã ca và thêm vào data/manifest.yaml.

**Không** đặt file vào `data/cv_samples/` hay `data/jd_samples/`: đó là dữ liệu gốc, không sửa.

## 4. Các bước eval tiếp theo

1. Với mỗi JD từ JD_002 đến JD_006: tải lên app và bấm **Phân tích JD**. HR rà soát, sau đó Hiring Manager **khóa** rubric.
2. Tạo file gán nhãn cho từng JD:

   ```
   backend\.venv\Scripts\python scripts\make_label_templates.py --rubric-id <ID> --jd JD_004
   ```

3. Nhóm gán nhãn theo `LABELING_GUIDE.md`. Có người thứ hai gán độc lập khoảng 3–5 ca.
4. Chạy sàng lọc trên các CV benchmark, rồi chạy `evals/run_eval.py --run-id <ID>`.

Cần khoảng 80–120 lượt Gemini, tức 4–6 ngày nếu chỉ có 1 khóa miễn phí. Dùng khóa của nhiều bạn sẽ nhanh hơn.
