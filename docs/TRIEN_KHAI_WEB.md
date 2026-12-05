# Đưa RE:CRUIT lên web để dùng thử và góp ý

Mục tiêu: một đường link cho nhóm và vài người quen vào dùng thử bằng **mật khẩu chung**, rồi góp ý ngay trong app (nút **Góp ý** ở góc phải dưới).

## Kiến trúc triển khai (đều có gói miễn phí)

| Phần | Dịch vụ | Ghi chú |
|---|---|---|
| Database (PostgreSQL + pgvector) | **Neon** (neon.tech) | Gói miễn phí 0,5 GB, có pgvector |
| Backend (FastAPI) | **Render** (render.com) | Cấu hình sẵn ở `render.yaml`. Gói miễn phí tự "ngủ" sau 15 phút không ai dùng; lần vào đầu tiên sau đó phải chờ khoảng 1 phút |
| Frontend (Next.js) | **Vercel** (vercel.com) | Thư mục `frontend` |
| AI | Gemini, mô hình `gemini-3.5-flash-lite` | Nên dùng **một khóa riêng** cho bản web |

Render và Vercel lấy code từ **GitHub**, nên code phải được đưa lên GitHub trước.

## Bảo vệ trong bản dùng thử

- **Mật khẩu chung** (`ACCESS_PASSWORD`): không có mật khẩu thì không gọi được API nào, trừ trang kiểm tra trạng thái. Đây **không phải** đăng nhập thật; nó chỉ chặn người lạ có link.
- **Dải cảnh báo** trên mọi trang: chỉ dùng JD/CV mẫu, không tải CV thật.
- **File mẫu** có sẵn ở trang chủ để người thử tải về.
- **Góp ý** lưu vào database, xem ở trang **Góp ý** (có nút xuất CSV). Góp ý chứa email hoặc số điện thoại sẽ bị từ chối.
- **File CV trong Kho ứng viên** được lưu cả trong database (Neon), vì gói Render Free không có ổ đĩa lưu lâu dài: máy chủ khởi động lại thì file trên ổ đĩa mất, hệ thống tự lấy lại từ database. Gói Neon miễn phí 0,5 GB chứa được khoảng vài nghìn CV; khi dùng thật nên chuyển sang object storage (S3, Cloudflare R2...) hoặc gói có ổ đĩa. File của các lượt sàng lọc kiểu cũ (trang Lượt đánh giá) vẫn chỉ nằm trên ổ đĩa.
- **Việc đang xử lý dở** (đọc CV, matching, đánh giá) khi máy chủ khởi động lại sẽ tự được xếp hàng chạy lại khi máy chủ lên; việc bị gián đoạn quá 3 lần chuyển sang “Lỗi” để HR bấm chạy lại ở màn hình Workflow.
- Khóa Gemini, mật khẩu database và mật khẩu dùng thử chỉ nằm trong phần cài đặt của Render. **Không** đưa vào code, không dán vào chat.

## Các bước

### Bước 1 – Đưa code lên GitHub (trưởng nhóm)
Người có quyền ghi vào repo đẩy code lên GitHub. File `backend\.env` không bao giờ được đưa lên (đã có trong `.gitignore`).

### Bước 2 – Tạo database trên Neon
1. Vào https://neon.tech, bấm **Sign up**, chọn đăng nhập bằng Google hoặc GitHub.
2. Tạo project: đặt tên `recruit`, chọn **Region: Asia Pacific (Singapore)**, PostgreSQL bản mới nhất, rồi bấm **Create**.
3. Ở màn hình **Connection string**, bấm **Copy**. Chuỗi có dạng `postgresql://...neon.tech/neondb?sslmode=require`.
4. Tạo file `backend\.env.neon` bằng Notepad, dán chuỗi đó sau `DATABASE_URL=`, rồi lưu. File này không được đưa lên GitHub.
5. Chạy migration (`alembic upgrade head`) và nạp tri thức RAG (`scripts/ingest_knowledge.py`) vào database này.

