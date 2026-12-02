"""Recompute the comparisons in the discussion from the paired benchmark."""
import argparse
import csv
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
from zipfile import ZipFile

from solve_fixed import (
    DATA, HERE, INDEX_SHA256, Restrictions, archive_input, checked_metrics,
    read_pinned, selected_rows,
)

def class_at_size(row, size):
    a1, choice, concurrent, both = (
        Fraction(row[f"C{rule}_{size}"]) for rule in ("00", "10", "01", "11")
    )
    assert a1 >= choice >= both and a1 >= concurrent >= both
    if a1 == both:
        return "baseline"
    # In these data, a lower full-model cost is never reached under serialization.
    assert choice > both
    if concurrent == both:
        return "concurrency"
    return "both"


def check_discussion(paired_csv, size_csv):
    with paired_csv.open(encoding="utf-8-sig", newline="") as stream:
        paired = {(r["circuit"], r["topology"]): r for r in csv.DictReader(stream)}
    with size_csv.open(encoding="utf-8-sig", newline="") as stream:
        sizes = list(csv.DictReader(stream))
    keys = {(r["case"], r["top"]) for r in sizes}
    assert len(sizes) == len(paired) == 32 and keys == paired.keys()
    groups = {n: Counter() for n in (36, 18)}
    for row in sizes:
        main_row = paired[row["case"], row["top"]]
        for rule in ("00", "10", "01", "11"):
            assert Fraction(row[f"C{rule}_36"]) == Fraction(main_row[f"C{rule}_cost"])
        for n in groups:
            groups[n][class_at_size(row, n)] += 1
    assert groups[36] == {"baseline": 8, "concurrency": 21, "both": 3}
    assert groups[18] == {"baseline": 9, "concurrency": 19, "both": 4}
    motion = Counter()
    preliminary_ties = 0
    index = read_pinned(DATA / "archive-index.json", INDEX_SHA256)["jobs"]
    with ZipFile(DATA / "receipts.zip") as archive:
        for source in selected_rows():
            row = paired[source["short"], source["topology"]]
            optimum = Fraction(row["C11_cost"])
            if optimum == Fraction(row["C00_cost"]):
                continue
            assert int(row["C11_depth"]) < int(row["C00_depth"])
            delta = int(row["C11_moves"]) - int(row["C00_moves"])
            motion[(delta > 0) - (delta < 0)] += 1
            context, fixed, _, witness = archive_input(source, archive, index)
            m, d = checked_metrics(context, witness, Restrictions(False, False, fixed))
            cost = m + Fraction(row["weight"]) * d
            assert cost >= optimum
            preliminary_ties += cost == optimum
    assert motion == {0: 19, -1: 2, 1: 3} and preliminary_ties == 12
    return {
        "freedoms_to_reach_optimum": groups,
        "move_change_on_improved_36_qubit_inputs": {
            "fewer": motion[-1], "same": motion[0], "more": motion[1],
        },
        "preliminary_matches_optimum_on_improved_36_qubit_inputs": preliminary_ties,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paired", type=Path, default=HERE / "results/paired-results.csv")
    parser.add_argument(
        "--sizes", type=Path, default=HERE.parent / "18-vs-36/results/paired-18-vs-36.csv",
    )
    args = parser.parse_args()
    print(json.dumps(check_discussion(args.paired, args.sizes), indent=2))


if __name__ == "__main__":
    main()
