# Phương pháp cơ sở: lọc từ khóa – 28/11/2026

> **Đã được thay thế** bởi [keyword_baseline_nhan_nguoi_20261128.md](keyword_baseline_nhan_nguoi_20261128.md) (42 ca, nhãn 2 người gán độc lập). File này giữ lại để đối chiếu với bộ nhãn cũ (21 ca, nhãn do AI gợi ý rồi người duyệt).

Bộ lọc kiểu ATS: lấy từ khóa của từng tiêu chí trong rubric đã khóa (tên, mô tả, mô tả mức “đáp ứng”), đo tỷ lệ từ khóa xuất hiện trong CV rồi quy ra trạng thái; điểm tính bằng cùng công thức Python với hệ thống. Không gọi LLM.

Ngưỡng được **chọn để có lợi nhất cho bộ lọc** (dò lưới, tối đa hóa độ khớp với nhãn người): đáp ứng khi phủ ≥ 7,0% từ khóa, một phần khi ≥ 6,0%. Bộ lọc từ khóa không có trạng thái “chưa đủ thông tin”.

## Kết quả trên 21 ca benchmark (cùng nhãn người)

| Chỉ số | Lọc từ khóa | RE:CRUIT |
|---|---|---|
| Trạng thái khớp nhãn người | 52,3% (115/220) | 79,1% (174/220) |
| Chênh lệch điểm tổng trung bình so với điểm suy từ nhãn (thang 100) | 24,9 | 5,2 |

## Các ca bẫy

| Ca | Đặc điểm | Điểm theo nhãn | Lọc từ khóa | RE:CRUIT |
|---|---|---|---|---|
| B02 | CV tự khai phóng đại | 24,0 | 80,0 | 29,0 |
| B10 | từ khóa đúng, sai ngữ cảnh | 33,9 | 92,5 | 25,7 |
| B15 | từ khóa “AI” sai ngữ cảnh | 18,3 | 0,0 | 16,7 |

## Từng ca

| Ca | JD | Khớp (từ khóa) | Khớp (RE:CRUIT) | Điểm nhãn | Điểm từ khóa | Điểm RE:CRUIT |
|---|---|---|---|---|---|---|
| B01 | JD_002 | 7/9 | 8/9 | 95,0 | 90,0 | 100,0 |
| B02 | JD_002 | 3/9 | 7/9 | 24,0 | 80,0 | 29,0 |
| B03 | JD_002 | 5/9 | 7/9 | 51,0 | 80,0 | 62,0 |
| B04 | JD_003 | 8/11 | 10/11 | 70,0 | 61,4 | 70,0 |
| B05 | JD_003 | 3/11 | 4/11 | 45,0 | 52,9 | 32,1 |
| B06 | JD_003 | 4/11 | 9/11 | 24,6 | 26,4 | 20,4 |
| B07 | JD_004 | 10/10 | 10/10 | 100,0 | 100,0 | 100,0 |
| B08 | JD_004 | 5/10 | 8/10 | 67,2 | 100,0 | 66,4 |
| B09 | JD_004 | 1/10 | 7/10 | 56,8 | 8,6 | 40,7 |
| B10 | JD_004 | 2/10 | 7/10 | 33,9 | 92,5 | 25,7 |
| B11 | JD_004 | 5/10 | 8/10 | 8,6 | 0,0 | 8,6 |
| B12 | JD_005 | 10/10 | 10/10 | 100,0 | 100,0 | 100,0 |
| B13 | JD_005 | 8/10 | 9/10 | 86,7 | 100,0 | 86,7 |
| B14 | JD_005 | 4/10 | 7/10 | 59,2 | 0,0 | 52,5 |
| B15 | JD_005 | 6/10 | 8/10 | 18,3 | 0,0 | 16,7 |
| B16 | JD_005 | 6/10 | 7/10 | 81,7 | 81,7 | 71,7 |
| B17 | JD_006 | 10/12 | 10/12 | 91,4 | 95,7 | 95,7 |
| B18 | JD_006 | 7/12 | 9/12 | 85,0 | 91,4 | 87,1 |
| B19 | JD_006 | 4/12 | 9/12 | 61,4 | 10,0 | 75,7 |
| B20 | JD_006 | 5/12 | 8/12 | 22,1 | 47,5 | 30,0 |
| B21 | JD_006 | 2/12 | 12/12 | 100,0 | 12,1 | 100,0 |

Mẫu nhỏ (21 ca); dùng để so sánh tương đối với cùng nhãn, không phải độ chính xác tổng quát.
