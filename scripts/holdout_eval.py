"""Supplementary hold-out check, labelled independently by people (no AI pre-labels).

The workspace folder (e.g. data/Dữ liệu mới bổ sung/kiem_dinh, gitignored because the CVs contain personal data)
holds `cases.yaml`:

    rubrics: {JD_01: 47, JD_03: 48}          # LOCKED rubric ids
    labelers: [A, B]
    cases:
      - {case_id: R01, jd: JD_01, cv: ../CV/BA_va_Data/BA-intern_X.pdf}

Commands (run from the repo root, backend venv):
  export  --dir D            one empty Excel per labeler (GAN_NHAN_<L>.xlsx); no AI suggestion anywhere
  import  --dir D --labeler A  validate the filled Excel and write labels/<L>/<case>.json
                               (all 4-status cells filled; every quote must exist in the CV text)
  eval    --dir D --run JD_01=<run_id> --run JD_03=<run_id>
                             agreement system vs each labeler and vs the cases where both labelers agree,
                             inter-annotator agreement (% and Cohen's kappa), quote existence of system
                             quotes. Writes BAO_CAO_KIEM_DINH.md in the workspace (aggregates only, no names).
"""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import yaml  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

STATUS_VI = {"Đáp ứng": "supported", "Một phần": "partial", "Không thấy trong CV": "missing",
             "Chưa đủ thông tin": "insufficient_information"}
VI_STATUS = {v: k for k, v in STATUS_VI.items()}
PRIORITY_VI = {"must_have": "Bắt buộc", "should_have": "Nên có", "nice_to_have": "Điểm cộng"}


def load_ws(d: Path) -> dict:
    return yaml.safe_load((d / "cases.yaml").read_text(encoding="utf-8"))


def rubric_criteria(rubric_id: int) -> list[dict]:
    from app.db.models import Rubric
    from app.db.session import SessionLocal
    from app.schemas.common import RubricStatus

    with SessionLocal() as db:
        r = db.get(Rubric, rubric_id)
        if r is None or r.status != RubricStatus.approved_locked:
            raise SystemExit(f"rubric {rubric_id} must exist and be approved_locked")
        return [{"criterion_id": c.criterion_id, "name": c.name, "description": c.description,
                 "priority": c.priority.value, "supported": (c.level_descriptors or {}).get("supported", ""),
                 "partial": (c.level_descriptors or {}).get("partial", "")} for c in r.criteria]


def cv_segments(d: Path, rel: str):
    from app.services.documents import parse_document

    p = (d / rel).resolve()
    return parse_document(p.name, p.read_bytes()).segments


# ---------------------------------------------------------------- export
def export(d: Path) -> None:
    ws_cfg = load_ws(d)
    crit = {jd: rubric_criteria(rid) for jd, rid in ws_cfg["rubrics"].items()}
    thin = Side(style="thin", color="C9D3E6")
    head = PatternFill("solid", fgColor="0B2A8F")
    for labeler in ws_cfg["labelers"]:
        wb = Workbook()
        g = wb.active
        g.title = "Huong dan"
        for line in [
            f"PHIẾU GÁN NHÃN – NGƯỜI {labeler}",
            "1. Làm một mình, không trao đổi với người gán nhãn còn lại, không xem kết quả của hệ thống.",
            "2. Mỗi sheet là một ca (một CV với một JD). Mở file CV ghi ở dòng 2 để đọc.",
            "3. Với từng tiêu chí, chọn Trạng thái trong danh sách: Đáp ứng / Một phần / Không thấy trong CV / Chưa đủ thông tin.",
            "   - Đáp ứng: CV có bằng chứng cụ thể đủ mức “Đáp ứng” mô tả ở cột E.",
            "   - Một phần: có bằng chứng nhưng chỉ đạt mức cột F.",
            "   - Chưa đủ thông tin: CV có nhắc tới nhưng mơ hồ, chỉ là mong muốn, không đủ để kết luận.",
            "   - Không thấy trong CV: CV hoàn toàn không nhắc tới.",
            "4. Với Đáp ứng / Một phần: chép NGUYÊN VĂN 1 câu trong CV làm căn cứ vào cột Trích dẫn.",
            "5. Không dùng tên trường, tuổi, giới tính, quê quán… để đánh giá.",
        ]:
            g.append([line])
        g.column_dimensions["A"].width = 120
        g["A1"].font = Font(bold=True, size=14, color="0B2A8F")
        dv_list = '"' + ",".join(STATUS_VI) + '"'
        for case in ws_cfg["cases"]:
            sh = wb.create_sheet(case["case_id"])
            sh.append([f"Ca {case['case_id']} – {case['jd']}"])
            sh.append([f"File CV: {case['cv']}"])
            sh.append(["Mã", "Tiêu chí", "Mức ưu tiên", "Mô tả", "Đáp ứng là", "Một phần là", "Trạng thái", "Trích dẫn từ CV", "Ghi chú"])
            for c in crit[case["jd"]]:
                sh.append([c["criterion_id"], c["name"], PRIORITY_VI.get(c["priority"], c["priority"]), c["description"],
                           c["supported"], c["partial"], "", "", ""])
            for cell in sh[3]:
                cell.font, cell.fill = Font(bold=True, color="FFFFFF"), head
            sh["A1"].font = Font(bold=True, size=13, color="0B2A8F")
            for col, w in zip("ABCDEFGHI", (6, 30, 12, 45, 40, 40, 20, 50, 25)):
                sh.column_dimensions[col].width = w
            n = 3 + len(crit[case["jd"]])
            for row in sh.iter_rows(min_row=4, max_row=n):
                for cell in row:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
                row[6].fill = PatternFill("solid", fgColor="FFF4E5")
            dv = DataValidation(type="list", formula1=dv_list, allow_blank=True)
            sh.add_data_validation(dv)
            dv.add(f"G4:G{n}")
            sh.freeze_panes = "C4"
        out = d / f"GAN_NHAN_{labeler}.xlsx"
        if out.exists():
            raise SystemExit(f"{out.name} đã có, không ghi đè (xóa thủ công nếu muốn tạo lại)")
        wb.save(out)
        print("wrote", out.name)


