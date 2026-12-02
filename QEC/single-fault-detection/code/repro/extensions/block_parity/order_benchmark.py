"""Replay the 16 choices of contact order for visits 2 through 5 at width six."""

import argparse
from collections import Counter
from copy import deepcopy
import csv
from itertools import product
import json
from math import comb
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replay import REPRO, calendar_word, check_case, dump, flag3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for calendars, branches and faults")
    out = parser.parse_args().output
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    out.mkdir(parents=True, exist_ok=False)
    primitives = flag3.load_p1(REPRO / "inputs/r1_replay/src")
    endpoints = []
    orders = []
    for name in ("S28", "S28_append_control"):
        calendar = json.loads((HERE / "results" / (name + ".json")).read_bytes())
        endpoints.append(calendar)
        # Native validation annotates records with parsed dates. Preserve the released JSON for endpoint equality.
        visits = primitives["native"].validate(deepcopy(calendar))["episodes"]
        orders.append([[site for _, site, _ in visit["contacts"]] for visit in visits])
    assert orders[0][0] == orders[1][0]
    assert all(orders[0][v] != orders[1][v] for v in range(1, 5))
    assert endpoints[0]["decoding"] == endpoints[1]["decoding"]

    cases = []
    for trailing in product((0, 1), repeat=4):
        chosen = [orders[0][0]] + [orders[bit][v] for v, bit in enumerate(trailing, 1)]
        case = "order_" + "".join(map(str, trailing))
        appended = [v for v, bit in enumerate(trailing, 2) if bit]
        calendar = calendar_word.build_from_orders(6, chosen, case)
        if len(appended) in (0, 4):
            endpoint = endpoints[trailing[0]]
            assert calendar == {**endpoint, "variant": case}
        assert calendar["decoding"] == endpoints[0]["decoding"]
        dump(out / (case + ".json"), calendar)
        result = check_case(case, calendar, out, primitives)
        assert [[site for _, site, _ in v["contacts"]] for v in result["visits"]] == chosen
        assert (result["q"], result["m"], result["D"], result["fm1"],
                result["ideal_choi_branches"]) == (28, 10, "53", 554, 32)
        visit_of_contact = {rid: v for v, visit in enumerate(result["visits"], 1)
                            for rid, _, _ in visit["contacts"]}
        with (out / (case + ".fm1.csv")).open(encoding="utf-8", newline="") as stream:
            logical = [row for row in csv.DictReader(stream) if row["class"] == "LOGICAL"]
        by_visit = Counter(visit_of_contact[row["record"]] for row in logical)
        assert by_visit == {v: 2 for v in appended}, (case, by_visit)
        assert result["classes"]["LOGICAL"] == len(logical) and result["classes"]["PARITY"] == 0
        cases.append({"case": case, "appended_visits": appended,
                      "CZ": result["q"], "MOVE": result["m"], "D": result["D"],
                      "physical_branches": result["ideal_choi_branches"], "fm1": result["fm1"],
                      "classes": result["classes"],
                      "logical_by_visit": {f"v{v}": count for v, count in sorted(by_visit.items())},
                      "frame_vs_choi_disagreements": result["frame_vs_choi_disagreements"]})

    table = []
    for k in range(5):
        group = [case for case in cases if len(case["appended_visits"]) == k]
        assert len(group) == comb(4, k)
        counts = {case["classes"]["LOGICAL"] for case in group}
        assert len(counts) == 1
        table.append({"appended_visits": k, "schedules": len(group), "logical_per_schedule": counts.pop()})
    total = sum(case["fm1"] for case in cases)
    dump(out / "summary.json", {"width_per_block": 6, "variable_visits": [2, 3, 4, 5],
                                "cases": cases, "total_fm1_instances": total, "table": table})
    lines = ["{appended_visits} & {schedules} & {logical_per_schedule}".format(**row) + r" \\" for row in table]
    (out / "table_rows.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Verified {len(cases)} contact orders and {total} schedule/fault pairs.")


if __name__ == "__main__":
    main()