### Bước 3 – Tạo backend trên Render
1. Vào https://render.com, bấm **Get Started**, đăng nhập bằng **GitHub**, cho phép Render đọc repo của nhóm.
2. Bấm **New +**, chọn **Blueprint**, rồi chọn repo RE-CRUIT. Render đọc file `render.yaml`.
3. Render hỏi các giá trị bí mật. Điền:
   - `DATABASE_URL`: chuỗi Neon ở Bước 2.
   - `GEMINI_API_KEY`: khóa Gemini dùng cho bản web.
   - `ACCESS_PASSWORD`: mật khẩu dùng thử nhóm tự đặt (hiện tại: `nhom1cdtt`).
   - `CORS_ORIGINS`: tạm để `["http://localhost:3000"]`, Bước 5 sẽ sửa.
   - `LANGFUSE_*`: để trống nếu chưa có.
   - Khu vực máy chủ là **Oregon (US West)**. Đừng chọn Singapore: Google chặn Gemini từ nhiều máy chủ Singapore (lỗi "User location is not supported").
4. Bấm **Apply**. Chờ build xong (5–10 phút). Copy địa chỉ dạng `https://recruit-backend-xxxx.onrender.com`.
5. Mở `<địa chỉ đó>/api/health`, phải thấy `"database": true` và `"access_required": true`.

### Bước 4 – Tạo frontend trên Vercel
1. Vào https://vercel.com, đăng nhập bằng **GitHub**.
2. Bấm **Add New… → Project**, chọn repo RE-CRUIT, bấm **Import**.
3. Ở **Root Directory**, bấm **Edit** và chọn `frontend`.
4. Mở **Environment Variables**, thêm `NEXT_PUBLIC_API_BASE` = địa chỉ Render ở Bước 3 (không có dấu `/` ở cuối).
5. Bấm **Deploy**. Chờ khoảng 2–3 phút, rồi copy địa chỉ dạng `https://recruit-xxxx.vercel.app`.

### Bước 5 – Nối hai phần với nhau
1. Trên Render: vào service `recruit-backend`, mở **Environment**, sửa `CORS_ORIGINS` thành `["https://recruit-xxxx.vercel.app"]` (địa chỉ Vercel ở Bước 4), rồi **Save**. Render tự khởi động lại.
2. Mở địa chỉ Vercel, nhập mật khẩu dùng thử, kiểm tra trang chủ báo database và AI đều "Sẵn sàng".

### Bước 6 – Gửi cho người dùng thử
Gửi **link Vercel** và **mật khẩu** qua kênh riêng (Zalo/Messenger nhóm). Mẫu tin nhắn:

> Nhóm mình nhờ bạn dùng thử RE:CRUIT (AI hỗ trợ sàng lọc CV). Link: … · Mật khẩu: …
> Tải file mẫu ở trang chủ, làm theo 5 bước trên trang. Chỗ nào khó dùng hay sai, bấm nút **Góp ý** ở góc phải dưới. Mỗi người thử 2–3 CV thôi nhé, vì lượt AI mỗi ngày có hạn.

## Lưu ý vận hành

- **Lượt AI có hạn.** Mỗi CV tốn khoảng 2–6 lượt gọi. Hết lượt thì app báo "Đã hết quota Gemini", và hôm sau mới dùng tiếp (hoặc đổi khóa trong Render → Environment).
- **Lần vào đầu tiên chậm** (khoảng 1 phút) nếu backend đang "ngủ".
- **Đổi mật khẩu:** sửa `ACCESS_PASSWORD` trên Render. Mọi người phải nhập lại mật khẩu mới.
- **Tạm đóng bản dùng thử:** trên Render, bấm **Suspend** service.
- **Xem góp ý:** vào trang **Góp ý** trên web, bấm **Xuất CSV** để gửi cả nhóm.
