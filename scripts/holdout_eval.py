"""Supplementary hold-out check, labelled independently by people (no AI pre-labels).

The workspace folder (e.g. data/Dữ liệu mới bổ sung/kiem_dinh, gitignored because the CVs contain personal data)
holds `cases.yaml`:

    rubrics: {JD_01: 47, JD_03: 48}          # LOCKED rubric ids
    labelers: [A, B]                          # everyone who labels
    runs: {JD_01: [16, 18], JD_03: [17]}     # screening runs holding the system results (optional, else --run)
    cases:
      - {case_id: R01, jd: JD_01, cv: ../CV/BA_va_Data/BA-intern_X.pdf}
      - {case_id: N01, jd: JD_06, cv: ..., labelers: [C, D]}   # optional: only these two label this case

Commands (run from the repo root, backend venv):
  export  --dir D [--tag dot1] [--prefix N]  one empty Excel per labeler (GAN_NHAN_<L>[_<tag>].xlsx) holding only that labeler's
                               cases whose rubric is already locked and that are not labelled yet; never overwrites
  import  --dir D --labeler A [--xlsx F]  validate the filled Excel and write labels/<L>/<case>.json for every
                               case sheet in it (all 4-status cells filled; quotes checked against the CV text)
  eval    --dir D [--run JD_01=<run_id> ...]  (runs default to `runs` in cases.yaml)
                             agreement system vs each labeler and vs the cases where both labelers agree,
                             inter-annotator agreement (% and Cohen's kappa), quote existence of system
                             quotes, per group (case-id prefix). Writes BAO_CAO_KIEM_DINH.md and
                             labels_consensus.json (aggregates only, no names).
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


def case_labelers(ws_cfg: dict, case: dict) -> list[str]:
    return case.get("labelers") or ws_cfg["labelers"]


def rubric_criteria(rubric_id: int | None, strict: bool = True) -> list[dict] | None:
    from app.db.models import Rubric
    from app.db.session import SessionLocal
    from app.schemas.common import RubricStatus

    with SessionLocal() as db:
        r = db.get(Rubric, rubric_id) if rubric_id else None
        if r is None or r.status != RubricStatus.approved_locked:
            if not strict:
                return None
            raise SystemExit(f"rubric {rubric_id} must exist and be approved_locked")
        return [{"criterion_id": c.criterion_id, "name": c.name, "description": c.description,
                 "priority": c.priority.value, "supported": (c.level_descriptors or {}).get("supported", ""),
                 "partial": (c.level_descriptors or {}).get("partial", "")} for c in r.criteria]


def cv_segments(d: Path, rel: str):
    from app.services.documents import parse_document

    p = (d / rel).resolve()
    return parse_document(p.name, p.read_bytes()).segments


# ---------------------------------------------------------------- export
def export(d: Path, tag: str | None = None, prefix: str | None = None) -> None:
    ws_cfg = load_ws(d)
    crit = {jd: rubric_criteria(rid, strict=False) for jd, rid in ws_cfg["rubrics"].items()}
    waiting = sorted(jd for jd, c in crit.items() if c is None)
    if waiting:
        print("rubric chưa khóa, bỏ qua các ca của:", ", ".join(waiting))
    thin = Side(style="thin", color="C9D3E6")
    head = PatternFill("solid", fgColor="0B2A8F")
    for labeler in ws_cfg["labelers"]:
        mine = [c for c in ws_cfg["cases"] if labeler in case_labelers(ws_cfg, c) and crit.get(c["jd"])
                and c["case_id"].startswith(prefix or "")
                and not (d / "labels" / labeler / f"{c['case_id']}.json").exists()]
        if not mine:
            continue
        out = d / (f"GAN_NHAN_{labeler}_{tag}.xlsx" if tag else f"GAN_NHAN_{labeler}.xlsx")
        if out.exists():
            print(f"{out.name} đã có, không ghi đè")
            continue
        wb = Workbook()
        g = wb.active
        g.title = "Huong dan"
        for line in [
            f"PHIẾU GÁN NHÃN – NGƯỜI {labeler} – {len(mine)} ca: {', '.join(c['case_id'] for c in mine)}",
            "1. Làm một mình, không trao đổi với người gán nhãn khác, không xem kết quả của hệ thống hay nhãn cũ.",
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
        for case in mine:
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
        wb.save(out)
        print("wrote", out.name, len(mine), "ca")


# ---------------------------------------------------------------- import
def import_labels(d: Path, labeler: str, xlsx: Path | None = None) -> None:
    from app.services.normalization import normalize_for_match
    from app.services.validator import check_quote_existence

    ws_cfg = load_ws(d)
    crit = {jd: rubric_criteria(rid, strict=False) for jd, rid in ws_cfg["rubrics"].items()}
    wb = load_workbook(xlsx or d / f"GAN_NHAN_{labeler}.xlsx", data_only=True)
    errors, warnings, out = [], [], {}
    for case in ws_cfg["cases"]:
        if case["case_id"] not in wb.sheetnames or labeler not in case_labelers(ws_cfg, case):
            continue
        if not crit.get(case["jd"]):
            raise SystemExit(f"rubric của {case['jd']} chưa khóa")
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
    runs = runs or {jd: (v if isinstance(v, list) else [v]) for jd, v in (ws_cfg.get("runs") or {}).items()}
    labelers = ws_cfg["labelers"]
    lab = {L: {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (d / "labels" / L).glob("*.json")}
           for L in labelers}
    # per group (case-id prefix: B = CV written by the team, R/N = real CVs) and overall
    stats: dict[str, dict] = {}

    def grp(name: str) -> dict:
        return stats.setdefault(name, {"sys_vs_one": [], "both": [], "consensus": [], "cases": 0,
                                       "full": 0, "quotes": [0, 0]})

    consensus_out: dict[str, dict] = {}
    missing_cases, unlabeled = [], []
    with SessionLocal() as db:
        for case in ws_cfg["cases"]:
            case_id = case["case_id"]
            who = [L for L in case_labelers(ws_cfg, case) if case_id in lab.get(L, {})]
            if len(who) < 2:
                unlabeled.append(f"{case_id} ({len(who)}/2)")
            if not who:
                continue
            sha = hashlib.sha256((d / case["cv"]).resolve().read_bytes()).hexdigest()
            cand = run_id = None
            for rid in sorted(runs.get(case["jd"], []), reverse=True):  # newest scored screening of this CV
                c = db.execute(select(Candidate).where(Candidate.run_id == rid, Candidate.file_sha256 == sha)).scalars().first()
                if c is not None and db.get(CandidateScoreRecord, (rid, c.id)) is not None:
                    cand, run_id = c, rid
                    break
            if cand is None:
                missing_cases.append(case_id)
                continue
            sysst = {a.criterion_id: a.status.value for a in db.execute(select(CriterionAssessmentRecord).where(
                CriterionAssessmentRecord.run_id == run_id, CriterionAssessmentRecord.candidate_id == cand.id)).scalars()}
            ev = db.execute(select(EvidenceRecord).where(EvidenceRecord.candidate_id == cand.id)).scalars().all()
            groups = [grp("Tất cả"), grp(case_id[0])]
            for st in groups:
                st["cases"] += 1
                st["full"] += len(who) >= 2
                st["quotes"][0] += sum(bool(e.quote_exists) for e in ev)
                st["quotes"][1] += len(ev)
            per = {L: {x["criterion_id"]: x["expected_status"] for x in lab[L][case_id]["criteria"]} for L in who[:2]}
            cons = {}
            for cid, s in sysst.items():
                hs = [per[L][cid] for L in who[:2] if cid in per[L]]
                for st in groups:
                    st["sys_vs_one"] += [(h, s) for h in hs]
                if len(hs) == 2:
                    for st in groups:
                        st["both"].append((hs[0], hs[1]))
                    if hs[0] == hs[1]:
                        cons[cid] = hs[0]
                        for st in groups:
                            st["consensus"].append((hs[0], s))
            consensus_out[case_id] = {"jd": case["jd"], "rubric_id": ws_cfg["rubrics"][case["jd"]], "cv": case["cv"],
                                      "run_id": run_id, "labels": len(who), "consensus": cons, "system": sysst}

    def pct(xs) -> str:
        ok, n = sum(a == b for a, b in xs), len(xs)
        return f"{ok}/{n} ({ok / n * 100:.1f}%)".replace(".", ",") if n else "–"

    def iaa(xs) -> str:
        if not xs:
            return "–"
        k = kappa([a for a, _ in xs], [b for _, b in xs])
        return pct(xs) + (f", kappa {k:.2f}".replace(".", ",") if k is not None else "")

    names = {"Tất cả": "Tất cả", "B": "CV do nhóm viết (B)", "R": "CV thật, đợt 1 (R)", "N": "CV thật, đợt 2 (N)"}
    order = [k for k in names if k in stats] + sorted(k for k in stats if k not in names)
    quotes = {k: [(1, 1)] * stats[k]["quotes"][0] + [(1, 0)] * (stats[k]["quotes"][1] - stats[k]["quotes"][0])
              for k in order}
    lines = ["# Bộ kiểm định do người gán nhãn độc lập", "",
             "Mỗi ca do 2 thành viên gán nhãn độc lập từ đầu, không có gợi ý của AI và không xem kết quả của hệ thống. "
             "Báo cáo chỉ ghi số liệu tổng hợp.", "",
             "| Chỉ số | " + " | ".join(names.get(k, k) for k in order) + " |",
             "|---|" + "---|" * len(order),
             "| Số ca có kết quả (đủ 2 nhãn) | " + " | ".join(f"{stats[k]['cases']} ({stats[k]['full']})" for k in order) + " |",
             "| Hai người gán nhãn khớp nhau | " + " | ".join(iaa(stats[k]["both"]) for k in order) + " |",
             "| Hệ thống khớp ở tiêu chí hai người đồng ý | " + " | ".join(pct(stats[k]["consensus"]) for k in order) + " |",
             "| Hệ thống khớp với từng người gán nhãn | " + " | ".join(pct(stats[k]["sys_vs_one"]) for k in order) + " |",
             "| Trích dẫn của hệ thống có thật trong CV | " + " | ".join(pct(quotes[k]) for k in order) + " |"]
    if "Tất cả" in stats and stats["Tất cả"]["consensus"]:
        conf = Counter((h, s) for h, s in stats["Tất cả"]["consensus"] if h != s)
        lines += ["", "## Lệch thường gặp (nhãn hai người đồng ý → hệ thống)", ""]
        lines += [f"- {VI_STATUS[h]} → {VI_STATUS[s]}: {n} lần" for (h, s), n in conf.most_common(6)]
    if unlabeled:
        lines.append(f"\nCa chưa đủ 2 nhãn: {', '.join(unlabeled)}")
    if missing_cases:
        lines.append(f"\nCa chưa có kết quả chấm: {', '.join(missing_cases)}")
    report = "\n".join(lines) + "\n"
    (d / "BAO_CAO_KIEM_DINH.md").write_text(report, encoding="utf-8")
    (d / "labels_consensus.json").write_text(json.dumps(consensus_out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(report)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("export", "import", "eval"):
        p = sub.add_parser(name)
        p.add_argument("--dir", type=Path, required=True)
        if name == "export":
            p.add_argument("--tag", help="hậu tố tên file, ví dụ dot2")
            p.add_argument("--prefix", help="chỉ xuất các ca có mã bắt đầu bằng chuỗi này, ví dụ N")
        if name == "import":
            p.add_argument("--labeler", required=True)
            p.add_argument("--xlsx", type=Path, help="file Excel đã điền (mặc định GAN_NHAN_<L>.xlsx trong --dir)")
        if name == "eval":
            p.add_argument("--run", action="append", default=[], help="JD_01=<run_id> (lặp lại được)")
    a = ap.parse_args()
    if a.cmd == "export":
        export(a.dir, a.tag, a.prefix)
    elif a.cmd == "import":
        import_labels(a.dir, a.labeler, a.xlsx)
    else:
        runs: dict[str, list[int]] = {}
        for k, v in (x.split("=") for x in a.run):
            runs.setdefault(k, []).append(int(v))
        evaluate(a.dir, runs)


if __name__ == "__main__":
    main()
