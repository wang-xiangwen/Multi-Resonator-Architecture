"""Rebuild native witnesses and cross-check FM1 by Pauli frames and signed Choi states."""

import argparse
from collections import Counter
import csv
from fractions import Fraction
import hashlib
from itertools import product
import json
from pathlib import Path
import platform
import sys

import numpy
import stim


HERE = Path(__file__).resolve().parent
EXT = HERE.parent
REPRO = EXT.parent
P1 = REPRO.parents[1]
sys.path[:0] = [str(HERE), str(EXT)]
import calendar_word
from choi import ChoiCheck
import flag3
import frame2
import paper_checks


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Contract:
    def __init__(self, n):
        self.DATA = [f"{block}{i}" for block in "AB" for i in range(1, n + 1)]
        a = (1 << n) - 1
        b = a << n
        self.local_vecs = [(a, 0), (0, a), (b, 0), (0, b)]
        self.group = self.local_vecs + [(0, 3 | (3 << n))]

    def group_spectrum(self):
        weights = {}
        for word in product((0, 1), repeat=5):
            x = z = 0
            for (gx, gz), used in zip(self.group, word):
                if used:
                    x ^= gx
                    z ^= gz
            weights["".join(map(str, word))] = (x | z).bit_count()
        return weights


def check_case(name, calendar, dest, primitives, *, reference=None):
    native = primitives["native"].validate(calendar)
    n = sum(c["role"] == "data" for c in calendar["carriers"]) // 2
    assert native["legal"] and len(calendar["modes"]) == 1
    assert len(native["episodes"]) == 5 and len(calendar["raws"]) == 5
    assert (native["m"], native["q"], native["D"]) == (10, 4*n+4, 6*n+17)
    contract = Contract(n)
    dec = [calendar["decoding"][key] for key in calendar_word.LABELS]
    bindings = [(spec["raws"], spec["xor"]) for spec in dec]
    tester = ChoiCheck(calendar)
    branches = tester.physical_branches()
    dump(dest / f"{name}.branches32.json", branches)
    nominal = {ell: branches["0000" + str(ell)]["raw"] for ell in (0, 1)}
    records = {r["id"]: r for r in calendar["records"]}
    frame_faults = primitives["faults"].enumerate_fm1(calendar)
    def key(rid, terms):
        return (rid, "RAWFLIP" if terms is None else "PAULI", tuple(sorted((terms or {}).items())))
    alternative_keys = {key(rid, terms) for rid, terms in tester.faults()}
    assert len(frame_faults) == len(alternative_keys)
    counts, types, rows = Counter(), Counter(), []
    failures = {}
    for f in frame_faults:
        rid = f["record"]
        r = records[rid]
        err = None if f["type"] == "RAWFLIP" else f["paulis"]
        alternative_keys.remove(key(rid, err))
        result = frame2.classify_block(calendar, bindings, f, contract)
        cls = result["class"]
        independent = tester.encoded_fault((rid, err), nominal)
        assert independent == (cls, tuple(result["raw_flips"])), (name, f, result, independent)
        counts[cls] += 1
        types["RAWFLIP" if err is None else r["kind"]] += 1
        row = {
            "record": rid, "kind": r["kind"], "end": r["end"], "type": f["type"],
            "pauli": ";".join(f"{c}={p}" for c, p in sorted((err or {}).items())),
            "raw_flips": "|".join(result["raw_flips"]), "decoded_flips": result["decoded_flips"],
            "residual": result["residual"], "class": cls,
            "alpha_0": result["alpha_0"], "alpha_1": result["alpha_1"],
        }
        rows.append(row)
        if cls in ("LOGICAL", "PARITY"):
            failure_kind = "single_raw_parity" if err is None and cls == "PARITY" else cls
            if (failure_kind not in failures
                    or Fraction(r["end"]) < Fraction(failures[failure_kind]["end"])):
                failures[failure_kind] = row
    assert not alternative_keys
    if reference:
        fields = dict(record="record", type="type", pauli="pauli", raw_flips="raw_flips",
                      decoded_flips="decoded_flips_xA_zA_xB_zB_l", **{"class": "class"},
                      alpha_0="alpha_0", alpha_1="alpha_1")
        with reference.open(encoding="utf-8", newline="") as stream:
            baseline = Counter(tuple(r[v] for v in fields.values()) for r in csv.DictReader(stream))
        assert Counter(tuple(r[k] for k in fields) for r in rows) == baseline
    with (dest / f"{name}.fm1.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return {
        "width_per_block": n, "visits": native["episodes"], "q": native["q"], "m": native["m"],
        "D": str(native["D"]), "C": str(native["m"] + native["D"]/3), "records": native["records"],
        "ideal_choi_branches": len(branches), "ideal_weight_each": "1/32",
        "fm1": len(rows), "by_location": dict(types),
        "classes": {k: counts[k] for k in ("RAW", "RESIDUAL", "HARMLESS", "PARITY", "LOGICAL")},
        "choi_both_labels_checked_per_fault": True, "frame_vs_choi_disagreements": 0,
        "first_harmful_by_kind": failures, "group_weights_by_xA_zA_xB_zB_l": contract.group_spectrum(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="fresh directory for the results")
    parser.add_argument("--extra-width", type=int, action="append", default=[], metavar="N",
                        help="also generate and check this even block width (may be repeated)")
    args = parser.parse_args()
    if any(n < 4 or n % 2 for n in args.extra_width):
        parser.error("each extra width must be even and at least four")
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    args.output.mkdir(parents=True, exist_ok=False)
    primitives = flag3.load_p1(REPRO / "inputs/r1_replay/src")
    s20 = EXT / "calendars/S20_SPEC_REUSED_L_POINTER.json"
    s20_rows = s20.with_suffix(".faults.csv")
    fixtures = [s20, HERE / "fixtures/B20_SPEC_BASELINE.json", HERE / "fixtures/C1_SINGLE_RAW_PARITY.json"]
    inputs = [*fixtures, s20_rows, EXT / "frame2.py", EXT / "flag3.py",
              *(REPRO / "inputs/r1_replay/src" / f for f in flag3.P1_SRC_PINS),
              *(HERE / f for f in ("replay.py", "choi.py", "calendar_word.py", "paper_checks.py", "order_benchmark.py"))]
    if (P1 / "manuscript").is_dir():
        inputs.extend(P1 / "manuscript" / part for part in (
            "sections/block_parity.tex", "appendices/app_block_parity.tex", "appendices/app_span.tex",
            "appendices/app_contract.tex", "sections/model.tex", "appendices/table_visit_orders_rows.tex"))
    sources = {p.relative_to(P1).as_posix(): sha(p) for p in inputs}
    dump(args.output / "source_lock.json", sources)
    cases = {}
    for path in fixtures:
        cases[path.stem] = check_case(path.stem, json.loads(path.read_bytes()), args.output, primitives,
                                      reference=s20_rows if path == s20 else None)
    variants = [(n, False) for n in dict.fromkeys([4, 6, 8, *args.extra_width])]
    variants.append((6, True))
    schedules = {}
    for n, append in variants:
        cal = calendar_word.build(n, append)
        path = args.output / (cal["variant"] + ".json")
        dump(path, cal)
        calendar = json.loads(path.read_bytes())
        cases[path.stem] = check_case(path.stem, calendar, args.output, primitives)
        schedules[path.stem] = paper_checks.check_schedule(calendar, cases[path.stem], append)
    expected = {
        s20.stem: (301, 72, 37, 0, 0), "B20_SPEC_BASELINE": (279, 88, 40, 0, 6),
        "C1_SINGLE_RAW_PARITY": (252, 100, 40, 13, 8), "S20": (301, 72, 37, 0, 0),
        "S28": (409, 108, 37, 0, 0), "S36": (517, 144, 37, 0, 0),
        "S28_append_control": (401, 108, 37, 0, 8),
    }
    for name, counts in expected.items():
        assert tuple(cases[name]["classes"].values()) == counts, name
    assert "single_raw_parity" in cases["C1_SINGLE_RAW_PARITY"]["first_harmful_by_kind"]
    # At 68 data sites, substituting low X bits for Z bits 64..67 must be distinguishable.
    group = Contract(34).group
    _, zb = group[3]
    assert frame2.in_group((0, zb), group)
    assert not frame2.in_group((zb >> 64, zb & ((1 << 64) - 1)), group)
    dump(args.output / "paper_checks.json", {
        "schedules": schedules, "width_34_group_membership_regression": True,
        "figure_2": {name: paper_checks.figure_fault(args.output, name)
                     for name in ("S28_append_control", "S28")},
    })
    report = {"python": platform.python_version(), "numpy": numpy.__version__, "stim": stim.__version__,
              "cases": cases, "pass": True}
    dump(args.output / "verification.json", report)
    for k, v in cases.items():
        print(k, v["q"], v["D"], v["fm1"], v["classes"])


if __name__ == "__main__":
    main()
