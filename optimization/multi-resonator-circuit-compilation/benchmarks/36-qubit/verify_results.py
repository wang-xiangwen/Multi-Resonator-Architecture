"""Rebuild the retained routes, replay all four cells and calculate four paired gains."""
import argparse
import csv
import json
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from solve_fixed import (
    CASES, DATA, EVIDENCE_SHA256, INDEX_SHA256, TOPOLOGIES, Restrictions, checked_metrics,
    read_pinned, restore, selected_rows, snapshot,
)
from mrdc.execution import context_snapshot
from mrdc.study import placement_projections, prepare_input, require
from mrdc.verify_study import check_endpoint, load_archive

OLD = {"C00": "A1", "C10": "A2", "C11": "A3"}
EDGES = (("C00","C10"), ("C10","C11"), ("C00","C01"), ("C01","C11"))


def audit(native_dir):
    paper = read_pinned(DATA / "central-evidence.json", EVIDENCE_SHA256)
    entries = read_pinned(DATA / "archive-index.json", INDEX_SHA256)["jobs"]
    all_jobs = {ep[k] for r in paper["input_rows"] for ep in r["endpoints"].values()
                for k in ("job", "upper_witness_job")}
    receipts = load_archive(entries, all_jobs)
    inputs = json.loads((DATA / "inputs.json").read_bytes())
    cases = {d["case"]: d for d in inputs["circuits"]}
    projections = placement_projections()
    records = []
    for row in selected_rows():
        case, top = row["short"], row["topology"]
        prepared = prepare_input(cases[case], inputs["generator_provenance"], top, projections)
        ctx, weight = prepared.context, prepared.weight
        require(weight == Fraction(row["weight"]), "Rebuilt weight")
        require((ctx.precedence_view.f_multi == 0) == row["A1_A2_singleton"], "Rebuilt choice sets")
        route = context_snapshot(ctx)
        cells = {}
        jobs = {}
        for cell, level in OLD.items():
            lo, hi = check_endpoint(row, level, prepared, route, receipts, circuit_id=cases[case]["circuit_id"])
            ep = row["endpoints"][level]
            require(lo == hi, "Selected original corner has not been proved optimal")
            cells[cell] = (ep["moves"], ep["depth"], lo)
            jobs[cell] = ep["job"]

        if row["A1_A2_singleton"]:
            ep = row["endpoints"]["A3"]
            witness = restore(receipts[ep["upper_witness_job"]][2]["selected_witness"])
            lower = cells["C11"][2]
            source = "singleton_equals_C11"
            evidence_id = str(ep["upper_witness_job"])
        else:
            file = native_dir / (case + "_" + top + ".json")
            raw = file.read_bytes()
            run = json.loads(raw)
            require((run["circuit"],run["topology"],run["horizon"],run["weight"],run["dag_hash"]) ==
                    (case,top,row["horizon"],str(weight),route["dag_hash"]), "Fresh request context")
            require(run["A1_request_hash"] == row["endpoints"]["A1"]["request_hash"] and
                    run["prescription"] == snapshot(prepared.prescription), "Exact A1 assignment")
            require(run["status"] == "proven_optimal" and run["cost_upper"] == run["cost_lower"],
                    "CP-SAT optimality and matching integer bound")
            witness = restore(run["witness"])
            lower = Fraction(run["cost_lower"])
            source = "fixed_concurrent_CP_SAT"
            evidence_id = file.name + " sha256=" + sha256(raw).hexdigest()
        metrics = checked_metrics(ctx, witness, Restrictions(False, False, prepared.prescription))
        require(metrics is not None and len(witness.layers) <= row["horizon"], "Fourth corner replay")
        moves, depth = metrics
        require(moves + weight * depth == lower, "Fourth corner replay cost equals proven lower bound")
        cells["C01"] = (moves, depth, lower)
        record = {"circuit":case, "topology":top, "horizon":row["horizon"], "weight":str(weight),
                  "C01_proof":source, "C01_evidence":evidence_id, "routed_dag_sha256":route["dag_hash"]}
        for cell in ("C00","C10","C01","C11"):
            m, d, cost = cells[cell]
            record.update({cell+"_moves":m, cell+"_depth":d, cell+"_cost":str(cost)})
        for cell, job in jobs.items():
            record[cell+"_archive_job"] = job
        gains = {}
        for left, right in EDGES:
            before, after = cells[left][2], cells[right][2]
            gain = before - after
            require(gain >= 0, "Monotonicity under relaxation")
            gains[left+right] = gain
            key = left+"_"+right
            record[key+"_gain"] = str(gain)
            record[key+"_ratio"] = str(gain/before)
            record[key+"_pct"] = f"{100*float(gain/before):.3f}"
        require(gains["C00C10"] + gains["C10C11"] == gains["C00C01"] + gains["C01C11"] ==
                cells["C00"][2] - cells["C11"][2], "Path sums of absolute gains")
        record["interaction_cost_units"] = str(gains["C01C11"] - gains["C00C10"])
        records.append(record)
    return records


def summarize(rows):
    summary = {"circuits":list(CASES), "topologies":list(TOPOLOGIES), "paired_inputs":len(rows),
               "corner_optima":len(rows)*4, "C01_proofs":dict(Counter(row["C01_proof"] for row in rows))}
    for left, right in EDGES:
        key = left+"_"+right
        ratios = [Fraction(r[key+"_ratio"]) for r in rows]
        positive = [r for r in ratios if r>0]
        summary[key] = {"lower_cost":len(positive), "ties":ratios.count(0),
                        "min_positive_ratio":str(min(positive)), "max_ratio":str(max(ratios))}
    summary["interactions"] = {r["circuit"]+"/"+r["topology"]:r["interaction_cost_units"]
                               for r in rows if Fraction(r["interaction_cost_units"])}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = audit(args.native)
    summary = summarize(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out/"paired-results.csv").open("x", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (args.out/"summary.json").open("x", encoding="utf-8") as stream:
        json.dump(summary,stream,indent=2)
    print(json.dumps(summary,indent=2))


if __name__ == "__main__":
    main()

