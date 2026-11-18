"""Excel workflow for benchmark labelling (F34).

  export  – build an Excel workbook from the empty templates in data/benchmark/labels/ (made by
            make_label_templates.py from LOCKED rubrics) so non-technical reviewers can label in Excel.
            With --prefill, cells are pre-filled from a Claude pre-label file (team decision 16/11/2026)
            for humans to review/correct; every pre-filled quote is checked against the CV first.
  import  – read the filled workbook, validate it, and write labels/Bxx.json (or Bxx.reviewer2.json).
            Nothing is written for a case that has errors. For a pre-filled workbook each label records
            label_source = "claude_prelabel_human_reviewed" and how many cells the reviewer changed,
            and the case must be ticked as reviewed.

Usage:
  python scripts/label_sheet.py export [--out data/benchmark/GAN_NHAN_BENCHMARK.xlsx] [--prefill <json>]
  python scripts/label_sheet.py import --xlsx <file> [--reviewer2] [--dry-run]

Validation (import):
  * status is one of the 4 allowed values; every criterion of a case is filled (partially filled case = error)
  * `missing` must have no quotes; `supported`/`partial` should have at least one (warning)
  * each quote must exist in the CV text – same check the system uses (exact/normalised = OK,
    near-verbatim fuzzy = warning, not found = error)
  * labeler name is required for every case that has labels
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import yaml  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

from app.schemas.common import QuoteMatchType  # noqa: E402
from app.services.documents import parse_document, segments_to_text  # noqa: E402
from app.services.validator import check_quote_existence  # noqa: E402

DATA = ROOT / "data"
BENCH = DATA / "benchmark"
LABELS = BENCH / "labels"
STATUSES = ["supported", "partial", "missing", "insufficient_information"]
PRIORITY_VI = {"must_have": "Bắt buộc", "should_have": "Nên có", "nice_to_have": "Điểm cộng"}

# Sheet "Nhãn" columns (1-based). Inputs are J..N.
COLS = ["Ca", "JD", "File CV", "Mã tiêu chí", "Tiêu chí", "Mức ưu tiên", "Mô tả tiêu chí",
        "Thế nào là supported", "Thế nào là partial", "TRẠNG THÁI", "Trích dẫn 1", "Trích dẫn 2",
        "Trích dẫn 3", "Ghi chú / lý do"]
WIDTHS = [6, 8, 26, 8, 28, 11, 45, 40, 40, 24, 40, 40, 40, 35]
C_STATUS, C_Q1, C_NOTE = 10, 11, 14

INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
BAND_FILL = PatternFill("solid", fgColor="F2F2F2")
THIN = Side(style="thin", color="BFBFBF")
WRAP = Alignment(wrap_text=True, vertical="top")


def _manifest_cases() -> dict:
    m = yaml.safe_load((DATA / "manifest.yaml").read_text(encoding="utf-8"))
    return {c["case_id"]: c for c in m["cvs"] if c.get("split") == "benchmark"}, m["jds"]


def _cv_segments(rel: str):
    p = DATA / rel
    return parse_document(p.name, p.read_bytes()).segments


def _templates() -> list[dict]:
    files = sorted(p for p in LABELS.glob("B*.json") if ".reviewer2" not in p.name)
    if not files:
        raise SystemExit("Chưa có file mẫu nhãn. Chạy make_label_templates.py trước.")
    return [json.loads(p.read_text(encoding="utf-8")) for p in files]


def _rubric_snapshot(jd: str, rubric_id: int) -> dict:
    snap = json.loads((BENCH / "rubrics" / f"{jd}_rubric{rubric_id}.json").read_text(encoding="utf-8"))
    return {c["criterion_id"]: c for c in snap["criteria"]}


PREFILL_MARK = "prefilled:"


def _load_prefill(path: Path, templates: list[dict]) -> dict:
    """Load + validate pre-labels: every criterion present, valid status, quotes exist in the CV."""
    pre = json.loads(path.read_text(encoding="utf-8"))["cases"]
    problems = []
    for t in templates:
        case = pre.get(t["case_id"], {})
        segs = _cv_segments(t["cv_file"])
        for c in t["criteria"]:
            item = case.get(c["criterion_id"])
            if item is None:
                problems.append(f"{t['case_id']} {c['criterion_id']}: thiếu gợi ý")
                continue
            status, quotes, _ = item
            if status not in STATUSES:
                problems.append(f"{t['case_id']} {c['criterion_id']}: trạng thái '{status}' không hợp lệ")
            if status == "missing" and quotes:
                problems.append(f"{t['case_id']} {c['criterion_id']}: missing nhưng có trích dẫn")
            for q in quotes:
                chk = check_quote_existence(q, segs)
                if not chk.exists or chk.match_type == QuoteMatchType.fuzzy_located:
                    problems.append(f"{t['case_id']} {c['criterion_id']}: trích dẫn không khớp nguyên văn: \"{q[:70]}\"")
    if problems:
        raise SystemExit("File gợi ý có lỗi, không tạo Excel:\n  " + "\n  ".join(problems))
    return pre


def export(out: Path, prefill: Path | None = None) -> None:
    cases, jds = _manifest_cases()
    templates = _templates()
    pre = _load_prefill(prefill, templates) if prefill else None
    wb = Workbook()
    if pre:
        wb.properties.keywords = PREFILL_MARK + prefill.name

    # --- Hướng dẫn
    ws = wb.active
    ws.title = "Hướng dẫn"
    guide = [
        ("GÁN NHÃN BENCHMARK – RE:CRUIT", True),
        ("Nhãn là ground truth do CON NGƯỜI xác lập. Không xem kết quả AI trước khi gán xong.", False),
        ("", False),
        ("CÁCH LÀM", True),
        ("1. Sheet 'Phân công': điền tên mình vào cột 'Người gán chính' ở các ca được giao.", False),
        ("2. Mở CV gốc (đường dẫn ở cột 'File CV', trong thư mục data của repo) và đọc kỹ.", False),
        ("3. Sheet 'Nhãn': lọc cột 'Ca' theo ca của mình. Với MỖI tiêu chí, điền các ô màu vàng:", False),
        ("   • TRẠNG THÁI: chọn trong danh sách thả xuống.", False),
        ("   • Trích dẫn 1–3: COPY NGUYÊN VĂN từ sheet 'Văn bản CV' (không gõ lại, không sửa chữ). Để trống nếu missing.", False),
        ("   • Ghi chú: lý do ngắn, nhất là khi phân vân.", False),
        ("4. Phải điền HẾT các tiêu chí của một ca. Ca điền dở sẽ bị báo lỗi khi nhập.", False),
        ("5. Lưu file, gửi cho người phụ trách. Claude sẽ kiểm tra (trích dẫn có thật trong CV không, có ô trống không) rồi nhập vào hệ thống.", False),
        ("", False),
        ("ĐỊNH NGHĨA TRẠNG THÁI", True),
        ("supported – Có bằng chứng cụ thể cho thấy ứng viên ĐÃ làm/đã có, đáp ứng đầy đủ mô tả 'supported'.", False),
        ("partial – Có bằng chứng cụ thể nhưng chỉ đáp ứng một phần (mức cơ bản, phạm vi nhỏ, vai trò hỗ trợ, chỉ liệt kê công cụ).", False),
        ("missing – CV KHÔNG có nội dung nào liên quan đến tiêu chí.", False),
        ("insufficient_information – Có nội dung liên quan nhưng mơ hồ, tự nhận xét chung chung, hoặc chỉ là MONG MUỐN/Ý ĐỊNH.", False),
        ("Phân vân giữa missing và insufficient_information: có BẤT KỲ nội dung liên quan trực tiếp → insufficient_information.", False),
        ("", False),
        ("CÔNG BẰNG", True),
        ("Không dùng tên trường, danh tiếng trường, tuổi, năm sinh, giới tính, quê quán, hôn nhân khi gán nhãn.", False),
        ("Với thực tập sinh: đồ án, dự án nhóm, cuộc thi, hoạt động ngoại khóa là bằng chứng hợp lệ.", False),
        ("Chi tiết: data/benchmark/LABELING_GUIDE.md", False),
    ]
    if pre:
        guide[1:3] = [
            ("FILE NÀY ĐÃ ĐƯỢC CLAUDE ĐIỀN GỢI Ý SẴN (quyết định của nhóm 16/11/2026). Việc của bạn là KIỂM TRA và SỬA.", True),
            ("Đọc CV gốc, đối chiếu từng dòng; sai thì sửa thẳng vào ô vàng. Ô có ghi chú 'Cân nhắc…' là chỗ Claude phân vân – xem kỹ.", False),
            ("Không đồng ý dễ dãi: báo cáo eval sẽ ghi rõ nhãn là 'Claude gợi ý, người duyệt' và đếm số ô bạn đã sửa.", False),
            ("Duyệt xong một ca thì đánh 'x' vào cột 'Đã duyệt xong' ở sheet 'Phân công' (bắt buộc).", False),
        ]
    for i, (text, bold) in enumerate(guide, 1):
        c = ws.cell(row=i, column=1, value=text)
        c.font = Font(bold=bold, size=13 if i == 1 else 11)
    ws.column_dimensions["A"].width = 130

    # --- Phân công
    wa = wb.create_sheet("Phân công")
    head = ["Ca", "JD", "Vị trí", "File CV", "Số tiêu chí", "Người gán chính", "Ngày gán", "Người gán 2 (nếu có)",
            "Đã duyệt xong (x)"]
    wa.append(head)
    for t in templates:
        role = jds.get(t["jd"], {}).get("role", "")
        wa.append([t["case_id"], t["jd"], role, t["cv_file"], len(t["criteria"]), "", "", "", ""])
    for col, w in zip("ABCDEFGHI", [6, 8, 42, 34, 10, 22, 12, 22, 16]):
        wa.column_dimensions[col].width = w
    for c in wa[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD_FILL
    for row in wa.iter_rows(min_row=2, min_col=6, max_col=9):
        for c in row:
            c.fill = INPUT_FILL
    wa.freeze_panes = "A2"

    # --- Nhãn
    wl = wb.create_sheet("Nhãn")
    wl.append(COLS)
    for c in wl[1]:
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD_FILL, WRAP
    for i, w in enumerate(WIDTHS, 1):
        wl.column_dimensions[wl.cell(row=1, column=i).column_letter].width = w
    dv = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True,
                        showErrorMessage=True, errorTitle="Giá trị không hợp lệ",
                        error="Chọn 1 trong 4 trạng thái trong danh sách.")
    wl.add_data_validation(dv)
    r = 2
    for n, t in enumerate(templates):
        crit = _rubric_snapshot(t["jd"], t["rubric_id"])
        band = BAND_FILL if n % 2 else None
        for c in t["criteria"]:
            k = crit[c["criterion_id"]]
            status, quotes, note = ("", [], "")
            if pre:
                status, quotes, note = pre[t["case_id"]][c["criterion_id"]]
            q = (list(quotes) + ["", "", ""])[:3]
            row = [t["case_id"], t["jd"], t["cv_file"], c["criterion_id"], k["name"],
                   PRIORITY_VI.get(k["priority"], k["priority"]), k.get("description") or "",
                   k.get("supported") or "", k.get("partial") or "", status, q[0], q[1], q[2], note]
            for col, v in enumerate(row, 1):
                cell = wl.cell(row=r, column=col, value=v)
                cell.alignment, cell.border = WRAP, Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
                if C_STATUS <= col <= C_NOTE:
                    cell.fill = INPUT_FILL
                elif band:
                    cell.fill = band
            dv.add(wl.cell(row=r, column=C_STATUS))
            r += 1
    wl.freeze_panes = "F2"
    wl.auto_filter.ref = f"A1:{wl.cell(row=r - 1, column=len(COLS)).coordinate}"

    # --- Văn bản CV (exact text the system sees; copy quotes from here)
    wt = wb.create_sheet("Văn bản CV")
    wt.append(["Ca", "File CV", "Nội dung CV (copy trích dẫn từ đây)"])
    for c in wt[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD_FILL
    for t in templates:
        wt.append([t["case_id"], t["cv_file"], segments_to_text(_cv_segments(t["cv_file"]))])
    wt.column_dimensions["A"].width, wt.column_dimensions["B"].width, wt.column_dimensions["C"].width = 6, 30, 150
    for row in wt.iter_rows(min_row=2):
        for c in row:
            c.alignment = WRAP
    wt.freeze_panes = "A2"

    wb.active = 0
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    extra = " (đã điền sẵn gợi ý của Claude, mọi trích dẫn đã kiểm tra khớp CV)" if pre else ""
    print(f"Đã tạo {out}:{len(templates)} ca, {r - 2} dòng tiêu chí{extra}.")


def _clean(v) -> str:
    return "" if v is None else str(v).strip()


def import_(xlsx: Path, reviewer2: bool, dry_run: bool, prelabels: Path | None = None) -> int:
    wb = load_workbook(xlsx, data_only=True)
    mark = wb.properties.keywords or ""
    pre = None
    if mark.startswith(PREFILL_MARK):
        prelabels = BENCH / mark[len(PREFILL_MARK):]
    # Re-saving the file in another app (e.g. Google Sheets) can drop the marker; --prelabels restores it.
    if prelabels:
        pre = json.loads(prelabels.read_text(encoding="utf-8"))["cases"]
        print("File có gợi ý sẵn của Claude: nhãn sẽ được ghi nguồn 'claude_prelabel_human_reviewed'.\n")
    who = {}
    for row in wb["Phân công"].iter_rows(min_row=2, values_only=True):
        if row and row[0]:
            row = list(row) + [None] * 9
            who[_clean(row[0])] = {"main": _clean(row[5]), "date": _clean(row[6]), "r2": _clean(row[7]),
                                   "reviewed": _clean(row[8]).lower() in ("x", "đã", "ok", "yes", "có")}
    rows: dict[str, list] = {}
    for row in wb["Nhãn"].iter_rows(min_row=2, values_only=True):
        if row and row[0]:
            rows.setdefault(_clean(row[0]), []).append(row)

    templates = {t["case_id"]: t for t in _templates()}
    errors_total, written = 0, []
    for case_id, crit_rows in sorted(rows.items()):
        filled = [x for x in crit_rows if _clean(x[C_STATUS - 1])]
        if not filled:
            continue  # case not labelled yet
        t = templates.get(case_id)
        errs, warns = [], []
        if t is None:
            print(f"{case_id}: LỖI – không có trong file mẫu nhãn")
            errors_total += 1
            continue
        if len(filled) < len(crit_rows):
            errs.append(f"mới điền {len(filled)}/{len(crit_rows)} tiêu chí")
        labeler = who.get(case_id, {}).get("r2" if reviewer2 else "main", "")
        if not labeler:
            errs.append("thiếu tên người gán ở sheet 'Phân công'")
        if pre and not who.get(case_id, {}).get("reviewed"):
            if not dry_run or labeler:
                errs.append("chưa đánh 'x' ở cột 'Đã duyệt xong' (sheet 'Phân công')")
        segs = _cv_segments(t["cv_file"])
        out_criteria = []
        for x in crit_rows:
            cid, status = _clean(x[3]), _clean(x[C_STATUS - 1])
            quotes = [_clean(q) for q in x[C_Q1 - 1:C_Q1 + 2] if _clean(q)]
            if status and status not in STATUSES:
                errs.append(f"{cid}: trạng thái '{status}' không hợp lệ")
            if status == "missing" and quotes:
                errs.append(f"{cid}: 'missing' thì không được có trích dẫn")
            if status in ("supported", "partial") and not quotes:
                warns.append(f"{cid}: '{status}' nhưng chưa có trích dẫn")
            for q in quotes:
                chk = check_quote_existence(q, segs)
                if not chk.exists:
                    errs.append(f"{cid}: không tìm thấy trích dẫn trong CV: \"{q[:70]}\"")
                elif chk.match_type == QuoteMatchType.fuzzy_located:
                    warns.append(f"{cid}: trích dẫn gần đúng (nên copy lại nguyên văn): \"{q[:70]}\"")
            out_criteria.append({"criterion_id": cid, "name": _clean(x[4]), "expected_status": status,
                                 "expected_quotes": quotes, "notes": _clean(x[C_NOTE - 1])})
        for w in warns:
            print(f"{case_id}: cảnh báo – {w}")
        for e in errs:
            print(f"{case_id}: LỖI – {e}")
        if errs:
            errors_total += len(errs)
            continue
        expected_ids = [c["criterion_id"] for c in t["criteria"]]
        if [c["criterion_id"] for c in out_criteria] != expected_ids:
            print(f"{case_id}: LỖI – danh sách tiêu chí khác file mẫu (rubric {t['rubric_id']})")
            errors_total += 1
            continue
        label = {**t, "labeler": labeler,
                 "labeled_at": who.get(case_id, {}).get("date") or date.today().isoformat(),
                 "criteria": out_criteria}
        if pre and case_id in pre:
            st = sum(c["expected_status"] != pre[case_id][c["criterion_id"]][0] for c in out_criteria)
            qt = sum(c["expected_quotes"] != pre[case_id][c["criterion_id"]][1] for c in out_criteria)
            label["label_source"] = "claude_prelabel_human_reviewed"
            if not reviewer2 and who.get(case_id, {}).get("r2"):
                label["second_reviewer"] = who[case_id]["r2"]  # reviewed together on the same sheet, not independent
            label["prelabel_changes"] = {"criteria": len(out_criteria), "status_changed": st, "quotes_changed": qt}
            print(f"{case_id}: người duyệt đã đổi {st}/{len(out_criteria)} trạng thái, {qt} ô trích dẫn so với gợi ý.")
        target = LABELS / (f"{case_id}.reviewer2.json" if reviewer2 else f"{case_id}.json")
        if not dry_run:
            target.write_text(json.dumps(label, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append(case_id)
    action = "Kiểm tra OK (chưa ghi)" if dry_run else "Đã ghi nhãn"
    print(f"\n{action}: {', '.join(written) or 'không có ca nào'}. Số lỗi: {errors_total}.")
    return 1 if errors_total else 0


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--out", type=Path, default=BENCH / "GAN_NHAN_BENCHMARK.xlsx")
    e.add_argument("--prefill", type=Path, help="file gợi ý của Claude, vd data/benchmark/prelabels_claude.json")
    i = sub.add_parser("import")
    i.add_argument("--xlsx", type=Path, required=True)
    i.add_argument("--reviewer2", action="store_true", help="ghi Bxx.reviewer2.json (người gán thứ hai)")
    i.add_argument("--dry-run", action="store_true")
    i.add_argument("--prelabels", type=Path, help="file gợi ý của Claude, khi file Excel bị mất dấu 'đã điền sẵn'")
    a = ap.parse_args()
    if a.cmd == "export":
        export(a.out, a.prefill)
    else:
        sys.exit(import_(a.xlsx, a.reviewer2, a.dry_run, a.prelabels))


if __name__ == "__main__":
    main()
