"""Keyword-matching baseline on the benchmark (report §4.2.6).

An ATS-style filter: for each criterion, take the keywords of the locked rubric (name + description +
"supported" descriptor), measure how many appear in the CV text, and map the coverage to a status:
coverage >= t_sup -> supported, >= t_part -> partial, else missing (a keyword filter cannot say
"insufficient_information"). The score uses the same Python formula as the system.

To keep the comparison fair to the baseline, the two thresholds are chosen by grid search to MAXIMISE the
baseline's agreement with the human labels (an optimistic, oracle-tuned baseline). No LLM call is made.

Usage: python evals/keyword_baseline.py [--out evals/reports]
Needs the local database (weights of the locked benchmark rubrics) and the system eval reports of runs 8-12.
"""

import argparse
import json
import re
import sys
from datetime import datetime
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

SYSTEM_REPORTS = ["20261118-0822_run8", "20261118-0822_run9", "20261118-0822_run10",
                  "20261118-0822_run11", "20261118-0822_run12"]
STOP = set("""và các của có cho trong với là được những một hoặc về như từ để theo khi đã này đó trên tại
các bằng hay nhưng mức không chưa cũng rất nhiều ít người thể hiện cv ứng viên
the and or of in to for with a an on at by is are be as from that this such any etc e g""".split())
TRAPS = {"B02": "CV tự khai phóng đại", "B10": "từ khóa đúng, sai ngữ cảnh", "B15": "từ khóa “AI” sai ngữ cảnh"}


def tokens(text: str) -> list[str]:
    from app.services.normalization import normalize_for_match
    return re.findall(r"[^\W_]+", normalize_for_match(text))


def keywords(text: str) -> set[str]:
    """Technical single words (ascii, >= 3 chars, e.g. sql, bpmn, excel) + word pairs without stop words
    (Vietnamese meaning lives in pairs of syllables: 'phân tích', 'yêu cầu')."""
    tk = tokens(text)
    singles = {t for t in tk if t.isascii() and len(t) >= 3 and t not in STOP}
    pairs = {f"{a} {b}" for a, b in zip(tk, tk[1:]) if a not in STOP and b not in STOP}
    return singles | pairs


def coverage(kw: set[str], cv_text: str) -> float:
    if not kw:
        return 0.0
    tk = tokens(cv_text)
    have = set(tk) | {f"{a} {b}" for a, b in zip(tk, tk[1:])}
    return len(kw & have) / len(kw)


def status(cov: float, t_sup: float, t_part: float) -> str:
    return "supported" if cov >= t_sup else "partial" if cov >= t_part else "missing"


def score(statuses: dict[str, str], weights: dict[str, float]) -> float:
    contrib = {"supported": 1.0, "partial": 0.5}
    return round(sum(contrib.get(s, 0.0) * weights[c] for c, s in statuses.items()), 2)


def load() -> list[dict]:
    from app.db.models import Rubric
    from app.db.session import SessionLocal
    from app.services.documents import parse_document, segments_to_text

    rubric_files = {json.loads(p.read_text(encoding="utf-8"))["rubric_id"]: json.loads(p.read_text(encoding="utf-8"))
                    for p in (ROOT / "data" / "benchmark" / "rubrics").glob("*.json")}
    cases = []
    with SessionLocal() as db:
        for lf in sorted((ROOT / "data" / "benchmark" / "labels").glob("B*.json")):
            lab = json.loads(lf.read_text(encoding="utf-8"))
            rub = db.get(Rubric, lab["rubric_id"])
            if rub is None:
                raise SystemExit(f"rubric {lab['rubric_id']} not in the local database")
            weights = {c.criterion_id: c.weight_normalized for c in rub.criteria}
            text_by_id = {c["criterion_id"]: " ".join(filter(None, [c["name"], c.get("description"), c.get("supported")]))
                          for c in rubric_files[lab["rubric_id"]]["criteria"]}
            cv_path = ROOT / "data" / lab["cv_file"]
            parsed = parse_document(cv_path.name, cv_path.read_bytes())
            cv_text = segments_to_text(parsed.segments)
            crits = [{"id": c["criterion_id"], "expected": c["expected_status"],
                      "cov": coverage(keywords(text_by_id[c["criterion_id"]]), cv_text)} for c in lab["criteria"]]
            cases.append({"case_id": lab["case_id"], "jd": lab["jd"], "weights": weights, "criteria": crits,
                          "expected_score": score({c["id"]: c["expected"] for c in crits}, weights)})
    return cases


