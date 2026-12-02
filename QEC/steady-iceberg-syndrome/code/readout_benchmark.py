"""Reproduce the six-data, two-resonator readout comparison in Table XI."""

import argparse
import csv
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys

CODE = Path(__file__).resolve().parent
PROJECT = CODE.parent
sys.path.insert(0, str(CODE))
from echo_calendar import replay


TABLE_FIELDS = ("readout_ns", "ideal_ns", "lower_ns", "upper_ns")


def format_ns(value):
    return format(Decimal(value.numerator) / Decimal(value.denominator), ".3f")


def manuscript_rows():
    source = (PROJECT / "tex/dual_six.tex").read_text(encoding="utf-8")
    label = r"\label{tab:six-readout}"
    if source.count(label) != 1:
        raise ValueError("Expected one six-data readout table")
    body = source.split(label)[1].split(r"\end{tabular}", 1)[0]
    pattern = r"^\s*([\d.]+)\s*&\s*([\d.]+)\s*&\s*([\d.]+)\s*&\s*([\d.]+)\s*\\\\\s*$"
    return [list(map(Fraction, row)) for row in re.findall(pattern, body, re.MULTILINE)]


def compare():
    if not __debug__:
        raise RuntimeError("Run the benchmark with assertions enabled")
    expected = json.loads((CODE / "reference.json").read_bytes())
    move, cz, gate = map(Fraction, ("89.33", "90.67", "40"))
    extra = min(4 * gate, move + gate)
    threshold = 6 * cz + extra
    printed = []
    csv_rows = []
    rows = []
    for reference in expected["rows"]:
        readout = Fraction(reference["readout_ns"])
        actual = replay(move, cz, gate, readout)
        ideal = 2 * move + 6 * cz + readout
        # Lower bound (G.2) with the fixed gate durations of Table XI.
        lower = 2 * move + 7 * cz + readout + min(extra, max(Fraction(0), readout - 6 * cz)) / 2
        upper = Fraction(actual["mean"])
        status = "exact" if readout >= threshold else "bounded"
        values = [readout, ideal, lower, upper]
        if values != [Fraction(reference[key]) for key in TABLE_FIELDS]:
            raise ValueError(f"Timing mismatch at {readout} ns")
        if status != reference["status"] or (upper == lower) != (status == "exact"):
            raise ValueError(f"Bound classification mismatch at {readout} ns")
        if (actual["choi"] != expected["choi"] or actual["startup"] != expected["startup"]
                or [fault["classes"] for fault in actual["fm1"]] != expected["fm1_by_slot"]):
            raise ValueError(f"Branch or actual-deadline mismatch at {readout} ns")
        if reference["printed"]:
            printed.append(values)
            csv_rows.append({**{key: reference[key] for key in TABLE_FIELDS}, "status": status})
        row = dict(readout_ns=reference["readout_ns"], ideal_ns=format_ns(ideal),
                   safe_lower_ns=format_ns(lower), dated_safe_upper_ns=format_ns(upper),
                   status=status, superperiod_ns=format_ns(Fraction(actual["superperiod"])),
                   fm1=actual["fm1"], startup=actual["startup"], choi=actual["choi"])
        if readout == 800:
            calendar = actual["device_calendar"]
            serialized = json.dumps(calendar, sort_keys=True, separators=(",", ":")).encode()
            if hashlib.sha256(serialized).hexdigest() != expected["device_calendar_sha256"]:
                raise ValueError("The 800 ns calendar differs from the verified witness")
            row["device_calendar"] = calendar
        rows.append(row)

    if printed != manuscript_rows():
        raise ValueError("Computed values differ from Table XI in the LaTeX source")
    with (PROJECT / "six-data-readout-summary.csv").open(newline="", encoding="utf-8") as file:
        if csv_rows != list(csv.DictReader(file)):
            raise ValueError("Computed values differ from the Table XI CSV")
    return dict(status="PASS_SIX_DATA_READOUT", data_qubits=6, modes=2, helpers=2,
                prices_ns={"MOVE": "89.33", "CZ": "90.67", "unitary": "40"},
                sufficient_threshold_ns=format_ns(threshold), rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="write the verified replay to a new JSON file")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("--output must name a new file")
    result = compare()
    with args.output.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    print(f"Verified {len(result['rows'])} readout durations and the four rows of Table XI.")


if __name__ == "__main__":
    main()