# ---------------------------------------------------------------- import
def import_labels(d: Path, labeler: str, xlsx: Path | None = None) -> None:
    from app.services.normalization import normalize_for_match
    from app.services.validator import check_quote_existence

    ws_cfg = load_ws(d)
    crit = {jd: rubric_criteria(rid) for jd, rid in ws_cfg["rubrics"].items()}
    wb = load_workbook(xlsx or d / f"GAN_NHAN_{labeler}.xlsx", data_only=True)
    errors, warnings, out = [], [], {}
    for case in ws_cfg["cases"]:
        sh = wb[case["case_id"]]
        segs = cv_segments(d, case["cv"])
        rows = {str(r[0].value): r for r in sh.iter_rows(min_row=4) if r[0].value}
        labels = []
        for c in crit[case["jd"]]:
            r = rows.get(c["criterion_id"])
            status_vi = (r[6].value or "").strip() if r else ""
            quote = (r[7].value or "").strip() if r else ""
            if status_vi not in STATUS_VI:
                errors.append(f"{case['case_id']} {c['criterion_id']}: chưa chọn trạng thái hợp lệ")
                continue
            st = STATUS_VI[status_vi]
            verified = None
            if quote:
                # Human quotes often span several PDF lines; accept a match across the whole CV text.
                verified = check_quote_existence(quote, segs).exists or normalize_for_match(
                    quote.replace("|", " ")) in normalize_for_match(" ".join(x.text for x in segs).replace("|", " "))
                if not verified:
                    warnings.append(f"{case['case_id']} {c['criterion_id']}: trích dẫn không khớp văn bản máy đọc được")
            labels.append({"criterion_id": c["criterion_id"], "expected_status": st, "quote": quote or None,
                           "quote_verified": verified,
                           "notes": (r[8].value or "") if r else ""})
        out[case["case_id"]] = labels
    if errors:
        print("CHƯA NHẬP – cần sửa:\n  " + "\n  ".join(errors))
        raise SystemExit(1)
    target = d / "labels" / labeler
    target.mkdir(parents=True, exist_ok=True)
    for cid, labels in out.items():
        (target / f"{cid}.json").write_text(json.dumps({"case_id": cid, "labeler": labeler,
                                                        "label_source": "human_independent", "criteria": labels},
                                                       ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"đã nhập {len(out)} ca cho người {labeler}; {len(warnings)} trích dẫn không khớp văn bản máy đọc (chỉ cảnh báo)")
    for w in warnings:
        print("  cảnh báo:", w)


# ---------------------------------------------------------------- eval
def kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def evaluate(d: Path, runs: dict[str, list[int]]) -> None:
    from sqlalchemy import select

    from app.db.models import Candidate, CandidateScoreRecord, CriterionAssessmentRecord, EvidenceRecord
    from app.db.session import SessionLocal

    ws_cfg = load_ws(d)
    labelers = ws_cfg["labelers"]
    lab = {L: {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (d / "labels" / L).glob("*.json")} for L in labelers}
    pairs = {L: [] for L in labelers}
    both, consensus = [], []
    quotes_total = quotes_ok = 0
    missing_cases = []
    with SessionLocal() as db:
        for case in ws_cfg["cases"]:
            sha = hashlib.sha256((d / case["cv"]).resolve().read_bytes()).hexdigest()
            cand = run_id = None
            for rid in sorted(runs.get(case["jd"], []), reverse=True):  # newest scored screening of this CV
                c = db.execute(select(Candidate).where(Candidate.run_id == rid, Candidate.file_sha256 == sha)).scalars().first()
                if c is not None and db.get(CandidateScoreRecord, (rid, c.id)) is not None:
                    cand, run_id = c, rid
                    break
            if cand is None:
                missing_cases.append(case["case_id"])
                continue
            sysst = {a.criterion_id: a.status.value for a in db.execute(select(CriterionAssessmentRecord).where(
                CriterionAssessmentRecord.run_id == run_id, CriterionAssessmentRecord.candidate_id == cand.id)).scalars()}
            for e in db.execute(select(EvidenceRecord).where(EvidenceRecord.candidate_id == cand.id)).scalars():
                quotes_total += 1
                quotes_ok += bool(e.quote_exists)
            per = {L: {x["criterion_id"]: x["expected_status"] for x in lab[L].get(case["case_id"], {}).get("criteria", [])}
                   for L in labelers}
            for cid, s in sysst.items():
                for L in labelers:
                    if cid in per[L]:
                        pairs[L].append((per[L][cid], s))
                if all(cid in per[L] for L in labelers):
                    hs = [per[L][cid] for L in labelers]
                    both.append(hs)
                    if len(set(hs)) == 1:
                        consensus.append((hs[0], s))

    def pct(xs):
        return (sum(a == b for a, b in xs), len(xs))

    lines = ["# Kiểm định bổ sung trên CV thật (nhãn do người gán độc lập)", "",
             "Nhãn do các thành viên gán độc lập từ đầu, không có gợi ý của AI. Báo cáo chỉ ghi số liệu tổng hợp.", "",
             "| Chỉ số | Kết quả |", "|---|---|"]
    for L in labelers:
        ok, n = pct(pairs[L])
        lines.append(f"| Hệ thống khớp nhãn người {L} | {ok}/{n} ({ok / n * 100:.1f}%) |" if n else f"| Hệ thống khớp nhãn người {L} | – |")
    if len(labelers) == 2 and both:
        a, b = [x[0] for x in both], [x[1] for x in both]
        ok = sum(x == y for x, y in zip(a, b))
        k = kappa(a, b)
        lines.append(f"| Hai người gán nhãn khớp nhau | {ok}/{len(both)} ({ok / len(both) * 100:.1f}%), Cohen's kappa {k:.2f} |")
        ok, n = pct(consensus)
        if n:
            lines.append(f"| Hệ thống khớp ở các tiêu chí hai người đồng ý | {ok}/{n} ({ok / n * 100:.1f}%) |")
    if quotes_total:
        lines.append(f"| Trích dẫn của hệ thống có thật trong CV | {quotes_ok}/{quotes_total} ({quotes_ok / quotes_total * 100:.1f}%) |")
    if missing_cases:
        lines.append(f"\nCa chưa có kết quả chấm: {', '.join(missing_cases)}")
    report = "\n".join(lines) + "\n"
    (d / "BAO_CAO_KIEM_DINH.md").write_text(report, encoding="utf-8")
    print(report)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("export", "import", "eval"):
        p = sub.add_parser(name)
        p.add_argument("--dir", type=Path, required=True)
        if name == "import":
            p.add_argument("--labeler", required=True)
            p.add_argument("--xlsx", type=Path, help="file Excel đã điền (mặc định GAN_NHAN_<L>.xlsx trong --dir)")
        if name == "eval":
            p.add_argument("--run", action="append", default=[], help="JD_01=<run_id> (lặp lại được)")
    a = ap.parse_args()
    if a.cmd == "export":
        export(a.dir)
    elif a.cmd == "import":
        import_labels(a.dir, a.labeler, a.xlsx)
    else:
        runs: dict[str, list[int]] = {}
        for k, v in (x.split("=") for x in a.run):
            runs.setdefault(k, []).append(int(v))
        evaluate(a.dir, runs)


if __name__ == "__main__":
    main()
