"""Generate two SYNTHETIC demo CVs for JD_001 (fake PII only). Usage: python make_demo_cvs.py <out_dir>"""
import sys
from pathlib import Path

import pymupdf  # PyMuPDF

FONT = r"C:\Windows\Fonts\times.ttf"
FONT_B = r"C:\Windows\Fonts\timesbd.ttf"

HEADER = "CURRICULUM VITAE – ỨNG TUYỂN: THỰC TẬP SINH BA DỰ ÁN HRM, VIDRATEK"

CVS = {
    "CV_004.pdf": [
        ("h", "Thông tin cá nhân"),
        ("p", "Họ tên: Lý Minh Quân"),
        ("p", "Email: minhquan.demo@example.com | Điện thoại: 0900 246 802"),
        ("p", "Học vấn: Sinh viên năm cuối, ngành Công nghệ thông tin, Đại học Công nghiệp Hà Nội (2022 – 2026), GPA 3.3/4.0."),
        ("h", "Đồ án môn học – Hệ thống đặt phòng khách sạn (2025)"),
        ("b", "Nhóm 3 người. Tôi phụ trách thiết kế cơ sở dữ liệu: vẽ ERD 7 bảng (Khách hàng, Phòng, Loại phòng, Đặt phòng, Thanh toán, Dịch vụ, Nhân viên) bằng Draw.io."),
        ("b", "Viết các truy vấn SQL trên MySQL (JOIN, GROUP BY, subquery) để thống kê công suất phòng theo tháng và doanh thu theo loại phòng."),
        ("b", "Vẽ Use Case Diagram gồm 8 use case cho các chức năng đặt phòng, hủy phòng, thanh toán."),
        ("h", "Thực tập Developer (2025, 2 tháng)"),
        ("b", "Thực tập tại một công ty phần mềm nhỏ: lập trình API cho module gửi và duyệt đơn nghỉ phép bằng Node.js, viết unit test, sửa lỗi theo phản hồi của tester."),
        ("h", "Kỹ năng"),
        ("b", "SQL (MySQL), Draw.io, Git, Node.js cơ bản, Excel cơ bản."),
        ("b", "Tiếng Anh: TOEIC 750, đọc tài liệu kỹ thuật."),
    ],
    "CV_005.pdf": [
        ("h", "Thông tin cá nhân"),
        ("p", "Họ tên: Trịnh Thảo Vy"),
        ("p", "Email: thaovy.demo@example.com | Điện thoại: 0900 135 791"),
        ("p", "Học vấn: Sinh viên năm cuối, ngành Quản trị nhân lực, Đại học Lao động – Xã hội (2022 – 2026), GPA 3.4/4.0."),
        ("h", "Thực tập Phòng Nhân sự (2025, 3 tháng)"),
        ("b", "Thực tập tại một công ty sản xuất khoảng 120 nhân viên: tổng hợp dữ liệu chấm công hàng tháng bằng Excel, đối chiếu ngày công với bảng lương trước khi gửi kế toán."),
        ("b", "Chuẩn bị hồ sơ tham gia bảo hiểm xã hội cho nhân viên mới, cập nhật thông tin hợp đồng lao động vào bảng theo dõi."),
        ("h", "Hoạt động học tập"),
        ("b", "Có tham gia nhóm làm đề tài môn Hệ thống thông tin quản lý về quản lý đào tạo nội bộ."),
        ("b", "Tham gia CLB Nhân sự của trường, hỗ trợ tổ chức một buổi workshop về kỹ năng phỏng vấn."),
        ("h", "Kỹ năng"),
        ("b", "Excel (VLOOKUP, PivotTable), Google Sheets, soạn thảo văn bản hành chính."),
        ("b", "Hiểu quy trình chấm công, tính lương và bảo hiểm cơ bản. Tiếng Anh: đọc hiểu cơ bản."),
    ],
}


def render(items, out: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)  # A4
    y, left, right = 72, 72, 523

    def write(text: str, font: str, size: float, indent: float = 0, gap: float = 6):
        nonlocal page, y
        rect = pymupdf.Rect(left + indent, y, right, 800)
        name = "TB" if font == FONT_B else "TR"
        page.insert_font(fontname=name, fontfile=font)
        rc = page.insert_textbox(rect, text, fontname=name, fontsize=size, lineheight=1.35)
        if rc < 0:  # overflow -> new page
            page = doc.new_page(width=595, height=842)
            y = 72
            return write(text, font, size, indent, gap)
        used = (800 - y) - rc
        y += used + gap

    write(HEADER, FONT_B, 12, gap=14)
    for kind, text in items:
        if kind == "h":
            y += 6
            write(text, FONT_B, 11.5, gap=6)
        elif kind == "p":
            write(text, FONT, 11)
        else:
            write("• " + text, FONT, 11, indent=14)
    doc.set_metadata({"title": "Synthetic demo CV", "subject": "RE:CRUIT synthetic data - fake PII"})
    doc.subset_fonts()
    doc.save(out, garbage=4, deflate=True)


if __name__ == "__main__":
    out_dir = Path(sys.argv[1])
    for name, items in CVS.items():
        target = out_dir / name
        if target.exists():
            print("skip existing", name)
            continue
        render(items, target)
        print("wrote", target)
