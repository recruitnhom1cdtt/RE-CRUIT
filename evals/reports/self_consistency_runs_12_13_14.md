# Self-consistency – rubric 6, runs 12, 13, 14

_Tạo lúc 2026-11-18 13:01. Model: gemini-3.5-flash-lite._

> Đo **độ ổn định** khi chạy lặp lại cùng CV + cùng rubric đã khóa. Không phải độ chính xác (độ chính xác cần nhãn của người: `evals/run_eval.py`). Điểm do Python tính nên chênh lệch điểm chỉ đến từ việc LLM đổi trạng thái tiêu chí. Mẫu nhỏ → đọc như phân tích từng ca.

| Chỉ số | Giá trị |
|---|---|
| Số lượt chạy | 3 |
| CV so sánh được (có điểm ở mọi lượt) | 5 (bỏ qua 0) |
| Số cặp (CV × tiêu chí) | 60 |
| Tỷ lệ tiêu chí giữ nguyên trạng thái ở mọi lượt | 90.0% |
| Đồng thuận trung bình với trạng thái đa số | 96.1% |
| Chênh lệch điểm lớn nhất của một CV | 4.29 |

## Kiểu dao động trạng thái

| Cặp trạng thái | Số lần |
|---|---|
| insufficient_information ↔ missing | 3 |
| missing ↔ partial | 2 |
| missing ↔ partial ↔ supported | 1 |

## Theo từng CV

| CV | Tiêu chí ổn định | Điểm các lượt | Chênh lệch |
|---|---|---|---|
| B17 | 12/12 | 95.71 / 95.71 / 95.71 | 0.0 |
| B18 | 11/12 | 87.13 / 89.28 / 84.99 | 4.29 |
| B19 | 9/12 | 75.71 / 75.71 / 73.57 | 2.14 |
| B20 | 10/12 | 29.97 / 32.12 / 32.12 | 2.15 |
| B21 | 12/12 | 100 / 100 / 100 | 0.0 |

**B18** – tiêu chí dao động:
- C04: partial → supported → missing

**B19** – tiêu chí dao động:
- C08: missing → insufficient_information → insufficient_information
- C09: missing → missing → insufficient_information
- C11: partial → partial → missing

**B20** – tiêu chí dao động:
- C07: missing → partial → partial
- C12: missing → insufficient_information → missing
