# Kiểm định chất lượng trên bộ nhãn người – 28/11/2026

Bộ này thay cho benchmark 21 ca ngày 18/11 (nhãn do AI gợi ý trước rồi người duyệt). Ở đây **mỗi ca do 2 thành viên gán nhãn độc lập từ đầu**, không có gợi ý của AI và không xem kết quả của hệ thống. 5 thành viên chia nhau gán nhãn. Báo cáo chỉ ghi mã ca và số liệu tổng hợp; CV thật không nằm trong repo.

## Dữ liệu

| Nhóm ca | Số ca | JD | Nguồn CV | Lượt chấm |
|---|---|---|---|---|
| B01–B21 | 21 | JD_002–JD_006 (5 JD) | CV do nhóm viết (có ca bẫy) | #8–#12 |
| R01–R10 | 10 | JD_01, JD_03 | CV thật, đợt 1 | #16–#19, #21 |
| N01–N11 | 11 | JD_06 (Fullstack), JD_07 (SE Intern) | CV thật, đợt 2 | #22, #23 |
| **Tổng** | **42** | **9 JD** | **453 cặp ca–tiêu chí** | |

Mô hình sàng lọc: `gemini-3.5-flash-lite`. Mỗi JD có rubric đã khóa riêng.

## Kết quả

| Chỉ số | Tất cả | B | R | N |
|---|---|---|---|---|
| Hai người gán nhãn khớp nhau | 355/453 (78,4%), kappa 0,68 | 178/220 (80,9%) | 82/114 (71,9%) | 95/119 (79,8%) |
| Hệ thống khớp ở tiêu chí hai người đồng ý | **300/355 (84,5%)** | 152/178 (85,4%) | 64/82 (78,0%) | 84/95 (88,4%) |
| Hệ thống khớp với từng người gán nhãn | 681/906 (75,2%) | 334/440 (75,9%) | 157/228 (68,9%) | 190/238 (79,8%) |
| Trích dẫn có thật trong CV (Quote Existence) | **365/376 (97,1%)** | 206/211 (97,6%) | 79/84 (94,0%) | 80/81 (98,8%) |

- Bằng chứng hệ thống chấp nhận mà nhãn đồng thuận cũng coi là đạt (Support Correctness): **185/194 (95,4%)**.
- Lệch điểm tổng trung bình so với điểm theo nhãn (thang 100): **7,0**.
- Độ ổn định khi chạy lặp 3 lần (lượt #12–#14): **90%** tiêu chí giữ nguyên trạng thái.

### Từng trạng thái (trên 355 tiêu chí hai người đồng ý)

| Trạng thái | Số mẫu | Precision | Recall | F1 |
|---|---|---|---|---|
| Đáp ứng (supported) | 118 | 0,87 | 0,93 | 0,90 |
| Một phần (partial) | 83 | 0,76 | 0,61 | 0,68 |
| Không thấy trong CV (missing) | 146 | 0,89 | 0,92 | 0,91 |
| Chưa đủ thông tin (insufficient_information) | 8 | 0,40 | 0,50 | 0,44 |
| **Macro-F1** | | | | **0,73** |

Macro-F1 thấp chủ yếu vì "Chưa đủ thông tin" chỉ có 8 mẫu.

### Quality gate

| Chỉ số | Ngưỡng | Kết quả | |
|---|---|---|---|
| Khớp ở tiêu chí hai người đồng ý | ≥ 80% | 84,5% | Đạt |
| Precision của "Đáp ứng" | ≥ 0,85 | 0,87 | Đạt |
| Lệch điểm tổng trung bình | ≤ 10 | 7,0 | Đạt |
| Trích dẫn có thật trong CV | ≥ 95% | 97,1% | Đạt |
| Ổn định khi chạy lặp | ≥ 85% | 90% | Đạt |
| Rò rỉ PII sang LLM (`evals/pii_audit.py`) | 0 | 0 | Đạt |
| Macro-F1 | ≥ 0,80 | 0,73 | Chưa đạt |

## Lệch thường gặp (nhãn đồng thuận → hệ thống)

| Kiểu lệch | Số lần | Ý nghĩa |
|---|---|---|
| Một phần → Đáp ứng | 16 | AI dễ dãi hơn người |
| Một phần → Không thấy | 15 | AI khắt khe hơn: không nhận bằng chứng mức cơ bản |
| Đáp ứng → Một phần | 8 | AI thận trọng |
| Không thấy → Một phần | 6 | AI nhận bằng chứng gián tiếp |
| Không thấy → Chưa đủ thông tin | 5 | AI chọn trạng thái an toàn hơn |

Ranh giới "Một phần" là chỗ người với người cũng lệch nhiều nhất. Phần lớn lỗi của hệ thống nằm ở đây.

## So với phương pháp cơ sở lọc từ khóa

Chi tiết: [keyword_baseline_nhan_nguoi_20261128.md](keyword_baseline_nhan_nguoi_20261128.md). Ngưỡng của bộ lọc được chọn để có lợi nhất cho nó.

| | Khớp nhãn | Lệch điểm TB |
|---|---|---|
| Lọc từ khóa (kiểu ATS) | 55,5% | 26,2 |
| RE:CRUIT | **84,5%** | **7,0** |

Ca bẫy: B02 (CV tự khai phóng đại), B10 (từ khóa đúng, sai ngữ cảnh). Ở cả hai ca, bộ lọc từ khóa cho điểm cao hơn nhãn, còn RE:CRUIT cho điểm thấp hơn nhãn.

## Phát hiện phụ: ẩn tên ứng viên

Khi chạy CV thật, nhóm phát hiện một số CV có tên không được nhận ra (tên nằm cuối trang, viết thường, hoặc chỉ có trong `@handle` mạng xã hội). Tên đó vẫn nằm trong văn bản gửi Gemini. `pii_audit.py` cũ không bắt được lỗi này, vì nó chỉ kiểm tra những tên đã nhận ra.

Đã sửa:
- đối chiếu với tên file và email;
- ẩn `@handle` và đuôi link mạng xã hội;
- ẩn cả dạng không dấu và các dạng rút gọn của tên.

Có test riêng trong `backend/tests/test_pii_and_edge_cases.py`. Trên 15 CV thật, 14 CV được nhận ra tên và không còn rò rỉ. CV còn lại không ghi tên trong nội dung.

## Cách chạy lại

```powershell
backend\.venv\Scripts\python scripts\holdout_eval.py eval --dir "<thư mục kiểm định>"
backend\.venv\Scripts\python evals\keyword_baseline.py --workspace "<thư mục kiểm định>"
```
