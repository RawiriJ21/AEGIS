"""Study S21: the steadier brake in Europe, Japan and Asia Pacific, 1992 to 2025. One run, see STEADY_BRAKE.md.

The six files were downloaded once with Rawiri's approval. Their fingerprints are fixed here. Rows after December 2025 are dropped before a number in them is read.
python3.13 -B steady_study.py --save FOLDER
python3.13 -B steady_study.py --run
"""
import argparse
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sqlite3
from statistics import fmean
import sys

import core_brakes as cb
import long_history as lh
import snapshots
import steady_brake as sb

OPEN = False                                                 # The one run was made on 27 December 2026 at 4291613, and passed. Never again.
SOURCE = "french-regions-v1"
TITLE = "Average Value Weighted Returns -- Monthly"
NAMES = [f"ME{s} PRIOR{p}" for s in range(1, 6) for p in range(1, 6)]
for place, name in ((0, "SMALL LoPRIOR"), (4, "SMALL HiPRIOR"), (20, "BIG LoPRIOR"), (24, "BIG HiPRIOR")):
    NAMES[place] = name
CORE = "BIG HiPRIOR"                                         # Among the largest fifth of shares, the fifth with the strongest past year.
FIRST, CORE_FIRST, START = (1990, 7), (1990, 11), (1991, 1)  # 1991 only prepares the averages. 1992 is the first scored year.
FILES = {
    "Europe": ("Europe", "7a22050866af6dc264ec05cf0a6ea22aa4d13a7de774d8f2d3cbc7960386dc5a", "a8615ddb136af22e47608f1f01249cc369878b2d6f3556427fa63e05d6ca782f"),
    "Japan": ("Japan", "abbf9d49c8097be4d7f2b49ade139a35d1c20a73d39f7462404945c260d55fdc", "b1e51fe866d4bd8ef0627247299ee13926ed7a6025f08c5570a7cba7d5bcafc7"),
    "Asia Pacific without Japan": ("Asia_Pacific_ex_Japan", "16c0f16fb069fe97a4d4cb4d704425c7b500aa891984147814b8b997c10b76ff", "82ca45aa38a741300d34ef4692e774c0f52f9623979219b6ee65b6a0f72d143a"),
}


def collect(folder, now):
    """The columns this study needs, up to December 2025, from the six fixed files."""
    regions, files = {}, []
    for region, (stem, *prints) in FILES.items():
        parts = []
        for ending, wanted in zip(("25_Portfolios_ME_Prior_12_2_CSV.zip", "3_Factors_CSV.zip"), prints, strict=True):
            raw = (Path(folder)/f"{stem}_{ending}").read_bytes()
            if hashlib.sha256(raw).hexdigest() != wanted:
                raise ValueError(f"{stem}_{ending} is not the approved file")
            text, written = lh.member(raw)
            files.append(dict(name=f"{stem}_{ending}", bytes=len(raw), written=written, sha256=wanted))
            parts.append(text)
        top, factors = lh.table(parts[0], NAMES, CORE_FIRST, TITLE), lh.table(parts[1], lh.FACTORS, FIRST)
        regions[region] = [[*m, top[m][CORE] if m in top else None, f["Mkt-RF"], f["RF"]] for m, f in factors.items()]
    return dict(schema=1, source=SOURCE, fetched=now.isoformat(), files=files, regions=regions)


def history(record):
    """[(portfolio, cash, market)] in the order of the regions. Every value is checked."""
    if tuple(record["regions"]) != sb.REGIONS:
        raise ValueError("Unexpected regions")
    out = []
    for rows in record["regions"].values():
        if [tuple(r[:2]) for r in rows] != lh.months(FIRST, lh.END) or any((r[2] is None) != (tuple(r[:2]) < CORE_FIRST) for r in rows):
            raise ValueError("Unexpected saved months")
        used = [r for r in rows if tuple(r[:2]) >= START]
        out.append(([lh.growth(r[2]) for r in used], [lh.growth(r[4]) for r in used], [lh.growth(r[3], r[4]) for r in rows]))
    return out


