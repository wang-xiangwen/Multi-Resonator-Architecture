"""Reproduce the finite-width movement and completion-time bounds in Table II."""

import argparse
import csv
from fractions import Fraction
import heapq
from math import isqrt
from pathlib import Path
import sys

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
from dual_tree import build, color, colored_widths, one_way
from native import validate


WIDTHS = (32, 64, 256, 1024)
PROFILE = (1, 3, 2, 2)  # ACT, CZ, IN, RETURN in half-units
TIME_PRICE = Fraction(1, 3)
COLUMNS = ("width", "ideal_lower", "appendix_j_upper", "appendix_l_upper",
           "two_mode_four_move_cost", "premium_upper")
EXPECTED = CODE.parent / "finite-width-summary.csv"


def binary_tree_upper(width):
    """Minimize the Appendix J calendar bound over feasible odd tree sizes."""
    act, cz, entry, ret = (Fraction(value, 2) for value in PROFILE)
    level_time = 8 * act + 4 * cz + 2 * entry + ret
    fixed_time = 7 * act + entry + ret + 2 * cz
    costs = []
    for size in range(3, width // 2 + 1, 2):
        parity = [1, 1, 0]
        for node in range(1, (size - 1) // 2):
            parity.extend([1 - parity[node]] * 2)
        chunks = [2 + bit for bit in parity]
        if sum(chunks) > width:
            continue
        unused = width - sum(chunks)
        heapq.heapify(chunks)
        for _ in range(unused // 2):
            heapq.heapreplace(chunks, chunks[0] + 2)
        height = size.bit_length() - 1
        duration = level_time * height + fixed_time + cz * max(chunks)
        costs.append(4 * size + TIME_PRICE * duration)
    return min(costs)


def ordered_tree_upper(width):
    """Build and validate a native Appendix L calendar for every feasible size."""
    act, cz, entry, ret = PROFILE
    costs = []
    for size in range(2, width // 2 + 1):
        children, depths = one_way(size, act, cz, entry)
        _, charges = color(children)
        unused = width - sum(2 + (charge & 1) for charge in charges)
        if unused < 0 or unused % 2:
            continue

        largest_chunk = max(colored_widths(width, charges))
        local_window = cz * largest_chunk + 2 * cz + 5 * act
        half_duration = 2 * act + entry + ret + 2 * max(depths) + local_window
        calendar = build(width, size, PROFILE)
        result = validate(calendar)
        measured_time = Fraction(result["D"])
        readout_ends = {r["raw"]: r["end_half"] for r in calendar["records"] if "raw" in r}
        if (result["m"] != 4 * size or measured_time != Fraction(half_duration, 2)
                or calendar["D_half"] != half_duration
                or readout_ends != {0: half_duration, 1: half_duration}
                or len(calendar["modes"]) != 2 * size or len(calendar["helpers"]) != 2 * size):
            raise ValueError(f"Native costs disagree at width {width}, tree size {size}")
        costs.append(result["m"] + TIME_PRICE * measured_time)
    return min(costs), len(costs)


def table_rows():
    rows = []
    calendars = 0
    for width in WIDTHS:
        # Round the ideal bound in Eq. (IV.2) upward on the 1/6 cost grid.
        radicand = 288 * width
        floor = isqrt(radicand)
        ceiling = floor + int(floor * floor != radicand)
        ideal_lower = Fraction(min(12 * width, 4 + ceiling), 6)
        binary_upper = binary_tree_upper(width)
        ordered_upper, count = ordered_tree_upper(width)
        calendars += count
        act, cz, entry, ret = (Fraction(value, 2) for value in PROFILE)
        four_move = 4 + TIME_PRICE * (entry + ret + cz * width + 4 * act)
        premium = min(binary_upper, ordered_upper, four_move) - ideal_lower
        rows.append(dict(zip(COLUMNS, map(str, (width, ideal_lower, binary_upper,
                                               ordered_upper, four_move, premium)), strict=True)))
    return rows, calendars


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write the verified table to a new CSV")
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("--output must name a new file")
    rows, calendars = table_rows()
    with EXPECTED.open(encoding="utf-8", newline="") as stream:
        if rows != list(csv.DictReader(stream)):
            raise ValueError("Computed costs differ from the Table II CSV")
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(f"Verified {len(rows)} rows and {calendars} native ordered-tree calendars.")


if __name__ == "__main__":
    main()
