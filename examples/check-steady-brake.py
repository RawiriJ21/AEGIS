"""Study S21 a second time, with the calculation written from STEADY_BRAKE.md in test_steady_brake.py. Two pots of money, 40 digits.

It compares numbers with the study and tries nothing else. PYTHONPATH=. python3.13 -B examples/check-steady-brake.py
"""
from decimal import Decimal as D
import sys


def compare(regions, costs=2):
    import steady_brake as sb
    from test_steady_brake import second
    x, y = sb.judge(regions, costs), second(regions, D("0.0005")*costs)
    n, mean = len(y["each"]), y["score"]
    half = D("2.0345153")*(sum((v-mean)**2 for v in y["each"])/(n-1)/n).sqrt()          # Student t, 33 degrees of freedom.
    marks = dict(better=mean > half, saves=y["saved"] > 0, keeps=y["profit"]["mine"] >= D("0.75")*y["profit"]["full"] > 0, falls=y["worst"]["mine"] <= D("0.75")*y["worst"]["full"], rarer=y["big"]["mine"] <= y["big"]["full"])
    pairs = [(k, x[k], y[k]) for k in ("held", "saved", "given")]+list(zip(("score", "low", "high"), x["score"], (mean, mean-half, mean+half)))
    pairs += [(f"{what} {k}", x[what][k], y[what][k]) for what in ("profit", "worst", "big") for k in ("full", "mine", "less")]
    return [(k, a, float(b)) for k, a, b in pairs if abs(a-float(b)) > 1e-6]+[(k, a, marks[k]) for k, a in x["marks"].items() if a != marks[k]]


def main():
    import snapshots
    import steady_study as st
    if not st.OPEN:
        print("Locked. No file was opened.", file=sys.stderr)
        return 1
    regions = st.history(st.load(snapshots.ROOT))
    wrong = [w for costs in (1, 2, 10) for w in compare(regions, costs)]
    print("The second calculation agrees at all three costs, every number and every mark." if not wrong else f"DIFFERENT: {wrong}")
    return int(bool(wrong))


if __name__ == "__main__":
    sys.exit(main())