def private(root, create=False):
    folder = root/"french-regions-v1"
    for d in (root, folder):
        if create:
            d.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not d.is_dir():
            raise ValueError("Missing data. Use --save first.")
        if d.is_symlink() or d.stat().st_uid != os.getuid() or d.stat().st_mode & 0o077:
            raise ValueError("Expected an owner-only study directory")
    return folder


def save(folder, root, now):
    """Pin one usable copy. It is never replaced, and no return is printed."""
    record = collect(folder, now)
    history(record)
    place = private(root, True)
    snapshots.unique_id(SOURCE, place, initialize=True)
    return snapshots.save_once(record, place) is not None


def load(root):
    place = private(root)
    number = snapshots.unique_id(SOURCE, place)
    if number is None:
        raise ValueError("Missing data. Use --save first.")
    return snapshots.load(SOURCE, number, place)[1]


def show(x, title):
    print(f"\n{title} · in momentum {x['held']*100:.0f}% on average")
    for name, k in (("Without a brake", "full"), ("With the brake", "mine"), ("Always holding less", "less")):
        print(f"  {name:21}{x['profit'][k]*100:+7.2f}% a year above cash · worst fall {x['worst'][k]*100:5.1f}% · {x['big'][k]} years below -10%")
    m, low, high = x["score"]
    print(f"  Against holding less: gain {x['given']*100:+.2f}, big losses {x['saved']*100:+.2f}, together {m*100:+.2f} points a year · 95% {low*100:+.2f} to {high*100:+.2f}")


def sides(regions):
    """(losses avoided, profits missed) against no brake, points a year, over all regions and years."""
    gaps = [a-b for r in regions for y in [sb.region(*r, sb.COSTS)["years"]] for a, b in zip(y["mine"], y["full"])]
    return fmean(max(0, g) for g in gaps), fmean(max(0, -g) for g in gaps)


def study(record):
    """Doubled costs over all three regions decide. Everything after the verdict is description."""
    regions = history(record)
    x = sb.judge(regions)
    print(f"AEGIS · a steadier brake · S21 · {', '.join(sb.REGIONS)} · 1992 to 2025")
    show(x, f"Costs {sb.COSTS}×, average of the regions")
    avoided, missed = sides(regions)
    print(f"  Against no brake: losses avoided {avoided*100:.2f}, profits missed {missed*100:.2f} points a year\n")
    for k, text in dict(better="Better than holding less, whole range above zero", saves="Smaller big losses than holding less", keeps=f"Keeps at least {cb.KEEP:.0%} of the profit", falls=f"Worst fall at most {cb.FALL:.0%} of the one without a brake", rarer="Not more years below -10% than without a brake").items():
        print(f"{'PASS' if x['marks'][k] else 'FAIL'} · {text}")
    print(f"\nThe steadier brake · {'PASS' if x['passed'] else 'FAIL'}\n\nDescription only, without a verdict")
    for name, r in zip(sb.REGIONS, regions, strict=True):
        show(sb.judge([r]), name)
    for costs in (1, 10):
        show(sb.judge(regions, costs), f"Costs {costs}×, average of the regions")
    show(sb.judge(regions, rule=cb.trend), "The brake of S20, for comparison")
    return x


def main(argv=None, root=snapshots.ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--save", metavar="FOLDER", help="Pin the six downloaded files once. Prints no returns")
    group.add_argument("--run", action="store_true", help="The recorded study")
    args = parser.parse_args(argv)
    if not OPEN:
        print("Locked. The study ran once, see STEADY_BRAKE.md. Nothing was opened.", file=sys.stderr)
        return 1
    try:
        if args.save:
            print("Saved up to December 2025. No return was printed." if save(args.save, root, now or datetime.now(timezone.utc)) else "Already saved. Nothing was replaced.")
        else:
            study(load(root))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print("Study unavailable.", ascii(str(exc)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