def run_baseline(cases: list[dict], t_sup: float, t_part: float) -> dict:
    agree = total = 0
    per_case, diffs = {}, []
    for case in cases:
        st = {c["id"]: status(c["cov"], t_sup, t_part) for c in case["criteria"]}
        a = sum(st[c["id"]] == c["expected"] for c in case["criteria"])
        agree += a
        total += len(case["criteria"])
        s = score(st, case["weights"])
        diffs.append(abs(s - case["expected_score"]))
        per_case[case["case_id"]] = {"agree": a, "n": len(case["criteria"]), "score": s}
    return {"agree": agree, "total": total, "mae": round(sum(diffs) / len(diffs), 1), "per_case": per_case}


def system_results() -> dict:
    out = {}
    for name in SYSTEM_REPORTS:
        rep = json.loads((ROOT / "evals" / "reports" / f"{name}.json").read_text(encoding="utf-8"))
        for c in rep["per_case"]:
            out[c["case_id"]] = {"agree": c["agreement"], "n": c["criteria"], "score": c["predicted_score"],
                                 "expected_score": c["expected_score"]}
    return out


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.1f}".replace(".", ",") + f"% ({a}/{b})"


def num(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def load_workspace(ws: Path) -> list[dict]:
    """Cases of the human-labelled test set (scripts/holdout_eval.py workspace, after `eval`): consensus labels,
    each labeler's full labels, the system statuses; rubric text and weights from the database."""
    import yaml

    from app.db.models import Rubric
    from app.db.session import SessionLocal
    from app.services.documents import parse_document, segments_to_text

    cfg = yaml.safe_load((ws / "cases.yaml").read_text(encoding="utf-8"))
    cons = json.loads((ws / "labels_consensus.json").read_text(encoding="utf-8"))
    who = {c["case_id"]: c.get("labelers") or cfg["labelers"] for c in cfg["cases"]}
    cases = []
    with SessionLocal() as db:
        for case_id, c in cons.items():
            rub = db.get(Rubric, c["rubric_id"])
            weights = {k.criterion_id: k.weight_normalized for k in rub.criteria}
            text_by_id = {k.criterion_id: " ".join(filter(None, [k.name, k.description,
                                                                 (k.level_descriptors or {}).get("supported")]))
                          for k in rub.criteria}
            p = (ws / c["cv"]).resolve()
            cv_text = segments_to_text(parse_document(p.name, p.read_bytes()).segments)
            human = []
            for L in who[case_id]:
                f = ws / "labels" / L / f"{case_id}.json"
                if f.exists():
                    human.append({x["criterion_id"]: x["expected_status"]
                                  for x in json.loads(f.read_text(encoding="utf-8"))["criteria"]})
            cases.append({"case_id": case_id, "jd": c["jd"], "weights": weights,
                          "expected_score": sum(score(h, weights) for h in human) / len(human),
                          "system": c["system"], "system_score": score(c["system"], weights),
                          "criteria": [{"id": cid, "expected": st, "cov": coverage(keywords(text_by_id[cid]), cv_text)}
                                       for cid, st in c["consensus"].items()]})
    return cases


def main_workspace(ws: Path, out_dir: Path) -> None:
    cases = load_workspace(ws)
    grid = [round(x * 0.01, 2) for x in range(1, 96)]
    best = max(((ts, tp) for ts, tp in product(grid, grid) if tp < ts),
               key=lambda t: (run_baseline(cases, *t)["agree"], -run_baseline(cases, *t)["mae"]))
    base = run_baseline(cases, *best)

    def system(sub: list[dict]) -> tuple[int, int, float]:
        a = sum(c["system"].get(k["id"]) == k["expected"] for c in sub for k in c["criteria"])
        n = sum(len(c["criteria"]) for c in sub)
        return a, n, round(sum(abs(c["system_score"] - c["expected_score"]) for c in sub) / len(sub), 1)

    groups = {"Tất cả": cases, "CV do nhóm viết (B)": [c for c in cases if c["case_id"][0] == "B"],
              "CV thật (R, N)": [c for c in cases if c["case_id"][0] in "RN"]}
    lines = [f"# Phương pháp cơ sở: lọc từ khóa – trên bộ kiểm định do người gán nhãn ({datetime.now():%d/%m/%Y})", "",
             f"{len(cases)} ca, mỗi ca 2 người gán nhãn độc lập, không có gợi ý của AI. Độ khớp tính trên các tiêu chí hai "
             "người đồng ý; điểm theo nhãn là trung bình điểm của hai người. Bộ lọc kiểu ATS lấy từ khóa của từng tiêu "
             "chí trong rubric đã khóa và quy tỷ lệ phủ ra trạng thái; điểm tính bằng cùng công thức Python với hệ thống. "
             "Không gọi LLM.", "",
             f"Ngưỡng được **chọn để có lợi nhất cho bộ lọc** (dò lưới trên chính bộ nhãn này): đáp ứng khi phủ ≥ "
             f"{num(best[0] * 100)}% từ khóa, một phần khi ≥ {num(best[1] * 100)}%. Bộ lọc không có trạng thái "
             "“chưa đủ thông tin”.", "",
             "| Nhóm ca | Số ca | Khớp nhãn – lọc từ khóa | Khớp nhãn – RE:CRUIT | Lệch điểm TB – lọc từ khóa | Lệch điểm TB – RE:CRUIT |",
             "|---|---|---|---|---|---|"]
    for name, sub in groups.items():
        if not sub:
            continue
        b = run_baseline(sub, *best)
        sa, sn, smae = system(sub)
        lines.append(f"| {name} | {len(sub)} | {pct(b['agree'], b['total'])} | {pct(sa, sn)} | {num(b['mae'])} | {num(smae)} |")
    lines += ["", "## Các ca bẫy", "", "| Ca | Đặc điểm | Điểm theo nhãn | Lọc từ khóa | RE:CRUIT |", "|---|---|---|---|---|"]
    by_id = {c["case_id"]: c for c in cases}
    for cid, desc in TRAPS.items():
        if cid in by_id:
            c = by_id[cid]
            lines.append(f"| {cid} | {desc} | {num(c['expected_score'])} | {num(base['per_case'][cid]['score'])} | "
                         f"{num(c['system_score'])} |")
    lines += ["", "## Từng ca", "", "| Ca | JD | Khớp (từ khóa) | Khớp (RE:CRUIT) | Điểm nhãn | Điểm từ khóa | Điểm RE:CRUIT |",
              "|---|---|---|---|---|---|---|"]
    for c in cases:
        b = base["per_case"][c["case_id"]]
        sa = sum(c["system"].get(k["id"]) == k["expected"] for k in c["criteria"])
        lines.append(f"| {c['case_id']} | {c['jd']} | {b['agree']}/{b['n']} | {sa}/{b['n']} | {num(c['expected_score'])} | "
                     f"{num(b['score'])} | {num(c['system_score'])} |")
    lines += ["", "Mẫu nhỏ; dùng để so sánh tương đối trên cùng bộ nhãn, không phải độ chính xác tổng quát."]
    out = out_dir / f"keyword_baseline_nhan_nguoi_{datetime.now():%Y%m%d}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:24]))
    print("\nsaved", out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "evals" / "reports"))
    ap.add_argument("--workspace", type=Path,
                    help="thư mục bộ kiểm định do người gán nhãn (scripts/holdout_eval.py, đã chạy eval)")
    args = ap.parse_args()
    if args.workspace:
        main_workspace(args.workspace, Path(args.out))
        return

    cases = load()
    grid = [round(x * 0.01, 2) for x in range(1, 96)]
    best = max(((ts, tp) for ts, tp in product(grid, grid) if tp < ts),
               key=lambda t: (run_baseline(cases, *t)["agree"], -run_baseline(cases, *t)["mae"]))
    base = run_baseline(cases, *best)
    sysr = system_results()
    s_agree = sum(v["agree"] for v in sysr.values())
    s_total = sum(v["n"] for v in sysr.values())
    s_mae = round(sum(abs(v["score"] - v["expected_score"]) for v in sysr.values()) / len(sysr), 1)

    lines = [
        f"# Phương pháp cơ sở: lọc từ khóa – {datetime.now():%d/%m/%Y}", "",
        "Bộ lọc kiểu ATS: lấy từ khóa của từng tiêu chí trong rubric đã khóa (tên, mô tả, mô tả mức “đáp ứng”), "
        "đo tỷ lệ từ khóa xuất hiện trong CV rồi quy ra trạng thái; điểm tính bằng cùng công thức Python với hệ thống. "
        "Không gọi LLM.", "",
        f"Ngưỡng được **chọn để có lợi nhất cho bộ lọc** (dò lưới, tối đa hóa độ khớp với nhãn người): "
        f"đáp ứng khi phủ ≥ {num(best[0] * 100)}% từ khóa, một phần khi ≥ {num(best[1] * 100)}%. "
        "Bộ lọc từ khóa không có trạng thái “chưa đủ thông tin”.", "",
        "## Kết quả trên 21 ca benchmark (cùng nhãn người)", "",
        "| Chỉ số | Lọc từ khóa | RE:CRUIT |", "|---|---|---|",
        f"| Trạng thái khớp nhãn người | {pct(base['agree'], base['total'])} | {pct(s_agree, s_total)} |",
        f"| Chênh lệch điểm tổng trung bình so với điểm suy từ nhãn (thang 100) | {num(base['mae'])} | {num(s_mae)} |",
        "", "## Các ca bẫy", "", "| Ca | Đặc điểm | Điểm theo nhãn | Lọc từ khóa | RE:CRUIT |", "|---|---|---|---|---|",
    ]
    exp = {c["case_id"]: c["expected_score"] for c in cases}
    for cid, desc in TRAPS.items():
        lines.append(f"| {cid} | {desc} | {num(exp[cid])} | {num(base['per_case'][cid]['score'])} | {num(sysr[cid]['score'])} |")
    lines += ["", "## Từng ca", "", "| Ca | JD | Khớp (từ khóa) | Khớp (RE:CRUIT) | Điểm nhãn | Điểm từ khóa | Điểm RE:CRUIT |",
              "|---|---|---|---|---|---|---|"]
    for c in cases:
        b, s = base["per_case"][c["case_id"]], sysr[c["case_id"]]
        lines.append(f"| {c['case_id']} | {c['jd']} | {b['agree']}/{b['n']} | {s['agree']}/{s['n']} | "
                     f"{num(c['expected_score'])} | {num(b['score'])} | {num(s['score'])} |")
    lines += ["", "Mẫu nhỏ (21 ca); dùng để so sánh tương đối với cùng nhãn, không phải độ chính xác tổng quát."]

    out = Path(args.out) / f"keyword_baseline_{datetime.now():%Y%m%d}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:20]))
    print("\nsaved", out)


if __name__ == "__main__":
    main()
