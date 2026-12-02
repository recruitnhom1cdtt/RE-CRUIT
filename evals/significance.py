"""Statistical tests for the human-labelled evaluation (42 cases, 355 criterion pairs both labellers agree on).

- Wilson 95% intervals for agreement of RE:CRUIT and of the keyword baseline with the consensus labels.
- Exact McNemar test (two-sided binomial on the discordant pairs): both methods are scored on the SAME pairs.
- Cohen's kappa of the system vs the consensus labels (comparable to the 0.68 between the two labellers).
- Wilcoxon signed-rank test (normal approximation, tie-corrected) on the per-case absolute score error
  |method score - label score|, RE:CRUIT vs keyword baseline.
No scipy needed. Aggregates only; no CV text is printed.

Usage: python evals/significance.py --workspace "data/Dữ liệu mới bổ sung/kiem_dinh_v2"
"""

import argparse
import math
import sys
from collections import Counter
from datetime import datetime
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evals"))

import keyword_baseline as kb  # noqa: E402


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact p-value: under H0 the b+c discordant pairs split 50/50."""
    n, k = b + c, min(b, c)
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return (po - pe) / (1 - pe)


def wilcoxon(x: list[float], y: list[float]) -> tuple[float, float, int]:
    """Signed-rank test on x - y (zero differences dropped). Returns (W+, two-sided p, n used)."""
    d = [a - b for a, b in zip(x, y) if abs(a - b) > 1e-9]
    n = len(d)
    order = sorted(range(n), key=lambda i: abs(d[i]))
    ranks = [0.0] * n
    i, ties = 0, []
    while i < n:
        j = i
        while j + 1 < n and abs(abs(d[order[j + 1]]) - abs(d[order[i]])) < 1e-9:
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = r
        ties.append(j - i + 1)
        i = j + 1
    w_plus = sum(r for r, v in zip(ranks, d) if v > 0)
    mean = n * (n + 1) / 4
    var = n * (n + 1) * (2 * n + 1) / 24 - sum(t ** 3 - t for t in ties) / 48
    z = (w_plus - mean) / math.sqrt(var)
    p = math.erfc(abs(z) / math.sqrt(2))
    return w_plus, p, n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", type=Path, required=True)
    args = ap.parse_args()
    cases = kb.load_workspace(args.workspace)
    grid = [round(x * 0.01, 2) for x in range(1, 96)]
    best = max(((ts, tp) for ts, tp in product(grid, grid) if tp < ts),
               key=lambda t: (kb.run_baseline(cases, *t)["agree"], -kb.run_baseline(cases, *t)["mae"]))

    truth, sysv, basev = [], [], []
    err_sys, err_base = [], []
    for c in cases:
        base_st = {k["id"]: kb.status(k["cov"], *best) for k in c["criteria"]}
        for k in c["criteria"]:
            truth.append(k["expected"])
            sysv.append(c["system"].get(k["id"], "missing"))
            basev.append(base_st[k["id"]])
        err_sys.append(abs(c["system_score"] - c["expected_score"]))
        err_base.append(abs(kb.score(base_st, c["weights"]) - c["expected_score"]))

    n = len(truth)
    s_ok = [s == t for s, t in zip(sysv, truth)]
    b_ok = [s == t for s, t in zip(basev, truth)]
    ks, kb_ = sum(s_ok), sum(b_ok)
    b = sum(x and not y for x, y in zip(s_ok, b_ok))  # system right, baseline wrong
    c = sum(y and not x for x, y in zip(s_ok, b_ok))  # baseline right, system wrong
    p_mc = mcnemar_exact(b, c)
    w, p_w, n_w = wilcoxon(err_sys, err_base)

    def ci(k):
        lo, hi = wilson(k, n)
        return f"{100 * k / n:.1f}% ({k}/{n}; KTC 95%: {100 * lo:.1f}–{100 * hi:.1f}%)"

    lines = [f"# Kiểm định thống kê trên bộ nhãn người – {datetime.now():%d/%m/%Y}", "",
             f"{len(cases)} ca, {n} cặp ca–tiêu chí mà hai người gán nhãn cùng đồng ý. Ngưỡng bộ lọc từ khóa dò để có lợi "
             f"nhất cho chính nó: {best}.", "",
             "| Chỉ số | Kết quả |", "|---|---|",
             f"| Đồng thuận – RE:CRUIT | {ci(ks)} |",
             f"| Đồng thuận – lọc từ khóa | {ci(kb_)} |",
             f"| McNemar chính xác (RE:CRUIT đúng/lọc từ khóa sai = {b}; ngược lại = {c}) | p = {p_mc:.2e} |",
             f"| Kappa RE:CRUIT so với nhãn đồng thuận | {kappa(sysv, truth):.2f} |",
             f"| Kappa lọc từ khóa so với nhãn đồng thuận | {kappa(basev, truth):.2f} |",
             f"| Sai số điểm tuyệt đối TB (42 ca) – RE:CRUIT / lọc từ khóa | {sum(err_sys) / len(err_sys):.1f} / {sum(err_base) / len(err_base):.1f} |",
             f"| Wilcoxon dấu-hạng trên sai số điểm từng ca (n = {n_w}) | W+ = {w:.1f}, p = {p_w:.2e} |", ""]
    out = ROOT / "evals" / "reports" / f"significance_{datetime.now():%Y%m%d}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print("->", out)


if __name__ == "__main__":
    main()
