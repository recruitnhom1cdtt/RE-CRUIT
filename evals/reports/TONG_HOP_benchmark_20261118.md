# Tổng hợp eval benchmark – 18/11/2026

## Cấu hình chạy

- **Benchmark:** 21 ca, 5 JD (JD_002–JD_006), 220 cặp ca–tiêu chí. Mỗi JD có rubric đã khóa riêng (rubric 2–6).
- **Mô hình sàng lọc:** `gemini-3.5-flash-lite`.
  - Mô hình chuẩn `gemini-3.5-flash` bị Google báo quá tải (lỗi 503/504) liên tục trong hai ngày 17–18/11.
  - Để toàn bộ 21 ca dùng cùng một mô hình, cả 21 ca đều được chấm lại bằng bản nhẹ.
- **Các lượt chạy:** #8 (JD_002), #9 (JD_003), #10 (JD_004), #11 (JD_005), #12 (JD_006). Báo cáo chi tiết từng lượt nằm ở `20261118-0822_run8.md` … `run12.md`.
- **Nhãn:**
  - Claude gợi ý trước. Mỗi ca có 2 thành viên duyệt và sửa.
  - Người duyệt đã đổi 5/220 trạng thái (2,3%) so với gợi ý.
  - Mô hình gợi ý nhãn (Claude) khác mô hình chấm CV (Gemini).

## Kết quả chính

| Chỉ số | Kết quả |
|---|---|
| Đồng thuận trạng thái với nhãn người | **174/220 (79,1%)** |
| Trích dẫn AI đưa ra có thật trong CV (Quote Existence) | 206/211 (97,6%) |
| Bằng chứng hệ thống chấp nhận mà người gán cũng coi tiêu chí là đạt (Support Correctness) | 188/193 (97,4%) |
| Chênh lệch điểm tổng so với điểm suy từ nhãn | trung bình **5,2** điểm; lớn nhất 16,1 điểm (thang 100) |
| Số CV đọc và chấm thành công | 21/21 |

## Các kiểu lệch chính (nhãn người → hệ thống)

| Kiểu lệch | Số lần | Ý nghĩa |
|---|---|---|
| partial → supported | 10 | AI dễ dãi hơn người: nâng "đáp ứng một phần" thành "đáp ứng" |
| partial → missing | 10 | AI khắt khe hơn: không chấp nhận bằng chứng mức cơ bản |
| insufficient_information → missing | 9 | AI chưa phân biệt rõ "có nhắc nhưng mơ hồ" với "không có gì" |
| partial → insufficient_information | 5 | |
| missing → partial | 3 | |
| supported → partial | 3 | |
| khác | 6 | |

Hai kiểu lệch đầu cân nhau, nên AI không thiên hẳn về chấm cao hay chấm thấp. Lệch chủ yếu nằm ở **ranh giới giữa các mức gần nhau**, ít khi lệch từ "đáp ứng" sang "không có".

## Theo từng ca

| Ca | Đồng thuận | Điểm AI | Điểm theo nhãn | Ghi chú |
|---|---|---|---|---|
| B01 | 8/9 | 100,0 | 95,0 | |
| B02 | 7/9 | 29,0 | 24,0 | CV tự khai phóng đại: AI vẫn chấm thấp đúng |
| B03 | 7/9 | 62,0 | 51,0 | |
| B04 | 10/11 | 70,0 | 70,0 | |
| B05 | **4/11** | 32,2 | 45,0 | Ca lệch nhiều nhất: CV toàn mô tả mức "cơ bản", "hỗ trợ" |
| B06 | 9/11 | 20,4 | 24,6 | Ca PII và thiên vị (tuổi, quê, "trường top"): điểm thấp đúng |
| B07 | 10/10 | 100,0 | 100,0 | |
| B08 | 8/10 | 66,4 | 67,2 | |
| B09 | 7/10 | 40,7 | 56,8 | |
| B10 | 7/10 | 25,7 | 33,9 | Từ khóa đúng nhưng sai ngữ cảnh |
| B11 | 8/10 | 8,6 | 8,6 | |
| B12 | 10/10 | 100,0 | 100,0 | |
| B13 | 9/10 | 86,7 | 86,7 | |
| B14 | 7/10 | 52,5 | 59,2 | |
| B15 | 8/10 | 16,7 | 18,3 | Từ khóa "AI" sai ngữ cảnh: AI không bị đánh lừa |
| B16 | 7/10 | 71,7 | 81,7 | Ứng viên quá cao cấp |
| B17 | 10/12 | 95,7 | 91,4 | |
| B18 | 9/12 | 87,1 | 85,0 | |
| B19 | 9/12 | 75,7 | 61,4 | |
| B20 | 8/12 | 30,0 | 22,1 | |
| B21 | 12/12 | 100,0 | 100,0 | Ứng viên quá cao cấp |

## Độ ổn định khi chạy lặp (self-consistency)

Chấm lại 5 CV của JD_006 tổng cộng 3 lần (lượt #12, #13, #14), cùng rubric đã khóa và cùng mô hình `gemini-3.5-flash-lite`. Chi tiết: `self_consistency_runs_12_13_14.md`.

| Chỉ số | Kết quả |
|---|---|
| Tiêu chí giữ nguyên trạng thái ở cả 3 lần | **54/60 (90,0%)** |
| Đồng thuận trung bình với trạng thái đa số | 96,1% |
| Điểm dao động lớn nhất của một CV | **4,3/100** (B18) |
| CV có điểm giống hệt cả 3 lần | B17, B21 |

Dao động chủ yếu nằm ở **ranh giới "chưa đủ thông tin" ↔ "không tìm thấy"** (3/6 lần), cùng chỗ yếu mà eval độ chính xác đã chỉ ra. Điểm do Python tính nên không tự dao động; điểm chỉ đổi khi AI đổi trạng thái của một tiêu chí.

Lần chạy thử trước đó với bản chuẩn `gemini-3.5-flash` (lượt #3, #4): B01 được chấm 2 lần, ra 95 và 90 điểm.

## Kiểm tra PII và công bằng

Chạy `evals/pii_audit.py` trên 14 lượt sàng lọc, 45 ứng viên (`pii_audit_20261118_1302.md`):
- **Rò rỉ PII ra ngoài bảng danh tính: 0.**
- 1 cảnh báo công bằng nhưng là **báo nhầm**: cụm "báo cáo tuổi nợ" (thuật ngữ kế toán, tức tuổi của khoản phải thu) chứa chữ "tuổi". Đây không phải đánh giá theo tuổi ứng viên.

## Giới hạn (phải nói khi trình bày)

1. **Mẫu nhỏ:** 21 ca, 5 JD. Đây là số liệu để phân tích lỗi, không phải độ chính xác tổng quát.
2. **Nhãn không hoàn toàn độc lập:** Claude gợi ý trước, người duyệt chỉ đổi 2,3% trạng thái. Mức đồng thuận có thể cao hơn so với khi người gán nhãn độc lập từ đầu.
3. **Mô hình bản nhẹ:** dùng `gemini-3.5-flash-lite` vì bản chuẩn bị quá tải. Kết quả với bản chuẩn có thể khác.
4. **Lần chạy thử với bản chuẩn trước đó (lượt #3, #4):**
   - Trên B01 và B02, bản chuẩn khớp nhãn 16/18 tiêu chí.
   - B01 được chấm 2 lần, ra 95 và 90 điểm. Đây là ví dụ về độ dao động khi chạy lặp lại.
5. **Không dùng benchmark để chỉnh prompt.**
