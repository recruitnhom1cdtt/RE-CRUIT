# Self-consistency – rubric 6, runs 13, 14

_Tạo lúc 2026-11-18 13:01. Model: gemini-3.5-flash-lite._

> Đo **độ ổn định** khi chạy lặp lại cùng CV + cùng rubric đã khóa. Không phải độ chính xác (độ chính xác cần nhãn của người: `evals/run_eval.py`). Điểm do Python tính nên chênh lệch điểm chỉ đến từ việc LLM đổi trạng thái tiêu chí. Mẫu nhỏ → đọc như phân tích từng ca.

| Chỉ số | Giá trị |
|---|---|
| Số lượt chạy | 2 |
| CV so sánh được (có điểm ở mọi lượt) | 5 (bỏ qua 0) |
| Số cặp (CV × tiêu chí) | 60 |
| Tỷ lệ tiêu chí giữ nguyên trạng thái ở mọi lượt | 93.3% |
| Đồng thuận trung bình với trạng thái đa số | 96.7% |
| Chênh lệch điểm lớn nhất của một CV | 4.29 |

## Kiểu dao động trạng thái

| Cặp trạng thái | Số lần |
|---|---|
| insufficient_information ↔ missing | 2 |
| missing ↔ supported | 1 |
| missing ↔ partial | 1 |

## Theo từng CV

| CV | Tiêu chí ổn định | Điểm các lượt | Chênh lệch |
|---|---|---|---|
| B17 | 12/12 | 95.71 / 95.71 | 0.0 |
| B18 | 11/12 | 89.28 / 84.99 | 4.29 |
| B19 | 10/12 | 75.71 / 73.57 | 2.14 |
| B20 | 11/12 | 32.12 / 32.12 | 0.0 |
| B21 | 12/12 | 100 / 100 | 0.0 |

**B18** – tiêu chí dao động:
- C04: supported → missing

**B19** – tiêu chí dao động:
- C09: missing → insufficient_information
- C11: partial → missing

**B20** – tiêu chí dao động:
- C12: insufficient_information → missing
